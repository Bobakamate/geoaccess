"""Calcul de l'indice d'enclavement : le code du script du projet, sans interaction.

Méthode (identique au script Python validé) :
  1. normalisation min-max orientée (1 = situation la plus défavorable, 0 = la moins défavorable) ;
  2. poids CRITIC : écart-type (ddof = 1) x somme des (1 - |corrélation de Pearson|) ;
  3. indice par agrégation géométrique pondérée avec plancher EPSILON, indice = 1 - accessibilité ;
  4. rang (1 = plus enclavée), 5 classes par quantiles du rang (Q1 = moins enclavées, Q5 = plus enclavées) ;
  5. comparaison avec un indice à poids égaux (même normalisation, même agrégation).

Le sens des 7 critères est fixe : tous « P » (une valeur élevée augmente l'enclavement).
Ce module ne lit aucun fichier du projet et n'écrit rien : il sert à la page Analyse, au chargement
d'une autre région et au script en ligne de commande, avec le même calcul partout.
"""
import io
import warnings

import numpy as np
import pandas as pd

# Paramètres fixes (ceux du script)
DDOF = 1          # écart-type d'échantillon (n - 1)
N_CLASSES = 5     # classes par quantiles
EPSILON = 0.01    # plancher de l'accessibilité (évite log(0))
MIN_COMMUNES = N_CLASSES

# Les 7 critères attendus, dans l'ordre de la matrice de référence. Sens : tous positifs.
CRITERES = {
    "contrainte_physique_climatique": ("Exposition physique (relief et pluies)", "indice 0-1"),
    "dist_moy_primaire_km": ("Distance par la route à l'école primaire", "km"),
    "dist_moy_college_km": ("Distance par la route au collège", "km"),
    "dist_moy_lycee_km": ("Distance par la route au lycée", "km"),
    "dist_moy_sante_km": ("Distance par la route au centre de santé", "km"),
    "dist_route_goudronnee_km": ("Distance à la route goudronnée", "km"),
    "dist_route_carrossable_km": ("Distance à la route carrossable", "km"),
}
SENS = {c: "P" for c in CRITERES}

# Le critère composite « exposition physique » peut être fourni tel quel, ou calculé à partir de ses deux
# composantes : chacune est normalisée min-max sur les communes du fichier, puis on fait la moyenne des deux.
COMPOSITE = "contrainte_physique_climatique"
COMPOSANTES = {
    "jours_fortes_pluies_an": ("Jours de fortes pluies par an", "jours/an"),
    "pct_terrain_accidente": ("Part du terrain accidenté (pente forte)", "%"),
}
LABELS = [f"Q{i}" for i in range(1, N_CLASSES + 1)]


