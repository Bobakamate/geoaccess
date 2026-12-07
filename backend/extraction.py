"""Extraction des données de la plateforme (page Données > Extraire des données).

L'utilisateur choisit une zone (toute la région, une province ou une commune), les colonnes par commune qu'il veut
(indice, critères, indicateurs HCP, colonnes calculées sur la plateforme…) et éventuellement des couches
géographiques. Il récupère :
  - un tableau (Excel ou CSV) : une ligne par commune, avec une feuille qui explique chaque colonne ;
  - un .zip de couches (GeoPackage, GeoJSON ou Shapefile), découpées sur la zone ; la couche des communes porte
    les colonnes choisies, le MNT est découpé en GeoTIFF.
"""
import io
import os
import tempfile
import unicodedata
import zipfile
from pathlib import Path

os.environ.pop("PROJ_LIB", None)  # même raison que dans couches.py
import geopandas as gpd
import pandas as pd
import rasterio
import rasterio.mask
import shapely

import db

INDICE = [("indice", "Indice d'enclavement (0 = accessible, 100 = très enclavé)", "0-100"),
          ("rang", "Rang (1 = commune la plus enclavée)", ""),
          ("classe", "Classe d'enclavement", "")]
NOMS_GROUPES = {"Matrice de référence": "Critères de l'indice GeoAccess", "Indicateurs HCP 2024": "Indicateurs HCP 2024",
                "Matrice des critères": "Matrice des critères (79 communes)"}


def _ascii(texte: str) -> str:
    t = unicodedata.normalize("NFD", texte).encode("ascii", "ignore").decode().lower()
    return "_".join("".join(c if c.isalnum() else " " for c in t).split())[:40] or "donnees"


# ---------------------------------------------------------------- catalogue des colonnes
def catalogue() -> list[dict]:
    """Les colonnes disponibles, rangées par groupe : [{groupe, colonnes: [{code, libelle, unite, origine}]}]."""
    groupes = [{"groupe": "Indice GeoAccess (référence)",
                "colonnes": [{"code": c, "libelle": l, "unite": u, "origine": "calcul GeoAccess"} for c, l, u in INDICE]}]
    vus, calculees = {c for c, _, _ in INDICE}, []
    for j in db.jeux():
        colonnes = []
        for c in db.criteres_du_jeu(j["id"]):
            if c["code"] in vus:
                continue
            vus.add(c["code"])
            d = {"code": c["code"], "libelle": c["libelle"], "unite": c["unite"] or "",
                 "origine": c["origine"] or f"fichier {j['source']}"}
            (calculees if c["origine"] else colonnes).append(d)
        if colonnes:
            groupes.append({"groupe": NOMS_GROUPES.get(j["nom"], j["nom"]), "colonnes": colonnes})
    groupes.append({"groupe": "Colonnes calculées sur la plateforme", "calculees": True, "colonnes": calculees})
    return groupes


# ---------------------------------------------------------------- zone et tableau
def zone(type_zone: str | None, code: str | None) -> tuple[str, list[str], object]:
    """(nom de la zone, codes des communes, géométrie). Sans zone : toute la région, géométrie None."""
    if type_zone == "province" and code:
        lignes = db.lire("""SELECT c.code, p.nom, ST_AsBinary(p.geom) AS wkb FROM commune c
                            JOIN province p ON p.code = c.province_code WHERE p.code = %s ORDER BY c.code""", (code,))
    elif type_zone == "commune" and code:
        lignes = db.lire("SELECT code, nom_fr AS nom, ST_AsBinary(geom) AS wkb FROM commune WHERE code = %s", (code,))
    else:
        return "Région Tanger-Tétouan-Al Hoceïma", sorted(db.codes_communes()), None
    if not lignes:
        raise ValueError("Zone introuvable.")
    return lignes[0]["nom"], [l["code"] for l in lignes], shapely.from_wkb(bytes(lignes[0]["wkb"]))


