"""API GeoAccess (FastAPI).

Lancer :  uvicorn main:app --reload        puis ouvrir http://localhost:8000/docs
Toutes les adresses commencent par /api. Le calcul de l'indice est dans moteur.py, le SQL dans db.py,
la lecture des matrices importées dans donnees.py, les couches brutes et le calcul des critères dans couches.py.
"""
from pathlib import Path
import io
import json

import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel

import couches
import db
import donnees
import extraction
import moteur
import routes_analyse

app = FastAPI(title="GeoAccess", description="Indice d'enclavement rural des communes (région TTA)")
app.include_router(routes_analyse.router)


def verifier_scenario(scenario_id: int) -> dict:
    s = db.scenario(scenario_id)
    if s is None:
        raise HTTPException(404, "Scénario introuvable.")
    return s


def verifier_jeu(jeu_id: int) -> dict:
    j = db.jeu(jeu_id)
    if j is None:
        raise HTTPException(404, "Jeu de données introuvable.")
    return j


def verifier_couche(couche_id: int) -> dict:
    c = db.couche(couche_id)
    if c is None:
        raise HTTPException(404, "Couche introuvable.")
    return c


# ---------------------------------------------------------------- référentiels
@app.get("/api/provinces")
def provinces():
    return db.provinces()


@app.get("/api/dimensions")
def dimensions():
    return db.dimensions()


@app.get("/api/communes")
def communes():
    """Limites des 146 communes (GeoJSON), sans résultat d'indice."""
    return db.carte(None)


@app.get("/api/methode/defaut")
def methode_par_defaut():
    return moteur.METHODE_PAR_DEFAUT


def nom_depuis_fichier(nom_fichier: str) -> str:
    """« hopitaux_geocodes.geojson » -> « Hopitaux geocodes »."""
    base = Path(nom_fichier).stem.replace("_", " ").replace("-", " ").strip()
    return (base[:1].upper() + base[1:]) or "Sans nom"


# ---------------------------------------------------------------- jeux de données
@app.get("/api/jeux")
def jeux():
    return db.jeux()


@app.post("/api/jeux")
async def importer_jeu(fichier: UploadFile = File(...), nom: str = Form("")):
    """Importe une matrice (Excel ou CSV) et renvoie le contrôle qualité. Sans nom, on prend celui du fichier."""
    nom = nom.strip() or nom_depuis_fichier(fichier.filename)
    try:
        matrice, meta = donnees.lire_fichier(fichier.filename, await fichier.read())
    except ValueError as e:
        raise HTTPException(400, str(e))
    codes = db.codes_communes()
    diagnostic = donnees.diagnostiquer(matrice, codes)
    matrice = matrice[matrice.index.isin(codes)]
    if matrice.empty:
        raise HTTPException(400, "Aucune commune reconnue dans le fichier.")
    criteres = [donnees.description(c, meta) for c in matrice.columns]
    jeu_id = db.enregistrer_jeu(nom, fichier.filename, matrice, criteres, donnees.en_valeurs(matrice))
    donnees.sauver_origine(jeu_id, matrice)
    return {"jeu_id": jeu_id, "diagnostic": diagnostic, "criteres": db.criteres_du_jeu(jeu_id)}


@app.post("/api/jeux/{jeu_id}/reinitialiser")
def reinitialiser_jeu(jeu_id: int):
    """Remet la matrice telle qu'importée : colonnes retirées rétablies, critères calculés effacés."""
    verifier_jeu(jeu_id)
    origine = donnees.lire_origine(jeu_id)
    if origine is None:
        raise HTTPException(400, "Pas de copie d'origine pour cette matrice : réimportez le fichier.")
    db.remplacer_valeurs(jeu_id, donnees.en_valeurs(origine))
    return {"nb_colonnes": origine.shape[1]}


@app.delete("/api/jeux/{jeu_id}")
def supprimer_jeu(jeu_id: int):
    """Supprime la matrice et les résultats calculés dessus."""
    verifier_jeu(jeu_id)
    db.supprimer_jeu(jeu_id)
    donnees.chemin_origine(jeu_id).unlink(missing_ok=True)
    return {"ok": True}


class DemandeJeuVide(BaseModel):
    nom: str
    communes_de: int  # le nouveau jeu reprend les communes de ce jeu


@app.post("/api/jeux/vide")
def creer_jeu_vide(demande: DemandeJeuVide):
    """Nouvelle matrice sans colonne, à remplir avec des critères calculés à partir des couches."""
    return {"jeu_id": db.creer_jeu_vide(demande.nom, verifier_jeu(demande.communes_de)["communes"])}