# ------------------------------------------------------------------ lecture et contrôles
def lire_fichier(nom: str, contenu: bytes) -> pd.DataFrame:
    """Lit un .xlsx / .xls / .csv (première feuille, ou feuille « donnees » si elle existe)."""
    n = nom.lower()
    if n.endswith((".xlsx", ".xls")):
        feuilles = pd.read_excel(io.BytesIO(contenu), sheet_name=None, dtype={"code_commune": str})
        df = feuilles["donnees"] if "donnees" in feuilles else next(iter(feuilles.values()))
    elif n.endswith((".csv", ".txt")):
        texte = contenu.decode("utf-8-sig")
        premiere = texte.split("\n")[0]
        sep = ";" if premiere.count(";") > premiere.count(",") else ","
        df = pd.read_csv(io.StringIO(texte), sep=sep, dtype={"code_commune": str})
    else:
        raise ValueError("Format non pris en charge : utilisez un fichier .xlsx ou .csv.")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def completer_composite(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Calcule le critère composite s'il manque et que ses deux composantes sont dans le fichier."""
    if COMPOSITE in df.columns or not all(c in df.columns for c in COMPOSANTES):
        return df, []
    df = df.copy()
    normalisees = []
    for c in COMPOSANTES:
        x = pd.to_numeric(df[c], errors="coerce")
        etendue = x.max() - x.min()
        normalisees.append((x - x.min()) / etendue if etendue else x * 0.0)
    df[COMPOSITE] = (normalisees[0] + normalisees[1]) / 2
    return df, ["Exposition physique calculée par la plateforme : jours de fortes pluies et terrain accidenté, "
                "chacun ramené entre 0 et 1 (min-max sur les communes du fichier), puis moyenne des deux."]


def valider(df: pd.DataFrame):
    """Contrôles du script + vérification des 7 critères. Renvoie (identification, X, avertissements)."""
    avertissements = []
    manquantes = [c for c in CRITERES if c not in df.columns]
    if manquantes:
        texte = ", ".join(manquantes)
        if COMPOSITE in manquantes:
            absentes = [c for c in COMPOSANTES if c not in df.columns]
            texte += (f" (pour {COMPOSITE}, vous pouvez aussi donner ses deux composantes : "
                      + " et ".join(COMPOSANTES) + " ; il manque " + ", ".join(absentes) + ")")
        raise ValueError("Colonnes de critères manquantes : " + texte + ". Téléchargez le fichier modèle.")
    X = df[list(CRITERES)].apply(pd.to_numeric, errors="coerce")
    mauvais = X.columns[X.isna().any()].tolist()
    if mauvais:
        raise ValueError("Valeurs manquantes ou non numériques dans : " + ", ".join(mauvais)
                         + ". Complétez-les ou retirez les communes concernées.")
    if np.isinf(X.to_numpy(float)).any():
        raise ValueError("Valeurs infinies détectées.")
    if len(X) < MIN_COMMUNES:
        raise ValueError(f"Il faut au moins {MIN_COMMUNES} communes (le fichier en contient {len(X)}).")
    if len(X) < 20:
        avertissements.append(f"Seulement {len(X)} communes : les poids CRITIC (corrélations) sont peu fiables.")

    ident = [c for c in df.columns if c not in CRITERES and not pd.api.types.is_numeric_dtype(df[c])]
    ignorees = [c for c in df.columns if c not in CRITERES and c not in ident and c not in COMPOSANTES]
    if ignorees:
        avertissements.append("Colonnes numériques ignorées (hors des 7 critères) : " + ", ".join(ignorees) + ".")
    codes = df["code_commune"].dropna().astype(str).str.strip() if "code_commune" in df.columns else pd.Series(dtype=str)
    if codes[codes != ""].duplicated().any():
        avertissements.append("Codes commune en double : vérifiez le fichier.")
    return ident, X.astype(float), avertissements


# ------------------------------------------------------------------ méthode
def normaliser(X: pd.DataFrame, sens: dict):
    """Min-max orientée : 1 = situation la plus défavorable, 0 = la moins défavorable."""
    mn, mx = X.min(), X.max()
    rng = mx - mn
    constants = rng[rng == 0].index.tolist()
    if constants:
        warnings.warn(f"Critères constants exclus du calcul (poids 0) : {constants}")
    R = pd.DataFrame(index=X.index, columns=X.columns, dtype=float)
    for c in X.columns:
        if c in constants:
            R[c] = 0.0
        elif sens[c] == "P":
            R[c] = (X[c] - mn[c]) / rng[c]
        else:
            R[c] = (mx[c] - X[c]) / rng[c]
    return R, constants


def poids_critic(R: pd.DataFrame, constants: list):
    actifs = [c for c in R.columns if c not in constants]
    sigma = R[actifs].std(ddof=DDOF)
    corr = R[actifs].corr(method="pearson")
    conflit = (1 - corr.abs()).sum(axis=0)
    C = sigma * conflit
    w = C / C.sum()
    table = pd.DataFrame({"sigma": sigma, "somme_1_moins_r": conflit, "C": C, "poids": w})
    table = table.reindex(R.columns).fillna(0.0)
    table["poids_pct"] = 100 * table["poids"]
    return table, corr


def indice_produit(R: pd.DataFrame, poids: pd.Series) -> np.ndarray:
    A = EPSILON + (1 - EPSILON) * (1 - R.to_numpy())
    acces = np.exp((np.log(A) * poids.reindex(R.columns).to_numpy()).sum(axis=1))
    return 1 - acces


def _classes(indice: pd.Series) -> pd.Series:
    return pd.qcut(indice.rank(method="first"), N_CLASSES, labels=LABELS)


def calculer_tables(df: pd.DataFrame) -> dict:
    """Tout le calcul, sous forme de tableaux (utilisés par le JSON et par l'export Excel)."""
    df, notes = completer_composite(df)
    ident, X, avertissements = valider(df)
    with warnings.catch_warnings(record=True) as captures:
        warnings.simplefilter("always")
        R, constants = normaliser(X, SENS)
    avertissements += [str(w.message) for w in captures]

    table, corr = poids_critic(R, constants)
    table.insert(0, "sens", pd.Series(SENS))
    table = table.sort_values("poids", ascending=False)

    res = df[ident].copy()
    res["indice"] = indice_produit(R, table["poids"])
    res["rang"] = res["indice"].rank(ascending=False, method="min").astype(int)
    res["classe"] = _classes(res["indice"])

    actifs = [c for c in CRITERES if c not in constants]
    poids_egaux = pd.Series(0.0, index=list(CRITERES))
    poids_egaux[actifs] = 1 / len(actifs)
    res["indice_poids_egaux"] = indice_produit(R, poids_egaux)
    res["rang_poids_egaux"] = res["indice_poids_egaux"].rank(ascending=False, method="min").astype(int)
    res["classe_poids_egaux"] = _classes(res["indice_poids_egaux"])
    res = res.sort_values("rang")

    return {"ident": ident, "X": X, "R": R, "table": table, "corr": corr, "res": res, "df": df,
            "constants": constants, "avertissements": avertissements, "notes": notes}


# ------------------------------------------------------------------ sorties
def _py(x):
    """numpy -> types Python (JSON)."""
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating, float)):
        return None if np.isnan(x) else float(x)
    return x


