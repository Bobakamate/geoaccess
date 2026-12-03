"""Couches de données brutes (MNT, routes, services, lieux habités) et calcul d'un critère par commune.

Formats acceptés à l'import :
  - raster  : GeoTIFF (.tif) à une bande, par exemple un MNT ;
  - vecteur : GeoPackage (.gpkg), GeoJSON (.geojson) ou Shapefile zippé (.zip), avec des points ou des lignes
              (un polygone est remplacé par un point à l'intérieur).
Tout est stocké en EPSG:4326 ; les distances, longueurs et pentes sont calculées en mètres.

Les calculs disponibles sont décrits dans OPERATIONS ; `calculer_critere` les exécute.
"""
import os
import tempfile
import zipfile

# PostgreSQL/PostGIS déclare sa propre base PROJ (variable PROJ_LIB), trop ancienne pour rasterio.
# Sans elle, rasterio et pyproj utilisent chacun la base qu'ils embarquent.
os.environ.pop("PROJ_LIB", None)
from functools import lru_cache
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import shapely
from PIL import Image
from rasterio.features import rasterize
from rasterio.warp import Resampling, calculate_default_transform, reproject
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

import db

CRS_METRIQUE = 26191  # Merchich / Nord Maroc, comme dans le rapport de l'équipe
DOSSIER = Path(__file__).with_name("fichiers")  # rasters importés et leurs aperçus

# Paramètres possibles d'un calcul (affichés tels quels dans le formulaire du frontend).
FILTRE = [{"nom": "filtre_attribut", "libelle": "Garder seulement… (attribut)", "type": "attribut"},
          {"nom": "filtre_valeurs", "libelle": "…les valeurs", "type": "valeurs"}]
ORIGINES = {"nom": "origines", "libelle": "Depuis les lieux de la couche", "type": "couche_point", "requis": True}
RESEAU = {"nom": "reseau", "libelle": "En suivant le réseau (sinon à vol d'oiseau)", "type": "couche_ligne"}

OPERATIONS = {
    "altitude_moyenne": {"type": "raster", "libelle": "Altitude moyenne", "unite": "m", "dimension": "relief",
                         "parametres": []},
    "pente_moyenne": {"type": "raster", "libelle": "Pente moyenne", "unite": "%", "dimension": "relief",
                      "parametres": []},
    "part_pente_forte": {"type": "raster", "libelle": "Part du territoire en forte pente", "unite": "%",
                         "dimension": "relief",
                         "parametres": [{"nom": "seuil", "libelle": "Pente à partir de (%)", "type": "nombre", "defaut": 15}]},
    "longueur": {"type": "ligne", "libelle": "Longueur de réseau", "unite": "km", "dimension": "routes",
                 "parametres": FILTRE},
    "densite_lignes": {"type": "ligne", "libelle": "Densité de réseau", "unite": "km/km²", "dimension": "routes",
                       "parametres": FILTRE},
    "nombre": {"type": "point", "libelle": "Nombre d'objets", "unite": "", "dimension": None, "parametres": FILTRE},
    "nombre_pour_10000": {"type": "point", "libelle": "Nombre pour 10 000 habitants", "unite": "/10 000 hab.",
                          "dimension": None, "parametres": FILTRE},
    "distance_moyenne": {"type": "cible", "libelle": "Distance moyenne au plus proche", "unite": "km",
                         "dimension": None, "parametres": [ORIGINES, RESEAU, *FILTRE]},
    "part_loin": {"type": "cible", "libelle": "Part des lieux plus loin qu'un seuil", "unite": "%",
                  "dimension": None,
                  "parametres": [ORIGINES, RESEAU, {"nom": "seuil", "libelle": "Plus loin que (km)", "type": "nombre",
                                                    "defaut": 2}, *FILTRE]},
    "ratio": {"type": "matrice", "libelle": "Rapport entre deux colonnes (A ÷ B × 100)", "unite": "%",
              "dimension": None,
              "parametres": [{"nom": "a", "libelle": "Colonne A", "type": "critere", "requis": True},
                             {"nom": "b", "libelle": "Colonne B", "type": "critere", "requis": True}]},
}
# « cible » = couche de points ou de lignes vers laquelle on mesure la distance.


