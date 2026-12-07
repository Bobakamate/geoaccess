"""Lecture des fichiers importés (Excel ou CSV) et contrôle qualité de la matrice.

Format attendu : une ligne par commune, une colonne `code_commune` (code HCP, ex. 01.051.03.01)
et une colonne par critère. Une feuille `criteres` facultative (code, libelle, unite, dimension, sens)
complète ou remplace le catalogue ci-dessous.
"""
import io
from pathlib import Path

import numpy as np
import pandas as pd

# Dimensions de l'enclavement et action proposée quand une commune y est critique.
DIMENSIONS = [
    ("routes", "Accès routier", "Revêtir la piste d'accès ou l'inscrire au programme des routes rurales"),
    ("education", "Éducation de base", "Transport scolaire, internat ou école satellite"),
    ("lycee", "Enseignement secondaire", "Transport scolaire et internat pour les lycéens"),
    ("sante", "Santé", "Centre de santé de proximité ou unité médicale mobile"),
    ("eau", "Eau potable", "Raccordement des douars au réseau d'eau potable"),
    ("equipement", "Électricité", "Raccordement des ménages au réseau électrique"),
    ("relief", "Relief", "Ouvrages de franchissement et pistes adaptées à la pente"),
    ("climat", "Pluie et neige", "Entretien et déneigement des routes en hiver"),
]

# Critères connus : code -> (libellé, unité, dimension, sens, rôle).
# sens = 1 : plus haut = plus enclavé ; sens = -1 : plus haut = moins enclavé.
# rôle : « critere » (proposé dans l'indice), « info » (affiché seulement), « validation » (pour vérifier l'indice).
CATALOGUE = {
    # Jeu « indice actuel » (HCP RGPH 2024 au douar + MNT)
    "dist_route_goudronnee_km": ("Distance à la route goudronnée", "km", "routes", 1, "critere"),
    "dist_route_carrossable_km": ("Distance à la route carrossable", "km", "routes", 1, "critere"),
    "pct_pop_loin_route_goudronnee": ("Population à plus de 2 km d'une route goudronnée", "%", "routes", 1, "critere"),
    "dist_primaire_km": ("Distance à l'école primaire", "km", "education", 1, "critere"),
    "pct_pop_loin_primaire": ("Population à plus de 2 km d'une école primaire", "%", "education", 1, "critere"),
    "dist_college_km": ("Distance au collège", "km", "education", 1, "critere"),
    "pct_pop_loin_college": ("Population à plus de 5 km d'un collège", "%", "education", 1, "critere"),
    "dist_lycee_km": ("Distance au lycée", "km", "lycee", 1, "critere"),
    "pct_pop_loin_lycee": ("Population à plus de 10 km d'un lycée", "%", "lycee", 1, "critere"),
    "dist_sante_km": ("Distance au centre de santé", "km", "sante", 1, "critere"),
    "pct_pop_loin_sante": ("Population à plus de 5 km d'un centre de santé", "%", "sante", 1, "critere"),
    "pct_sans_eau_courante": ("Population rurale sans eau courante", "%", "eau", 1, "critere"),
    "pente_lieux_habites_deg": ("Pente aux lieux habités", "°", "relief", 1, "critere"),
    "pct_surface_forte_pente": ("Territoire en forte pente (> 15°)", "%", "relief", 1, "critere"),
    "ipm": ("Indice de pauvreté multidimensionnelle", "%", None, 1, "validation"),
    # Matrice des critères (fiche de critères marocaines)
    "taux_accessibilite_route_goudronnee_pct": ("Taux d'accessibilité à la route goudronnée", "%", "routes", -1, "critere"),
    "dist_moy_ecole_primaire_km": ("Distance par la route à l'école primaire", "km", "education", 1, "critere"),
    "dist_moy_primaire_km": ("Distance par la route à l'école primaire", "km", "education", 1, "critere"),
    "dist_moy_college_km": ("Distance par la route au collège", "km", "education", 1, "critere"),
    "dist_moy_lycee_km": ("Distance par la route au lycée", "km", "lycee", 1, "critere"),
    "dist_moy_sante_km": ("Distance par la route au centre de santé", "km", "sante", 1, "critere"),
    "dist_moy_hopital_km": ("Distance par la route à l'hôpital", "km", "sante", 1, "critere"),
    "sans_eau_courante_pct": ("Ménages sans eau courante", "%", "eau", 1, "critere"),
    "electricite_ensemble_pct": ("Ménages raccordés à l'électricité", "%", "equipement", -1, "critere"),
    "pct_terrain_accidente": ("Terrain accidenté (pente ≥ 15 %)", "%", "relief", 1, "critere"),
    "indice_pluie": ("Indice de fortes pluies", "0-100", "climat", 1, "critere"),
    "indice_neige": ("Indice de neige", "0-100", "climat", 1, "critere"),
    "icdl_ondh_2014": ("Indice de développement local (ONDH 2014)", "0-1", None, -1, "validation"),
    "taux_pauvrete_multidimensionnelle_pct": ("Taux de pauvreté multidimensionnelle", "%", None, 1, "validation"),
    "jours_fortes_pluies_an": ("Jours de fortes pluies (≥ 20 mm) par an", "j/an", "climat", 1, "critere"),
    "contrainte_physique_climatique": ("Exposition physique (relief et pluies)", "indice 0-1", "relief", 1, "critere"),
    # Comptages bruts : ils dépendent de la taille de la commune, à rapporter à la population avant l'indice
    "population_desservie_route_goudronnee": ("Population desservie par une route goudronnée", "hab.", None, -1, "info"),
    "population_communes": ("Population des douars", "hab.", None, 1, "info"),
    "menages_communes": ("Ménages des douars", "", None, 1, "info"),
    "nb_maisons": ("Nombre de maisons", "", None, 1, "info"),
    "superficie_km2": ("Superficie", "km²", None, 1, "info"),
    "densite_hab_km2": ("Densité de population", "hab./km²", None, -1, "info"),
    "menages_par_douar": ("Ménages par douar", "", None, -1, "info"),
    "habitants_par_douar": ("Habitants par douar", "hab.", None, -1, "info"),
    "km_piste": ("Longueur de pistes", "km", None, 1, "info"),
    "nb_douars": ("Nombre de douars", "", None, 1, "info"),
    "population_douars": ("Population des douars", "hab.", None, 1, "info"),
    "pop_douars": ("Population des douars", "hab.", None, 1, "info"),
}