def calculer(df: pd.DataFrame) -> dict:
    """Résultat complet au format JSON pour l'API."""
    t = calculer_tables(df)
    X, R, table, corr, res = t["X"], t["R"], t["table"], t["corr"], t["res"]

    poids = [{"code": c, "libelle": CRITERES[c][0], "unite": CRITERES[c][1], "sens": r["sens"],
              "sigma": float(r["sigma"]), "somme_1_moins_r": float(r["somme_1_moins_r"]),
              "poids": float(r["poids"]), "poids_pct": float(r["poids_pct"])}
             for c, r in table.iterrows()]

    communes = []
    for idx, ligne in res.iterrows():
        d = {c: _py(ligne[c]) for c in t["ident"]}
        d.update({k: _py(ligne[k]) for k in ("indice", "rang", "indice_poids_egaux", "rang_poids_egaux")})
        d["classe"] = str(ligne["classe"])
        d["classe_poids_egaux"] = str(ligne["classe_poids_egaux"])
        d["valeurs"] = {c: _py(X.at[idx, c]) for c in CRITERES}
        d["normalisees"] = {c: _py(R.at[idx, c]) for c in CRITERES}
        communes.append(d)

    ecart = (res["rang"] - res["rang_poids_egaux"]).abs()
    comparaison = {
        "spearman": _py(res["rang"].corr(res["rang_poids_egaux"])),   # corrélation des rangs
        "ecart_moyen_rang": _py(ecart.mean()),
        "ecart_max_rang": _py(ecart.max()),
        "nb_changent_classe": int((res["classe"] != res["classe_poids_egaux"]).sum()),
    }
    stats = [{"code": c, "libelle": CRITERES[c][0], "unite": CRITERES[c][1], "min": _py(X[c].min()),
              "max": _py(X[c].max()), "moyenne": _py(X[c].mean()), "mediane": _py(X[c].median())}
             for c in CRITERES]
    return {
        "n_communes": int(len(res)),
        "parametres": {"ddof": DDOF, "epsilon": EPSILON, "n_classes": N_CLASSES},
        "poids": poids,
        "communes": communes,
        "classes": {k: int(v) for k, v in res["classe"].value_counts().sort_index().items()},
        "correlation": {"codes": list(corr.columns), "matrice": corr.round(6).to_numpy().tolist()},
        "comparaison_poids_egaux": comparaison,
        "statistiques": stats,
        "avertissements": t["avertissements"],
        "notes": t["notes"],
    }


def vers_excel(df: pd.DataFrame) -> bytes:
    """Mêmes 4 feuilles que le script : poids, indice_classement, matrice_normalisee, correlation."""
    t = calculer_tables(df)
    tampon = io.BytesIO()
    with pd.ExcelWriter(tampon, engine="openpyxl") as xw:
        t["table"].to_excel(xw, sheet_name="poids")
        t["res"].to_excel(xw, sheet_name="indice_classement", index=False)
        pd.concat([t["df"][t["ident"]], t["R"]], axis=1).to_excel(xw, sheet_name="matrice_normalisee", index=False)
        t["corr"].to_excel(xw, sheet_name="correlation")
    return tampon.getvalue()


def modele_excel() -> bytes:
    """Fichier modèle à remplir pour une autre région : en-têtes attendus et description des critères."""
    colonnes = [c for c in CRITERES if c != COMPOSITE]
    donnees = pd.DataFrame(columns=["nom_commune", "province", "code_commune", *colonnes, *COMPOSANTES])
    lignes = [{"code": c, "libelle": v[0], "unite": v[1], "sens": "P (valeur élevée = plus enclavé)", "remarque": ""}
              for c, v in CRITERES.items() if c != COMPOSITE]
    lignes += [{"code": c, "libelle": v[0], "unite": v[1], "sens": "P (valeur élevée = plus enclavé)",
                "remarque": "composante de l'exposition physique, calculée par la plateforme"}
               for c, v in COMPOSANTES.items()]
    criteres = pd.DataFrame(lignes)
    tampon = io.BytesIO()
    with pd.ExcelWriter(tampon, engine="openpyxl") as xw:
        donnees.to_excel(xw, sheet_name="donnees", index=False)
        criteres.to_excel(xw, sheet_name="criteres", index=False)
    return tampon.getvalue()