# ---------------------------------------------------------------- lecture des fichiers importés
def lire_vecteur(nom: str, contenu: bytes) -> tuple[gpd.GeoDataFrame, str]:
    """Renvoie (objets en EPSG:4326, type 'point' ou 'ligne')."""
    with tempfile.TemporaryDirectory() as dossier:
        chemin = Path(dossier) / Path(nom).name
        chemin.write_bytes(contenu)
        if chemin.suffix.lower() == ".zip":
            with zipfile.ZipFile(chemin) as z:
                z.extractall(dossier)
            shp = list(Path(dossier).rglob("*.shp"))
            if not shp:
                raise ValueError("Le zip ne contient pas de fichier .shp.")
            chemin = shp[0]
        gdf = gpd.read_file(chemin)
    if gdf.crs is None:
        raise ValueError("Le fichier n'indique pas son système de coordonnées (fichier .prj manquant ?).")
    gdf = gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty].to_crs(4326)
    familles = set(gdf.geom_type.str.replace("Multi", ""))
    if familles <= {"Point"}:
        type_couche = "point"
    elif familles <= {"LineString"}:
        type_couche = "ligne"
    elif familles <= {"Polygon"}:
        gdf["geometry"], type_couche = gdf.representative_point(), "point"
    else:
        raise ValueError(f"Géométries mélangées ({', '.join(sorted(familles))}) : une couche = un seul type.")
    if type_couche == "point":
        gdf = gdf.explode(index_parts=False)
    return gdf.reset_index(drop=True), type_couche


def attributs(gdf: gpd.GeoDataFrame) -> dict:
    """Attributs texte utilisables comme filtre : {nom: [valeurs distinctes]} (30 valeurs au plus)."""
    res = {}
    for col in gdf.columns.drop("geometry"):
        if gdf[col].dtype == object:
            valeurs = gdf[col].dropna().astype(str).unique()
            if 1 < len(valeurs) <= 30:
                res[col] = sorted(valeurs)
    return res


def colonne_style(attrs: dict) -> str | None:
    """Attribut qui colore la couche sur la carte (8 valeurs au plus)."""
    for nom in ["niveau", "categorie", "type", "fclass", *attrs]:
        if nom in attrs and len(attrs[nom]) <= 8:
            return nom
    return None


def enregistrer_raster(nom: str, contenu: bytes, couche_id: int) -> tuple[Path, list]:
    """Écrit le GeoTIFF (reprojeté en EPSG:4326 si besoin) et son aperçu PNG. Renvoie (chemin, emprise)."""
    DOSSIER.mkdir(exist_ok=True)
    chemin = DOSSIER / f"couche_{couche_id}.tif"
    with rasterio.MemoryFile(contenu) as memoire, memoire.open() as src:
        if src.crs is None:
            raise ValueError("Le raster n'indique pas son système de coordonnées.")
        transform, largeur, hauteur = calculate_default_transform(src.crs, 4326, src.width, src.height, *src.bounds)
        profil = {**src.profile, "driver": "GTiff", "crs": "EPSG:4326", "transform": transform,
                  "width": largeur, "height": hauteur, "count": 1, "compress": "deflate"}
        with rasterio.open(chemin, "w", **profil) as dst:
            reproject(rasterio.band(src, 1), rasterio.band(dst, 1), resampling=Resampling.bilinear,
                      dst_crs=4326, dst_transform=transform)
    return chemin, faire_apercu(chemin, couche_id)