def lire_fichier(nom: str, contenu: bytes) -> tuple[pd.DataFrame, dict]:
    """Renvoie (matrice indexée par code_commune, métadonnées des critères trouvées dans le fichier)."""
    if nom.lower().endswith((".xlsx", ".xls")):
        feuilles = pd.read_excel(io.BytesIO(contenu), sheet_name=None, dtype={"code_commune": str})
        nom_donnees = "donnees" if "donnees" in feuilles else next(iter(feuilles))
        df = feuilles[nom_donnees]
        meta = feuilles.get("criteres")
    elif nom.lower().endswith(".csv"):
        texte = contenu.decode("utf-8-sig")
        sep = ";" if texte.split("\n")[0].count(";") > texte.split("\n")[0].count(",") else ","
        df = pd.read_csv(io.StringIO(texte), sep=sep, dtype={"code_commune": str})
        meta = None
    else:
        raise ValueError("Format non pris en charge : utilisez un fichier .xlsx ou .csv.")

    if "code_commune" not in df.columns:
        raise ValueError("Colonne « code_commune » introuvable : elle sert à relier chaque ligne à sa commune.")
    df["code_commune"] = df["code_commune"].astype(str).str.strip()
    df = df.drop_duplicates("code_commune").set_index("code_commune")
    df = df.apply(pd.to_numeric, errors="coerce").dropna(axis=1, how="all")  # colonnes numériques seulement

    criteres = {}
    if meta is not None and "code" in meta.columns:
        for _, ligne in meta.iterrows():
            criteres[str(ligne["code"])] = {k: ligne[k] for k in ("libelle", "unite", "dimension", "sens")
                                            if k in meta.columns and pd.notna(ligne[k])}
    return df, criteres