@app.get("/api/jeux/{jeu_id}/criteres")
def criteres(jeu_id: int):
    return db.criteres_du_jeu(jeu_id)


@app.get("/api/jeux/{jeu_id}/diagnostic")
def diagnostic(jeu_id: int):
    return donnees.diagnostiquer(db.matrice(jeu_id), db.codes_communes())


@app.get("/api/jeux/{jeu_id}/matrice")
def matrice(jeu_id: int):
    """La matrice communes × critères, une ligne par commune (pour le tableau et les graphiques)."""
    verifier_jeu(jeu_id)
    return db.tableau_matrice(jeu_id)


# ---------------------------------------------------------------- extraction des données
def _liste(texte: str) -> list[str]:
    return [x for x in texte.split(",") if x]


@app.get("/api/donnees/catalogue")
def catalogue_donnees():
    """Colonnes par commune disponibles pour l'extraction, rangées par groupe."""
    return extraction.catalogue()


@app.get("/api/donnees/tableau")
def tableau_donnees(colonnes: str = "", zone: str = "", code: str = "", format: str = "xlsx"):
    """Une ligne par commune de la zone avec les colonnes choisies : json (aperçu), xlsx ou csv."""
    try:
        if format == "json":
            _, codes, _ = extraction.zone(zone or None, code or None)
            t, _ = extraction.tableau(codes, _liste(colonnes))
            return json.loads(t.to_json(orient="records"))
        contenu, nom, type_mime = extraction.fichier_tableau(zone or None, code or None, _liste(colonnes), format)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return Response(contenu, media_type=type_mime, headers={"Content-Disposition": f"attachment; filename={nom}"})


@app.get("/api/donnees/couches")
def couches_donnees(elements: str, colonnes: str = "", zone: str = "", code: str = "", format: str = "gpkg"):
    """Les couches choisies (communes, provinces, couche_<id>), découpées sur la zone, dans un .zip."""
    try:
        contenu, nom = extraction.fichier_couches(zone or None, code or None, _liste(elements), _liste(colonnes), format)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return Response(contenu, media_type="application/zip", headers={"Content-Disposition": f"attachment; filename={nom}"})


class DemandeCalcul(BaseModel):
    operation: str
    couche_id: int | None = None
    parametres: dict = {}
    code: str
    libelle: str
    unite: str | None = None
    dimension: str | None = None
    sens: int = 1


@app.post("/api/jeux/{jeu_id}/calculs")
def calculer_critere(jeu_id: int, demande: DemandeCalcul):
    """Calcule un critère par commune à partir d'une couche brute et l'ajoute comme colonne du jeu."""
    verifier_jeu(jeu_id)
    couche = db.couche(demande.couche_id) if demande.couche_id else None
    try:
        serie = couches.calculer_critere(demande.operation, couche, demande.parametres, db.matrice(jeu_id))
    except (ValueError, KeyError) as e:
        raise HTTPException(400, f"Calcul impossible : {e}")
    op = couches.OPERATIONS[demande.operation]
    origine = op["libelle"] + (f" · {couche['nom']}" if couche else "")
    lisible = []  # réglages en clair, ex. « depuis Lieux habités, par Routes et pistes, categorie = sante »
    p = {k: v for k, v in demande.parametres.items() if v not in (None, "", [])}
    if p.get("origines"):
        lisible.append(f"depuis {db.couche(int(p['origines']))['nom']}")
    if p.get("reseau") and couche and couche["type"] == "point":
        lisible.append(f"par {db.couche(int(p['reseau']))['nom']}")
    if p.get("filtre_attribut") and p.get("filtre_valeurs"):
        lisible.append(f"{p['filtre_attribut']} = {', '.join(p['filtre_valeurs'])}")
    lisible += [f"{k} = {p[k]}" for k in ("seuil", "a", "b") if k in p]
    if lisible:
        origine += " · " + " · ".join(lisible)
    critere = {"code": demande.code, "libelle": demande.libelle, "unite": demande.unite or op["unite"],
               "dimension": demande.dimension or None, "sens": demande.sens, "origine": origine}
    db.ajouter_critere(jeu_id, critere, serie)
    valeurs = serie.reindex(db.jeu(jeu_id)["communes"])
    return {"critere": critere, "nb_valeurs": int(valeurs.notna().sum()), "nb_manquantes": int(valeurs.isna().sum()),
            "min": donnees.nettoyer_nombre(valeurs.min()), "max": donnees.nettoyer_nombre(valeurs.max())}


@app.delete("/api/jeux/{jeu_id}/criteres/{code}")
def supprimer_critere(jeu_id: int, code: str):
    verifier_jeu(jeu_id)
    db.supprimer_critere(jeu_id, code)
    return {"ok": True}