def faire_apercu(chemin: Path, couche_id: int) -> list:
    """Aperçu PNG (relief ombré teinté par l'altitude) affiché sur la carte. Renvoie l'emprise [[sud, ouest], [nord, est]]."""
    DOSSIER.mkdir(exist_ok=True)
    with rasterio.open(chemin) as src:
        facteur = max(1, src.width // 1600)
        z = src.read(1, out_shape=(src.height // facteur, src.width // facteur)).astype("float32")
        if src.nodata is not None:
            z[z == src.nodata] = np.nan
        b = src.bounds
        pas_y = (b.top - b.bottom) / z.shape[0] * 110_574
        pas_x = (b.right - b.left) / z.shape[1] * 111_320 * np.cos(np.radians((b.top + b.bottom) / 2))
    gy, gx = np.gradient(np.nan_to_num(z, nan=np.nanmin(z)), pas_y, pas_x)
    ombre = np.clip(0.55 + 0.45 * (-gx * 0.7 + gy * 0.7) / np.sqrt(1 + gx ** 2 + gy ** 2), 0, 1)
    t = np.clip((z - np.nanpercentile(z, 2)) / (np.nanpercentile(z, 98) - np.nanpercentile(z, 2)), 0, 1)
    bas, haut = np.array([226, 232, 218]), np.array([122, 98, 70])  # plaine claire -> montagne brune
    rgb = (bas + (haut - bas) * t[..., None]) * ombre[..., None]
    alpha = np.where(np.isnan(z), 0, 255)
    img = np.dstack([np.nan_to_num(rgb), alpha]).astype("uint8")
    Image.fromarray(img, "RGBA").save(DOSSIER / f"couche_{couche_id}.png")
    return [[b.bottom, b.left], [b.top, b.right]]


# ---------------------------------------------------------------- calcul d'un critère
def calculer_critere(operation: str, couche: dict | None, parametres: dict, matrice: pd.DataFrame) -> pd.Series:
    """Une valeur par commune (index = code commune). `matrice` = le jeu qui recevra le critère."""
    op = OPERATIONS.get(operation)
    if op is None:
        raise ValueError(f"Calcul inconnu : {operation}")
    if op["type"] == "matrice":
        a, b = matrice[parametres["a"]], matrice[parametres["b"]]
        return (100 * a / b.where(b != 0)).round(2)
    if couche is None:
        raise ValueError("Choisissez une couche.")
    filtre = (parametres.get("filtre_attribut") or None, parametres.get("filtre_valeurs") or None)
    if filtre[1] is not None and not filtre[0]:
        filtre = (None, None)

    if op["type"] == "raster":
        return stats_raster(couche["fichier"], operation, float(parametres.get("seuil") or 15))
    if operation in ("longueur", "densite_lignes"):
        km = db.longueur_par_commune(couche["id"], *filtre)
        return km if operation == "longueur" else (km / db.surfaces_km2()).round(3)
    if operation in ("nombre", "nombre_pour_10000"):
        n = db.nombre_par_commune(couche["id"], *filtre)
        return n if operation == "nombre" else (10_000 * n / db.populations()).round(2)

    # distance_moyenne et part_loin : des lieux (origines) vers la cible la plus proche
    if not parametres.get("origines"):
        raise ValueError("Choisissez la couche des lieux de départ (par exemple les lieux habités).")
    d = distances(int(parametres["origines"]), couche, filtre,
                  int(parametres["reseau"]) if parametres.get("reseau") else None)
    if operation == "distance_moyenne":
        return d.groupby(level=0).mean().round(2)
    seuil = float(parametres.get("seuil") or 2)
    return (100 * (d > seuil).groupby(level=0).mean()).round(1)


@lru_cache(maxsize=2)
def zones(chemin: str, forme: tuple, transform) -> tuple[np.ndarray, list]:
    """Chaque pixel reçoit le numéro de sa commune (0 = hors région). Gardé en mémoire."""
    communes = db.geometries_communes()
    z = rasterize(((g, i + 1) for i, g in enumerate(communes.geometry)), out_shape=forme,
                  transform=transform, fill=0, dtype="int16")
    return z, list(communes.index)


def stats_raster(chemin: str, operation: str, seuil: float) -> pd.Series:
    with rasterio.open(chemin) as src:
        alt = src.read(1).astype("float32")
        if src.nodata is not None:
            alt[alt == src.nodata] = np.nan
        transform = src.transform
        lat = (src.bounds.top + src.bounds.bottom) / 2
    z, codes = zones(chemin, alt.shape, transform)
    if operation == "altitude_moyenne":
        v = alt
    else:  # pente en % = 100 × tan(angle), la taille du pixel en mètres dépend de la latitude
        gy, gx = np.gradient(alt, abs(transform.e) * 110_574, transform.a * 111_320 * np.cos(np.radians(lat)))
        pente = 100 * np.hypot(gx, gy)
        v = pente if operation == "pente_moyenne" else (pente >= seuil).astype("float32") * 100
        v[np.isnan(pente)] = np.nan
    ok = (z > 0) & np.isfinite(v)
    n = np.bincount(z[ok], minlength=len(codes) + 1)
    somme = np.bincount(z[ok], v[ok], minlength=len(codes) + 1)
    moyenne = np.where(n > 0, somme / np.maximum(n, 1), np.nan)[1:]
    return pd.Series(moyenne, index=codes).round(2)


@lru_cache(maxsize=4)
def graphe(couche_id: int):
    """Graphe du réseau : nœuds = sommets des lignes (en mètres), arêtes = segments. Gardé en mémoire."""
    lignes = db.objets(couche_id).to_crs(CRS_METRIQUE)
    xy, quelle_ligne = shapely.get_coordinates(lignes.geometry.values, return_index=True)
    noeuds, numero = np.unique(np.round(xy, 1), axis=0, return_inverse=True)
    numero = numero.ravel()
    meme_ligne = quelle_ligne[1:] == quelle_ligne[:-1]
    u, v = numero[:-1][meme_ligne], numero[1:][meme_ligne]
    garder = u != v
    u, v = np.minimum(u, v)[garder], np.maximum(u, v)[garder]
    longueur = np.hypot(*(noeuds[u] - noeuds[v]).T)
    # deux segments entre les mêmes nœuds : on garde le plus court (sinon la matrice les additionnerait)
    aretes = pd.DataFrame({"u": u, "v": v, "l": longueur}).groupby(["u", "v"], as_index=False).l.min()
    return noeuds, aretes.u.values, aretes.v.values, aretes.l.values


def distances(origines_id: int, cible: dict, filtre: tuple, reseau_id: int | None) -> pd.Series:
    """Distance en km de chaque lieu de départ à la cible la plus proche (index = code de sa commune)."""
    lieux = db.objets(origines_id, avec_commune=True).to_crs(CRS_METRIQUE)
    depart = np.column_stack([lieux.geometry.x, lieux.geometry.y])
    cibles = db.objets(cible["id"], *filtre).to_crs(CRS_METRIQUE)
    if cibles.empty:
        raise ValueError("Aucun objet dans la couche cible avec ce filtre.")
    xy_cibles = shapely.get_coordinates(cibles.geometry.values)  # points, ou sommets des lignes

    if reseau_id is None or cible["type"] == "ligne":  # à vol d'oiseau
        d, _ = cKDTree(xy_cibles).query(depart)
        return pd.Series(d / 1000, index=lieux.commune.values)

    # Par le réseau, comme le rapport de l'équipe : chaque cible est rattachée au nœud le plus proche,
    # un nœud fictif relié à toutes les cibles sert de point de départ unique de Dijkstra.
    noeuds, u, v, longueur = graphe(reseau_id)
    n = len(noeuds)
    d_cible, noeud_cible = cKDTree(noeuds).query(xy_cibles)
    meilleur = pd.Series(d_cible).groupby(noeud_cible).min()
    lignes_g = np.concatenate([u, np.full(len(meilleur), n)])
    colonnes = np.concatenate([v, meilleur.index.values])
    poids = np.concatenate([longueur, meilleur.values + 1e-6])
    g = coo_matrix((poids, (lignes_g, colonnes)), shape=(n + 1, n + 1)).tocsr()
    d_reseau = dijkstra(g, directed=False, indices=n)[:n]
    atteint = np.isfinite(d_reseau)
    d_lieu, i = cKDTree(noeuds[atteint]).query(depart)
    return pd.Series((d_lieu + d_reseau[atteint][i]) / 1000, index=lieux.commune.values)





def tableau(gdf: gpd.GeoDataFrame) -> list[tuple]:
    """Objets -> lignes (attributs JSON, géométrie WKB) pour la table `objet`."""
    cols = [c for c in gdf.columns if c != "geometry"][:20]

    # Convertir directement les lignes en dictionnaires Python
    enregistrements = gdf[cols].to_dict("records")

    for ligne in enregistrements:
        for cle, valeur in ligne.items():

            # Remplacer les valeurs manquantes par None
            manquant = pd.isna(valeur)
            if isinstance(manquant, (bool, np.bool_)) and manquant:
                ligne[cle] = None
                continue

            # Convertir les types NumPy en types Python standards
            if isinstance(valeur, np.generic):
                valeur = valeur.item()

            # Garantir la compatibilité JSON
            if not isinstance(valeur, (str, int, float, bool, type(None))):
                valeur = str(valeur)

            ligne[cle] = valeur

    geometries = shapely.to_wkb(gdf.geometry.values, hex=True)

    return list(zip(enregistrements, geometries))



def famille(nom: str) -> str:
    """Famille d'un fichier d'après son extension : 'raster', 'vecteur' ou 'matrice'."""
    ext = Path(nom).suffix.lower()
    if ext in (".tif", ".tiff"):
        return "raster"
    if ext in (".gpkg", ".geojson", ".json", ".zip"):
        return "vecteur"
    if ext in (".xlsx", ".xls", ".csv"):
        return "matrice"
    raise ValueError("Format non pris en charge. Raster : .tif · vecteur : .gpkg, .geojson, .zip (shapefile) · "
                     "matrice : .xlsx, .csv.")
