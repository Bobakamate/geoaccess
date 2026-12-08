"""Routes de la page Analyse (matrice de référence) et du chargement d'une autre région.

Sans état : rien n'est écrit dans la base, et les codes commune ne sont pas filtrés (contrairement à
/api/jeux, qui ne garde que les 146 communes de la région TTA).

Branchement dans main.py :
    import routes_analyse
    app.include_router(routes_analyse.router)

La matrice de référence est lue dans donnees/matrice_reference.xlsx (les 7 critères de l'équipe).
"""
import difflib
import io
import os
import tempfile
import unicodedata
import zipfile
from functools import lru_cache
from pathlib import Path

os.environ.pop("PROJ_LIB", None)  # même raison que dans couches.py
import geopandas as gpd

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile
import pandas as pd

import calcul_critic

router = APIRouter(prefix="/api/analyse", tags=["analyse"])

FICHIER_REFERENCE = Path(__file__).resolve().parents[1] / "donnees" / "matrice_reference.xlsx"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@lru_cache(maxsize=1)
def _reference():
    if not FICHIER_REFERENCE.exists():
        raise FileNotFoundError(FICHIER_REFERENCE)
    df = calcul_critic.lire_fichier(FICHIER_REFERENCE.name, FICHIER_REFERENCE.read_bytes())
    return df, calcul_critic.calculer(df)


def _charger_reference():
    try:
        return _reference()
    except FileNotFoundError:
        raise HTTPException(404, f"Matrice de référence introuvable : {FICHIER_REFERENCE} (dossier donnees du dépôt).")
    except ValueError as e:
        raise HTTPException(400, str(e))


def _xlsx(contenu: bytes, nom: str) -> Response:
    return Response(contenu, media_type=XLSX, headers={"Content-Disposition": f"attachment; filename={nom}"})


@router.get("/criteres")
def criteres_attendus():
    """Les 7 critères exigés dans tout fichier chargé (sens fixe : tous positifs)."""
    return [{"code": c, "libelle": v[0], "unite": v[1], "sens": "P"} for c, v in calcul_critic.CRITERES.items()]


@router.get("/reference")
def reference():
    """Indice de référence : matrice de la région TTA (129 communes), calcul CRITIC complet."""
    _, resultat = _charger_reference()
    return {"nom": "Région Tanger-Tétouan-Al Hoceïma (référence)", **resultat}


@router.get("/reference/export")
def reference_export():
    df, _ = _charger_reference()
    return _xlsx(calcul_critic.vers_excel(df), "indice_reference_TTA.xlsx")


@router.get("/modele")
def modele():
    """Fichier modèle (en-têtes attendus) à remplir pour une autre région."""
    return _xlsx(calcul_critic.modele_excel(), "modele_matrice_region.xlsx")


async def _lire_upload(fichier: UploadFile):
    try:
        return calcul_critic.lire_fichier(fichier.filename, await fichier.read())
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # fichier illisible
        raise HTTPException(400, f"Fichier illisible : {e}")


# ---------------------------------------------------------------- carte d'une autre région
# Les communes de la matrice sont placées sur la carte d'après leur nom, parmi toutes les communes du Maroc
# (donnees/communes_maroc.gpkg, préparé par preparer_communes_maroc.py). Les autres communes des mêmes
# provinces sont dessinées en gris (« non calculé »), pour que la carte reste continue.
COMMUNES_MAROC = Path(__file__).resolve().parents[1] / "donnees" / "communes_maroc.gpkg"


def _cle(texte) -> str:
    """Nom comparable : sans accents, sans majuscules, sans espaces ni tirets (« Bni-Ahmed » = « bni ahmed »)."""
    if texte is None or (isinstance(texte, float) and texte != texte):
        return ""
    t = unicodedata.normalize("NFD", str(texte)).encode("ascii", "ignore").decode().lower()
    return "".join(c for c in t if c.isalnum())


@lru_cache(maxsize=1)
def _communes_maroc() -> gpd.GeoDataFrame:
    if not COMMUNES_MAROC.exists():
        raise ValueError(f"Limites des communes introuvables : lancez preparer_communes_maroc.py ({COMMUNES_MAROC.name}).")
    g = gpd.read_file(COMMUNES_MAROC, layer="communes").reset_index(drop=True)
    g["cle_nom"] = g["nom_commune"].map(_cle)
    g["cle_province"] = g["province"].map(_cle)
    return g