def tableau(codes: list[str], colonnes: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(une ligne par commune avec les colonnes choisies, dictionnaire des colonnes)."""
    t = pd.DataFrame(db.lire("""SELECT c.code AS code_commune, c.nom_fr AS nom_commune, p.nom AS province, c.population
                                FROM commune c JOIN province p ON p.code = c.province_code
                                WHERE c.code = ANY(%s) ORDER BY p.nom, c.nom_fr""", (codes,))).set_index("code_commune")
    infos = {c["code"]: c for g in catalogue() for c in g["colonnes"]}
    if any(c in colonnes for c, _, _ in INDICE):
        ref = next((s for s in db.scenarios() if s["reference"]), None)
        if ref:
            r = pd.DataFrame(db.classement(ref["id"]))
            if not r.empty:
                r = r.set_index("code").rename(columns={"score": "indice"})
                for c in ("indice", "rang", "classe"):
                    if c in colonnes and c in r.columns:
                        t[c] = r[c].astype("Int64") if c == "rang" else r[c]
    reste = [c for c in colonnes if c in infos and c not in t.columns]
    for j in db.jeux():
        if not reste:
            break
        m = db.matrice(j["id"])
        for c in [c for c in reste if c in m.columns]:
            t[c] = m[c]
            reste.remove(c)
    t = t[["nom_commune", "province", "population", *[c for c in colonnes if c in t.columns]]].reset_index()
    dico = pd.DataFrame([{"colonne": "code_commune", "signification": "Code de la commune", "unite": "", "origine": "HCP"},
                         {"colonne": "population", "signification": "Population (RGPH 2024)", "unite": "hab.",
                          "origine": "HCP"}]
                        + [{"colonne": c, "signification": infos[c]["libelle"], "unite": infos[c]["unite"],
                            "origine": infos[c]["origine"]} for c in colonnes if c in t.columns])
    return t, dico


def fichier_tableau(type_zone, code, colonnes, format_fichier: str) -> tuple[bytes, str, str]:
    nom_zone, codes, _ = zone(type_zone, code)
    t, dico = tableau(codes, colonnes)
    base = f"geoaccess_{_ascii(nom_zone)}"
    if format_fichier == "csv":
        return t.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"), f"{base}.csv", "text/csv"
    tampon = io.BytesIO()
    with pd.ExcelWriter(tampon, engine="openpyxl") as xw:
        t.to_excel(xw, sheet_name="donnees", index=False)
        dico.to_excel(xw, sheet_name="dictionnaire", index=False)
    return (tampon.getvalue(), f"{base}.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ---------------------------------------------------------------- couches géographiques
def _communes(codes: list[str], colonnes: list[str]) -> gpd.GeoDataFrame:
    lignes = db.lire("SELECT code AS code_commune, ST_AsBinary(geom) AS wkb FROM commune WHERE code = ANY(%s)", (codes,))
    g = gpd.GeoDataFrame({"code_commune": [l["code_commune"] for l in lignes]},
                         geometry=shapely.from_wkb([bytes(l["wkb"]) for l in lignes]), crs=4326)
    t, _ = tableau(codes, colonnes)
    return g.merge(t, on="code_commune")


def _provinces(geom) -> gpd.GeoDataFrame:
    lignes = db.lire("SELECT code AS code_province, nom, ST_AsBinary(geom) AS wkb FROM province ORDER BY nom")
    g = gpd.GeoDataFrame(lignes, geometry=shapely.from_wkb([bytes(l.pop("wkb")) for l in lignes]), crs=4326)
    return g if geom is None else g[g.intersects(geom)]


def _objets(couche: dict, geom) -> gpd.GeoDataFrame:
    """Objets d'une couche vecteur avec leurs attributs. Avec une zone : points dedans, lignes coupées à sa limite."""
    if geom is None:
        lignes = db.lire("SELECT attributs, ST_AsBinary(geom) AS wkb FROM objet WHERE couche_id = %s", (couche["id"],))
    else:
        # une ligne coupée à la limite reste une ligne (on écarte les simples points de contact)
        coupe = "ST_CollectionExtract(ST_Intersection(o.geom, z.g), 2)" if couche["type"] == "ligne" else "o.geom"
        lignes = db.lire(f"""SELECT * FROM (
                               SELECT o.attributs, ST_AsBinary({coupe}) AS wkb, {coupe} AS g
                               FROM objet o, (SELECT ST_GeomFromWKB(%s, 4326) AS g) z
                               WHERE o.couche_id = %s AND ST_Intersects(o.geom, z.g)) x
                             WHERE NOT ST_IsEmpty(x.g)""",
                         (shapely.to_wkb(geom), couche["id"]))
        for l in lignes:
            l.pop("g")
    attrs = pd.DataFrame([l["attributs"] or {} for l in lignes])
    return gpd.GeoDataFrame(attrs, geometry=shapely.from_wkb([bytes(l["wkb"]) for l in lignes]), crs=4326)


def _raster(couche: dict, geom) -> bytes:
    if geom is None:
        return Path(couche["fichier"]).read_bytes()
    with rasterio.open(couche["fichier"]) as src:
        data, transform = rasterio.mask.mask(src, [geom], crop=True)
        profil = {**src.profile, "height": data.shape[1], "width": data.shape[2], "transform": transform,
                  "compress": "deflate"}
    with rasterio.MemoryFile() as mem:
        with mem.open(**profil) as dst:
            dst.write(data)
        return mem.read()


def _champs_courts(gdf: gpd.GeoDataFrame) -> tuple[gpd.GeoDataFrame, list[str]]:
    """Shapefile : noms de champs de 10 caractères au plus, sans doublon. Renvoie aussi la correspondance."""
    noms, correspondance = {}, []
    for c in gdf.columns:
        if c == "geometry":
            continue
        court, i = c[:10], 1
        while court in noms.values():
            court, i = f"{c[:8]}_{i}", i + 1
        noms[c] = court
        if court != c:
            correspondance.append(f"{court} = {c}")
    return gdf.rename(columns=noms), correspondance


def fichier_couches(type_zone, code, elements: list[str], colonnes: list[str], format_vecteur: str) -> tuple[bytes, str]:
    """Le .zip des couches choisies (communes, provinces, couche_<id>), découpées sur la zone."""
    nom_zone, codes, geom = zone(type_zone, code)
    couches = {f"couche_{c['id']}": db.couche(c["id"]) for c in db.couches()}
    vecteurs, fichiers = {}, {}
    lisezmoi = [f"Données GeoAccess : {nom_zone}", "Système de coordonnées : WGS 84 (EPSG:4326).", "", "Contenu :"]
    for e in elements:
        if e == "communes":
            vecteurs["communes"] = _communes(codes, colonnes)
            lisezmoi.append(f"- communes ({len(vecteurs['communes'])}) : limites (équipe GeoAccess) et colonnes choisies.")
        elif e == "provinces":
            vecteurs["provinces"] = _provinces(geom)
            lisezmoi.append("- provinces : limites administratives.")
        elif e in couches:
            c = couches[e]
            nom = _ascii(c["nom"])
            if c["type"] == "raster":
                fichiers[f"{nom}.tif"] = _raster(c, geom)
                lisezmoi.append(f"- {nom}.tif : {c['nom']} (source : {c['source']}).")
            else:
                vecteurs[nom] = _objets(c, geom)
                lisezmoi.append(f"- {nom} ({len(vecteurs[nom])} objets) : {c['nom']} (source : {c['source']}).")
    if not vecteurs and not fichiers:
        raise ValueError("Choisissez au moins une couche.")

    with tempfile.TemporaryDirectory() as dossier:
        d = Path(dossier)
        if format_vecteur == "gpkg" and vecteurs:
            for nom, g in vecteurs.items():
                g.to_file(d / "geoaccess.gpkg", layer=nom, driver="GPKG")
            fichiers["geoaccess.gpkg"] = (d / "geoaccess.gpkg").read_bytes()
        elif format_vecteur == "shp":
            for nom, g in vecteurs.items():
                g, correspondance = _champs_courts(g)
                g.to_file(d / f"{nom}.shp", driver="ESRI Shapefile", encoding="utf-8")
                if correspondance:
                    lisezmoi.append(f"  Champs raccourcis de {nom}.shp : " + ", ".join(correspondance))
            for f in d.iterdir():
                fichiers[f.name] = f.read_bytes()
        else:
            for nom, g in vecteurs.items():
                fichiers[f"{nom}.geojson"] = g.to_json(drop_id=True, ensure_ascii=False).encode("utf-8")

    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("LISEZMOI.txt", "\n".join(lisezmoi) + "\n")
        for nom, contenu in fichiers.items():
            z.writestr(nom, contenu)
    return tampon.getvalue(), f"geoaccess_{_ascii(nom_zone)}_couches.zip"
