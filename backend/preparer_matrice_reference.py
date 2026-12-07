"""Prépare donnees/matrice_reference.xlsx : la matrice de référence de la région TTA, avec les 7 critères de
l'indice GeoAccess (mêmes colonnes que le fichier modèle de l'onglet Analyses > Autre région).

Sources (dossier donnees/) :
  - indice_enclavement.xlsx (129 communes) : les 6 distances (écoles, santé, routes) et la part du territoire
    en forte pente ;
  - matrice_communes_criteresFinal.xlsx (79 communes) : les jours de fortes pluies par an.
    Pour les 50 autres communes, la valeur est estimée à partir des communes voisines (moyenne pondérée par
    l'inverse du carré de la distance entre centres de communes) ; la colonne pluie_estimee l'indique.

Exposition physique = (jours de fortes pluies normalisés + terrain accidenté normalisé) / 2, normalisation min-max.

Lancer une seule fois (le résultat est dans le dépôt) :
    py -3.12 preparer_matrice_reference.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

import calcul_critic

DONNEES = Path(__file__).resolve().parents[1] / "donnees"
SORTIE = DONNEES / "matrice_reference.xlsx"

DISTANCES = {   # colonne du fichier source -> colonne de la matrice de référence
    "dist_primaire_km": "dist_moy_primaire_km",
    "dist_college_km": "dist_moy_college_km",
    "dist_lycee_km": "dist_moy_lycee_km",
    "dist_sante_km": "dist_moy_sante_km",
    "dist_route_goudronnee_km": "dist_route_goudronnee_km",
    "dist_route_carrossable_km": "dist_route_carrossable_km",
}


def estimer(x: np.ndarray, y: np.ndarray, valeurs: np.ndarray, connus: np.ndarray, puissance: float = 2) -> np.ndarray:
    """Complète les valeurs manquantes par pondération inverse à la distance (IDW) à partir des valeurs connues."""
    res = valeurs.copy()
    kx = np.cos(np.radians(np.nanmean(y)))  # degrés de longitude ramenés à des degrés de latitude
    for i in np.where(~connus)[0]:
        d = np.hypot((x[connus] - x[i]) * kx, y[connus] - y[i])
        w = 1 / np.maximum(d, 1e-6) ** puissance
        res[i] = (w * valeurs[connus]).sum() / w.sum()
    return res


def main():
    h = pd.read_excel(DONNEES / "indice_enclavement.xlsx", sheet_name="donnees", dtype={"code_commune": str})
    m = pd.read_excel(DONNEES / "matrice_communes_criteresFinal.xlsx", dtype={"code_commune": str})
    t = h.merge(m[["code_commune", "jours_fortes_pluies_an"]], on="code_commune", how="left")

    connus = t["jours_fortes_pluies_an"].notna().to_numpy()
    t["pluie_estimee"] = np.where(connus, "non", "oui")
    t["jours_fortes_pluies_an"] = estimer(t["centroide_lon"].to_numpy(), t["centroide_lat"].to_numpy(),
                                          t["jours_fortes_pluies_an"].to_numpy(float), connus).round(1)
    t["pct_terrain_accidente"] = t["pct_surface_forte_pente"]

    sortie = t[["nom_fr", "province", "code_commune"]].rename(columns={"nom_fr": "nom_commune"})
    for source, cible in DISTANCES.items():
        sortie[cible] = t[source]
    composantes = t[["code_commune", "nom_fr", "jours_fortes_pluies_an", "pluie_estimee", "pct_terrain_accidente"]]
    sortie = calcul_critic.completer_composite(
        sortie.join(composantes[["jours_fortes_pluies_an", "pct_terrain_accidente"]]))[0]
    sortie[calcul_critic.COMPOSITE] = sortie[calcul_critic.COMPOSITE].round(4)
    sortie = sortie[["nom_commune", "province", "code_commune", *calcul_critic.CRITERES]]

    with pd.ExcelWriter(SORTIE) as xw:
        sortie.to_excel(xw, sheet_name="donnees", index=False)
        composantes.rename(columns={"nom_fr": "nom_commune"}).to_excel(xw, sheet_name="composantes", index=False)
        pd.DataFrame([{"code": c, "libelle": v[0], "unite": v[1]} for c, v in calcul_critic.CRITERES.items()]
                     ).to_excel(xw, sheet_name="criteres", index=False)
    print(f"{len(sortie)} communes, {connus.sum()} pluies mesurées, {(~connus).sum()} estimées -> {SORTIE}")
    print(sortie.describe().round(2).loc[["mean", "50%", "std", "min", "max"]].T.to_string())


if __name__ == "__main__":
    main()