def _relier(communes: list[dict], ref: gpd.GeoDataFrame) -> tuple[dict, list[dict], list[str]]:
    """Associe chaque commune de la matrice à une commune de référence, automatiquement :
      1. par code_commune ;
      2. sinon par le nom (sans tenir compte des accents, majuscules, espaces et tirets), la province
         départageant deux communes de même nom ;
      3. sinon par le nom le plus proche (faute de frappe), d'abord dans la même province.
    Renvoie ({index commune -> index référence}, noms corrigés automatiquement, noms non trouvés)."""
    par_code = {c: i for i, c in enumerate(ref["code_commune"]) if isinstance(c, str) and c not in ("", "None")}
    par_nom: dict[str, list[int]] = {}
    for i, n in enumerate(ref["cle_nom"]):
        par_nom.setdefault(n, []).append(i)

    liens, corrigees, introuvables = {}, [], []
    for k, c in enumerate(communes):
        code = str(c.get("code_commune") or "").strip()
        if code in par_code:
            liens[k] = par_code[code]
            continue
        saisi = str(c.get("nom_commune") or c.get("nom_fr") or c.get("nom") or "").strip()
        province = _cle(c.get("province"))
        candidats = par_nom.get(_cle(saisi), [])
        if len(candidats) > 1 and province:
            candidats = [i for i in candidats if ref.iloc[i]["cle_province"] == province] or candidats
        if candidats:
            liens[k] = candidats[0]
            continue
        dans_province = [i for i in range(len(ref)) if province and ref.iloc[i]["cle_province"] == province]
        proche = None
        for zone in ([dans_province] if dans_province else []) + [range(len(ref))]:
            noms = {ref.iloc[i]["cle_nom"]: i for i in zone}
            trouves = difflib.get_close_matches(_cle(saisi), list(noms), n=1, cutoff=0.75)
            if trouves:
                proche = noms[trouves[0]]
                break
        if proche is None:
            introuvables.append(saisi)
            continue
        liens[k] = proche
        corrigees.append({"nom": saisi, "devient": ref.iloc[proche]["nom_commune"]})
    return liens, corrigees, introuvables


def _resultat_et_carte(df):
    """Calcule l'indice, place les communes sur la carte et ajoute les autres communes des mêmes provinces."""
    resultat = calcul_critic.calculer(df)
    ref = _communes_maroc()
    communes = resultat["communes"]
    liens, corrigees, introuvables = _relier(communes, ref)

    par_ref = {}
    for k, i in liens.items():
        c = communes[k]
        par_ref[i] = {"nom_saisi": c.get("nom_commune") or c.get("nom_fr") or c.get("nom"),
                      "indice": round(100 * c["indice"], 2), "rang": c["rang"], "classe": c["classe"],
                      "indice_eg": round(100 * c["indice_poids_egaux"], 2), "rang_eg": c["rang_poids_egaux"],
                      "valeurs": c["valeurs"]}
    provinces = set(ref.iloc[list(par_ref)]["province"].dropna()) if par_ref else set()
    zone = ref[ref.index.isin(par_ref) | ref["province"].isin(provinces)]
    regions = sorted(set(ref.iloc[list(par_ref)]["region"].dropna())) if par_ref else []

    lignes = []
    for i, r in zone.iterrows():
        d = par_ref.get(i, {})
        code = r["code_commune"]
        if pd.isna(code) or not str(code).strip():
            code = f"osm-{i}"
        province = None if pd.isna(r["province"]) else r["province"]
        region = None if pd.isna(r["region"]) else r["region"]
        lignes.append({"code": code, "nom_fr": r["nom_commune"], "province": province,
                       "region": region, "score": d.get("indice"), "rang": d.get("rang"),
                       "classe": d.get("classe", "non calculé"), "score_eg": d.get("indice_eg"),
                       "rang_eg": d.get("rang_eg"), "nom_saisi": d.get("nom_saisi"),
                       "valeurs": d.get("valeurs", {}), "geometry": r.geometry})
    gdf = gpd.GeoDataFrame(lignes, geometry="geometry", crs=4326) if lignes else None
    carte = {
        "nb_reliees": len(par_ref), "nb_communes": len(communes), "corrigees": corrigees, "introuvables": introuvables,
        "zone": ("Région " + regions[0]) if len(regions) == 1 else ("Régions " + ", ".join(regions) if regions else ""),
        "nb_non_calculees": len(zone) - len(par_ref),
        "geojson": {"type": "FeatureCollection", "features": [] if gdf is None else [
            {"type": "Feature", "geometry": g.__geo_interface__,
             "properties": {k: v for k, v in l.items() if k not in ("geometry", "valeurs")}}
            for l, g in zip(lignes, gdf.geometry)]},
    }
    return resultat, carte, gdf