# ---------------------------------------------------------------- couches brutes
@app.get("/api/couches")
def liste_couches():
    return db.couches()


@app.get("/api/operations")
def operations():
    """Les calculs possibles sur les couches (et leurs paramètres)."""
    return couches.OPERATIONS


@app.post("/api/couches")
async def importer_couche(fichier: UploadFile = File(...), nom: str = Form("")):
    """Importe un raster (.tif) ou un vecteur (.gpkg, .geojson, .zip de shapefile) de points ou de lignes."""
    nom = nom.strip() or nom_depuis_fichier(fichier.filename)
    contenu = await fichier.read()
    try:
        famille = couches.famille(fichier.filename)
        if famille == "matrice":
            raise ValueError("Un tableau (.xlsx, .csv) s'importe comme matrice, pas comme couche.")
        if famille == "raster":
            cid = db.enregistrer_couche(nom, "raster", fichier.filename)
            try:
                chemin, emprise = couches.enregistrer_raster(fichier.filename, contenu, cid)
            except Exception:
                db.supprimer_couche(cid)
                raise
            db.definir_fichier_couche(cid, str(chemin), emprise)
        else:
            gdf, type_couche = couches.lire_vecteur(fichier.filename, contenu)
            attrs = couches.attributs(gdf)
            cid = db.enregistrer_couche(nom, type_couche, fichier.filename, attrs, couches.colonne_style(attrs),
                                        couches.tableau(gdf))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # fichier illisible
        raise HTTPException(400, f"Fichier illisible : {e}")
    return db.couche(cid)


@app.get("/api/couches/{couche_id}/geojson")
def geojson_couche(couche_id: int):
    c = verifier_couche(couche_id)
    if c["type"] == "raster":
        raise HTTPException(400, "Un raster s'affiche avec /image.")
    return db.geojson_couche(couche_id, c["style"], c["type"])


@app.get("/api/couches/{couche_id}/image")
def image_couche(couche_id: int):
    verifier_couche(couche_id)
    png = couches.DOSSIER / f"couche_{couche_id}.png"
    if not png.exists():
        raise HTTPException(404, "Pas d'aperçu pour cette couche.")
    return FileResponse(png, media_type="image/png")


@app.delete("/api/couches/{couche_id}")
def supprimer_couche(couche_id: int):
    verifier_couche(couche_id)
    db.supprimer_couche(couche_id)
    for f in couches.DOSSIER.glob(f"couche_{couche_id}.*"):  # fichiers importés (jamais le MNT d'origine)
        f.unlink()
    return {"ok": True}


# ---------------------------------------------------------------- scénarios
class DemandeScenario(BaseModel):
    nom: str
    jeu_id: int
    methode: dict = {}


@app.get("/api/scenarios")
def scenarios():
    return db.scenarios()


@app.post("/api/scenarios")
def calculer_scenario(demande: DemandeScenario):
    """Calcule l'indice d'un jeu avec la méthode donnée et enregistre le résultat."""
    methode = {**moteur.METHODE_PAR_DEFAUT, **demande.methode}
    if not methode["criteres"]:  # par défaut : tous les critères du jeu rattachés à une dimension
        methode["criteres"] = [{"code": c["code"], "dimension": c["dimension"], "sens": c["sens"],
                                "transformation": c["transformation"], "poids": 1}
                               for c in db.criteres_du_jeu(demande.jeu_id)
                               if c["dimension"] and c["role"] == "critere"]
    try:
        res, poids, avertissements = moteur.calculer(db.matrice(demande.jeu_id), methode)
    except ValueError as e:
        raise HTTPException(400, str(e))
    sid = db.enregistrer_scenario(demande.nom, demande.jeu_id, methode, poids, avertissements, res)
    return {"scenario_id": sid, "nb_communes": len(res), "avertissements": avertissements, "poids": poids}


@app.put("/api/scenarios/{scenario_id}/reference")
def definir_reference(scenario_id: int):
    """Le scénario de référence est celui que voient les décideurs par défaut."""
    verifier_scenario(scenario_id)
    db.definir_reference(scenario_id)
    return {"ok": True}


@app.delete("/api/scenarios/{scenario_id}")
def supprimer(scenario_id: int):
    if verifier_scenario(scenario_id)["reference"]:
        raise HTTPException(400, "Impossible de supprimer le scénario de référence.")
    db.supprimer_scenario(scenario_id)
    return {"ok": True}