def description(code: str, meta_fichier: dict | None = None) -> dict:
    """Libellé, unité, dimension, sens et rôle d'un critère (fichier > catalogue > valeurs par défaut)."""
    libelle, unite, dimension, sens, role = CATALOGUE.get(code, (code, "", None, 1, "critere"))
    d = {"code": code, "libelle": libelle, "unite": unite, "dimension": dimension, "sens": sens, "role": role}
    d.update((meta_fichier or {}).get(code, {}))
    d["sens"] = int(d["sens"])
    return d


def diagnostiquer(df: pd.DataFrame, codes_connus: set) -> list[dict]:
    """Contrôle qualité de la matrice. Chaque anomalie : niveau (erreur, alerte, info), critère, message."""
    anomalies = []

    def ajouter(niveau, critere, message):
        anomalies.append({"niveau": niveau, "critere": critere, "message": message})

    inconnues = [c for c in df.index if c not in codes_connus]
    if inconnues:
        ajouter("erreur", None, f"{len(inconnues)} code(s) commune inconnu(s), lignes ignorées : "
                + ", ".join(inconnues[:8]) + (" …" if len(inconnues) > 8 else ""))
    df = df[df.index.isin(codes_connus)]
    ajouter("info", None, f"{len(df)} communes reconnues, {df.shape[1]} colonnes numériques.")

    for col in df.columns:
        s = df[col]
        if s.isna().any():
            ajouter("alerte", col, f"{int(s.isna().sum())} valeur(s) manquante(s) : ces communes seront écartées "
                                   "du calcul si le critère est retenu (jamais remplacées par 0).")
        if s.nunique() <= 1:
            ajouter("alerte", col, "Colonne constante : elle ne distingue aucune commune.")
            continue
        asym, kurt = s.skew(), s.kurt()
        if (abs(asym) > 2 and kurt > 3.5) or kurt > 10:
            ajouter("alerte", col, f"Valeurs extrêmes (asymétrie {asym:.1f}, kurtosis {kurt:.1f}) : "
                                   "envisager une transformation log ou une winsorisation (guide JRC).")
        if (s <= 0).any():
            ajouter("info", col, "Contient des valeurs nulles ou négatives : à surveiller pour le log "
                                 "et la moyenne géométrique.")

    corr = df.loc[:, df.nunique() > 1].corr()
    for i, a in enumerate(corr.columns):
        for b in corr.columns[i + 1:]:
            if abs(corr.loc[a, b]) > 0.9:
                ajouter("alerte", a, f"Très corrélé à « {b} » (r = {corr.loc[a, b]:.2f}) : "
                                     "les deux disent presque la même chose, n'en garder qu'un.")
    return anomalies


ORIGINES = Path(__file__).with_name("fichiers")  # copie d'origine de chaque matrice : jeu_<id>_origine.csv


def chemin_origine(jeu_id: int) -> Path:
    return ORIGINES / f"jeu_{jeu_id}_origine.csv"


def sauver_origine(jeu_id: int, df: pd.DataFrame):
    """Garde la matrice telle qu'importée, pour pouvoir la réinitialiser plus tard."""
    ORIGINES.mkdir(exist_ok=True)
    df.rename_axis("code_commune").to_csv(chemin_origine(jeu_id), encoding="utf-8")


def lire_origine(jeu_id: int) -> pd.DataFrame | None:
    chemin = chemin_origine(jeu_id)
    if not chemin.exists():
        return None
    return pd.read_csv(chemin, dtype={"code_commune": str}).set_index("code_commune")


def en_valeurs(df: pd.DataFrame) -> list[tuple]:
    """Matrice -> lignes (commune, critère, valeur) pour la table `valeur`."""
    longue = df.reset_index().melt(id_vars="code_commune", var_name="critere", value_name="valeur")
    longue["valeur"] = longue["valeur"].astype(object).where(longue["valeur"].notna(), None)
    return [(r.code_commune, r.critere, None if r.valeur is None else float(r.valeur))
            for r in longue.itertuples(index=False)]


def nettoyer_nombre(x):
    """Pour le JSON : NaN -> None."""
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else x