@router.post("/region")
async def region(fichier: UploadFile = File(...), nom: str = Form("")):
    """Calcule le même indice, avec la même méthode, sur la matrice d'une autre région, et prépare sa carte."""
    df = await _lire_upload(fichier)
    try:
        resultat, carte, _ = _resultat_et_carte(df)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"nom": nom.strip() or Path(fichier.filename).stem, **resultat, "carte": carte}


@router.post("/region/export")
async def region_export(fichier: UploadFile = File(...)):
    df = await _lire_upload(fichier)
    try:
        return _xlsx(calcul_critic.vers_excel(df), f"indice_{Path(fichier.filename).stem}.xlsx")
    except ValueError as e:
        raise HTTPException(400, str(e))


# Noms courts des champs (10 caractères au plus dans un shapefile).
CHAMPS_SHP = {
    "contrainte_physique_climatique": "expo_phys", "dist_moy_primaire_km": "d_primaire",
    "dist_moy_college_km": "d_college", "dist_moy_lycee_km": "d_lycee", "dist_moy_sante_km": "d_sante",
    "dist_route_goudronnee_km": "d_rte_goud", "dist_route_carrossable_km": "d_rte_carr",
}


@router.post("/region/shapefile")
async def region_shapefile(fichier: UploadFile = File(...), nom: str = Form("")):
    """L'indice de chaque commune avec son contour, en shapefile zippé (à ouvrir dans QGIS ou ArcGIS).
    Les autres communes des mêmes provinces sont incluses avec la classe « non calculé »."""
    df = await _lire_upload(fichier)
    try:
        _, _, gdf = _resultat_et_carte(df)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if gdf is None:
        raise HTTPException(400, "Aucune commune n'a pu être placée sur la carte : rien à exporter.")
    valeurs = pd.DataFrame(list(gdf["valeurs"])).reindex(columns=list(CHAMPS_SHP)).rename(columns=CHAMPS_SHP)
    sortie = gpd.GeoDataFrame({
        "code": gdf["code"].astype(str), "commune": gdf["nom_fr"], "province": gdf["province"], "region": gdf["region"],
        "indice": gdf["score"], "rang": gdf["rang"], "classe": gdf["classe"],
        "indice_eg": gdf["score_eg"], "rang_eg": gdf["rang_eg"], **{c: valeurs[c].values for c in valeurs},
    }, geometry=gdf.geometry.values, crs=4326)
    base = "indice_" + "".join(ch if ch.isalnum() else "_" for ch in _cle_fichier(nom.strip() or Path(fichier.filename).stem))[:40]
    tampon = io.BytesIO()
    with tempfile.TemporaryDirectory() as dossier:
        sortie.to_file(Path(dossier) / f"{base}.shp", driver="ESRI Shapefile", encoding="utf-8")
        with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
            for f in Path(dossier).iterdir():
                z.write(f, f.name)
            z.writestr("LISEZMOI.txt", LISEZMOI_SHP)
    return Response(tampon.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f"attachment; filename={base}.zip"})


def _cle_fichier(texte: str) -> str:
    return unicodedata.normalize("NFD", texte).encode("ascii", "ignore").decode().lower()


LISEZMOI_SHP = """Indice d'enclavement calculé par GeoAccess (même méthode que la référence : CRITIC, agrégation géométrique).
Système de coordonnées : WGS 84 (EPSG:4326).
Limites des communes : équipe GeoAccess (région Tanger-Tétouan-Al Hoceïma) et OpenStreetMap (reste du Maroc).

Champs :
  code, commune, province, region : identification de la commune
  indice    : indice d'enclavement de 0 (accessible) à 100 (très enclavé), poids CRITIC ; vide = non calculé
  rang      : 1 = commune la plus enclavée
  classe    : Q1 (moins enclavées) à Q5 (plus enclavées), classes de même effectif ; « non calculé » =
              commune des mêmes provinces absente de la matrice importée
  indice_eg, rang_eg : même calcul avec des poids égaux (comparaison)
  expo_phys : exposition physique (relief et pluies), indice 0-1
  d_primaire, d_college, d_lycee, d_sante : distance par la route (km)
  d_rte_goud, d_rte_carr : distance à la route goudronnée / carrossable (km)
"""
