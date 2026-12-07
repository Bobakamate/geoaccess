"""Routes de la page Analyse (matrice de référence) et du chargement d'une autre région.

Sans état : rien n'est écrit dans la base, et les codes commune ne sont pas filtrés (contrairement à
/api/jeux, qui ne garde que les 146 communes de la région TTA).

Branchement dans main.py :
    import routes_analyse
    app.include_router(routes_analyse.router)

La matrice de référence est lue dans backend/fichiers/Matrice1.xlsx.
"""
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile

import calcul_critic

router = APIRouter(prefix="/api/analyse", tags=["analyse"])

FICHIER_REFERENCE = Path(__file__).with_name("fichiers") / "Matrice1.xlsx"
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
        raise HTTPException(404, f"Matrice de référence introuvable : copiez Matrice1.xlsx dans {FICHIER_REFERENCE.parent}.")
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


@router.post("/region")
async def region(fichier: UploadFile = File(...), nom: str = Form("")):
    """Calcule le même indice, avec la même méthode, sur la matrice d'une autre région."""
    df = await _lire_upload(fichier)
    try:
        resultat = calcul_critic.calculer(df)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"nom": nom.strip() or Path(fichier.filename).stem, **resultat}


@router.post("/region/export")
async def region_export(fichier: UploadFile = File(...)):
    df = await _lire_upload(fichier)
    try:
        return _xlsx(calcul_critic.vers_excel(df), f"indice_{Path(fichier.filename).stem}.xlsx")
    except ValueError as e:
        raise HTTPException(400, str(e))