@app.get("/api/scenarios/comparer")
def comparer(a: int, b: int):
    verifier_scenario(a), verifier_scenario(b)
    comparaison = moteur.comparer(db.resultats(a), db.resultats(b))
    noms = {r["code"]: r["nom_fr"] for r in db.lire("SELECT code, nom_fr FROM commune")}
    for e in comparaison["plus_grands_ecarts"]:
        e["nom"] = noms.get(e["code"])
    return comparaison


@app.get("/api/scenarios/{scenario_id}/carte")
def carte(scenario_id: int):
    verifier_scenario(scenario_id)
    return db.carte(scenario_id)


@app.get("/api/scenarios/{scenario_id}/classement")
def classement(scenario_id: int, province: str | None = None, min_critiques: int = 0):
    verifier_scenario(scenario_id)
    return db.classement(scenario_id, province, min_critiques)


@app.get("/api/scenarios/{scenario_id}/communes/{code}")
def fiche(scenario_id: int, code: str):
    """Fiche d'une commune : résultat, valeurs des critères et propositions de désenclavement."""
    verifier_scenario(scenario_id)
    f = db.fiche(scenario_id, code)
    if f is None:
        raise HTTPException(404, "Commune introuvable.")
    dims = {d["code"]: d for d in db.dimensions()}
    scores = f.get("scores_dimensions") or {}          # une note par critère
    theme = {v["code"]: v["dimension"] for v in f["valeurs"]}
    libelle = {v["code"]: v["libelle"] for v in f["valeurs"]}
    # Une action par thème touché (deux critères de santé critiques -> une seule action santé).
    actions = {}
    for c in (f.get("dimensions_critiques") or []):
        d = theme.get(c)
        if d not in dims:
            continue
        a = actions.setdefault(d, {"dimension": d, "libelle": dims[d]["libelle"], "action": dims[d]["action"],
                                   "score": scores.get(c), "criteres": []})
        a["criteres"].append(libelle.get(c, c))
        a["score"] = max(a["score"] or 0, scores.get(c) or 0)
    f["propositions"] = sorted(
        actions.values(),
        key=lambda p: -(p["score"] or 0))
    return f


def exporter_shapefile(scenario_id: int) -> Response:
    """Les communes avec leur indice, leur rang, leur classe et la note de chaque critère, en shapefile zippé."""
    import tempfile, zipfile
    from routes_analyse import CHAMPS_SHP
    res = pd.DataFrame(db.classement(scenario_id)).set_index("code")
    notes = pd.DataFrame(list(res.pop("scores_dimensions")), index=res.index).round(1)
    notes = notes.rename(columns={c: CHAMPS_SHP.get(c, c)[:10] for c in notes.columns})
    g = db.geometries_communes().join(res[["nom_fr", "province", "score", "rang", "classe"]], how="inner").join(notes)
    g = g.reset_index().rename(columns={"code": "code", "nom_fr": "commune", "score": "indice"})
    tampon = io.BytesIO()
    with tempfile.TemporaryDirectory() as dossier:
        g.to_file(Path(dossier) / "geoaccess_indice.shp", driver="ESRI Shapefile", encoding="utf-8")
        with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
            for f in Path(dossier).iterdir():
                z.write(f, f.name)
            lignes = ["Indice d'enclavement GeoAccess (WGS 84, EPSG:4326).",
                      "indice : 0 = accessible, 100 = très enclavé ; rang : 1 = commune la plus enclavée ; classe : 5 classes.",
                      "Autres champs : note de chaque critère, de 0 (situation la plus favorable) à 100 (la plus défavorable) :",
                      *[f"  {v} = {k}" for k, v in CHAMPS_SHP.items()]]
            z.writestr("LISEZMOI.txt", "\n".join(lignes) + "\n")
    return Response(tampon.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": "attachment; filename=geoaccess_indice_shapefile.zip"})


@app.get("/api/scenarios/{scenario_id}/export")
def exporter(scenario_id: int, format: str = "csv"):
    s = verifier_scenario(scenario_id)
    if format == "geojson":
        return db.carte(scenario_id)
    if format == "shp":
        return exporter_shapefile(scenario_id)
    lignes = db.classement(scenario_id)
    df = pd.DataFrame(lignes)
    dims = pd.DataFrame(list(df.pop("scores_dimensions"))).add_prefix("score_")
    df = pd.concat([df.drop(columns="dimensions_critiques"), dims], axis=1)
    tampon = io.StringIO()
    df.to_csv(tampon, index=False, sep=";", decimal=",")
    nom = f"geoaccess_scenario_{scenario_id}.csv"
    return StreamingResponse(iter(["﻿" + tampon.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f"attachment; filename={nom}"})
