"""Moteur multicritère : de la matrice « communes × critères » à l'indice d'enclavement.

C'est LE fichier à modifier quand l'équipe aura choisi sa méthode définitive
(il suffit souvent de changer METHODE_PAR_DEFAUT).

Entrée  : une matrice (une ligne par commune, une colonne par critère) et une méthode (dict).
Sortie  : pour chaque commune, le score (0 = accessible, 100 = très enclavé), le rang, la classe,
          les dimensions critiques et le score de chaque dimension.

Les 6 étapes :
  1. nettoyer   : garder les critères choisis, écarter les communes incomplètes, log / winsorisation
  2. orienter   : retourner les critères où « plus haut = moins enclavé » (sens = -1)
  3. normaliser : min-max (0 à 100) ou score z
  4. pondérer   : poids des critères (égaux, manuels, entropie, CRITIC) dans chaque dimension,
                  puis poids des dimensions (égaux par défaut)
  5. agréger    : moyenne arithmétique, moyenne géométrique, TOPSIS ou VIKOR
  6. classer    : quantiles ou seuils fixes
"""
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

METHODE_PAR_DEFAUT = {
    "normalisation": "minmax",      # minmax | zscore
    "ponderation": "egale",         # egale | manuelle | entropie | critic
    "agregation": "arithmetique",   # arithmetique | geometrique | topsis | vikor
    "classification": "quantiles",  # quantiles | seuils
    "nb_classes": 5,
    "dimensions_egales": False,     # le calcul se fait critère par critère : les poids portent sur les critères
    "poids_dimensions": {},         # {"routes": 2, ...} ; vide = toutes les dimensions à poids égal
    # Un élément par critère retenu. Vide = tous les critères du jeu qui ont une dimension.
    "criteres": [],  # [{"code": "dist_sante_km", "dimension": "sante", "sens": 1, "transformation": "aucune", "poids": 1}]
}

NOMS_CLASSES = {
    3: ["faible", "moyen", "fort"],
    4: ["faible", "moyen", "fort", "très fort"],
    5: ["très faible", "faible", "moyen", "fort", "très fort"],
}

SEUIL_CRITIQUE = 0.75  # un critère est « critique » si la commune est dans les 25 % les plus enclavées pour lui
EPSILON = 0.01         # moyenne géométrique : plancher de l'accès, pour éviter log(0) (valeur du script de l'équipe)


# ---------------------------------------------------------------- 1. nettoyer
def nettoyer(matrice: pd.DataFrame, criteres: list) -> tuple[pd.DataFrame, list, list]:
    """Renvoie la matrice propre, la liste des critères gardés et les avertissements."""
    avertissements = []
    codes = [c["code"] for c in criteres if c["code"] in matrice.columns]
    X = matrice[codes].astype(float)

    # On n'invente jamais de valeur : une commune incomplète est écartée et signalée.
    incompletes = X.index[X.isna().any(axis=1)]
    if len(incompletes):
        avertissements.append(f"{len(incompletes)} commune(s) écartée(s) car il leur manque une valeur : "
                              + ", ".join(map(str, incompletes[:10])) + (" …" if len(incompletes) > 10 else ""))
        X = X.drop(incompletes)

    gardes = []
    for c in criteres:
        code = c["code"]
        if code not in X.columns:
            avertissements.append(f"Critère « {code} » absent du jeu de données : ignoré.")
            continue
        if X[code].nunique() <= 1:
            avertissements.append(f"Critère « {code} » constant : il ne distingue aucune commune, il est écarté.")
            X = X.drop(columns=code)
            continue
        transformation = c.get("transformation", "aucune")
        if transformation == "log":
            if X[code].min() <= -1:
                avertissements.append(f"Log impossible sur « {code} » (valeurs ≤ -1) : transformation ignorée.")
            else:
                X[code] = np.log1p(X[code])
        elif transformation == "winsor":
            X[code] = X[code].clip(X[code].quantile(0.01), X[code].quantile(0.99))
        gardes.append(c)
    return X, gardes, avertissements


# ---------------------------------------------------------------- 2. orienter
def orienter(X: pd.DataFrame, criteres: list) -> pd.DataFrame:
    """Après cette étape, pour tous les critères : plus haut = plus enclavé."""
    sens = pd.Series({c["code"]: c.get("sens", 1) for c in criteres})
    return X * sens[X.columns]


# ---------------------------------------------------------------- 3. normaliser
def minmax(X: pd.DataFrame) -> pd.DataFrame:
    return 100 * (X - X.min()) / (X.max() - X.min())


def normaliser(X: pd.DataFrame, mode: str) -> pd.DataFrame:
    if mode == "zscore":
        return (X - X.mean()) / X.std()
    return minmax(X)


# ---------------------------------------------------------------- 4. pondérer
def poids_entropie(X: pd.DataFrame) -> pd.Series:
    """Plus un critère varie entre les communes, plus il pèse."""
    P = minmax(X) / 100 + 1e-9
    P = P / P.sum()
    entropie = -(P * np.log(P)).sum() / np.log(len(P))
    d = 1 - entropie
    return d / d.sum()


def poids_critic(X: pd.DataFrame) -> pd.Series:
    """Pèse plus un critère qui varie beaucoup ET qui n'est pas redondant avec les autres."""
    N = minmax(X) / 100
    information = N.std() * (1 - N.corr()).sum()
    return information / information.sum()


def ponderer(X: pd.DataFrame, criteres: list, mode: str, poids_dimensions: dict,
             dimensions_egales: bool = True) -> pd.Series:
    """Poids final de chaque critère = poids de sa dimension × poids du critère dans sa dimension."""
    dim = pd.Series({c["code"]: c["dimension"] for c in criteres})[X.columns]
    if mode == "entropie":
        w = poids_entropie(X)
    elif mode == "critic":
        w = poids_critic(X)
    elif mode == "manuelle":
        w = pd.Series({c["code"]: float(c.get("poids", 1)) for c in criteres})[X.columns]
    else:
        w = pd.Series(1.0, index=X.columns)
    if not dimensions_egales:
        return w / w.sum()                                  # à plat : les dimensions ne comptent pas
    w = w / w.groupby(dim).transform("sum")                 # dans chaque dimension, les poids font 1
    W = pd.Series({d: float(poids_dimensions.get(d, 1)) for d in dim.unique()})
    W = W / W.sum()                                         # les poids des dimensions font 1
    return w * dim.map(W)


# ---------------------------------------------------------------- 5. agréger
def scores_dimensions(M: pd.DataFrame, poids: pd.Series, criteres: list) -> pd.DataFrame:
    """Score de chaque dimension (0 à 100) : moyenne pondérée de ses critères min-max."""
    dim = pd.Series({c["code"]: c["dimension"] for c in criteres})[M.columns]
    return pd.DataFrame({d: (M[cols] * poids[cols]).sum(axis=1) / poids[cols].sum()
                         for d, cols in dim.groupby(dim).groups.items()})


def agreger(N: pd.DataFrame, M: pd.DataFrame, S: pd.DataFrame, poids: pd.Series,
            criteres: list, mode: str) -> pd.Series:
    """N : matrice normalisée selon la méthode ; M : min-max ; S : scores des dimensions."""
    if mode == "geometrique":
        # Limite la compensation : un très mauvais score dans une dimension n'est plus effacé par les autres.
        # On multiplie les ACCÈS (1 - enclavement), comme le script CRITIC de l'équipe : une dimension proche
        # de 100 fait tomber l'accès près de 0, donc l'indice près de 100. (Multiplier les scores d'enclavement
        # ferait l'inverse : une seule bonne dimension tirerait tout l'indice vers 0.)
        dim = pd.Series({c["code"]: c["dimension"] for c in criteres})[M.columns]
        W = poids.groupby(dim).sum()
        acces = EPSILON + (1 - EPSILON) * (1 - S / 100)
        return 100 * (1 - np.exp((np.log(acces) * W[S.columns]).sum(axis=1)))
    if mode == "topsis":
        V = N * poids
        d_plus = np.sqrt(((V - V.max()) ** 2).sum(axis=1))   # distance à la commune la plus enclavée possible
        d_moins = np.sqrt(((V - V.min()) ** 2).sum(axis=1))  # distance à la commune la plus accessible possible
        return 100 * d_moins / (d_plus + d_moins)
    if mode == "vikor":
        ecart = (N.max() - N) / (N.max() - N.min())         # 0 = au plus enclavé sur ce critère
        s, r = (ecart * poids).sum(axis=1), (ecart * poids).max(axis=1)
        q = 0.5 * (s - s.min()) / (s.max() - s.min()) + 0.5 * (r - r.min()) / (r.max() - r.min())
        return 100 * (1 - q)
    indice = (N * poids).sum(axis=1)
    return indice if N.min().min() >= 0 else minmax(indice.to_frame()).iloc[:, 0]  # score z : on ramène à 0-100


# ---------------------------------------------------------------- 6. classer
def classer(score: pd.Series, mode: str, nb: int) -> pd.Series:
    noms = NOMS_CLASSES.get(nb, [f"classe {i + 1}" for i in range(nb)])
    if mode == "seuils":
        return pd.cut(score, bins=np.linspace(0, 100, nb + 1), labels=noms, include_lowest=True)
    try:
        return pd.qcut(score, nb, labels=noms)
    except ValueError:  # trop d'ex aequo : on découpe sur le rang
        return pd.qcut(score.rank(method="first"), nb, labels=noms)


# ---------------------------------------------------------------- calcul complet
def calculer(matrice: pd.DataFrame, methode: dict) -> tuple[pd.DataFrame, dict, list]:
    """matrice : index = code commune. Renvoie (résultats, poids utilisés, avertissements)."""
    m = {**METHODE_PAR_DEFAUT, **methode}
    # Calcul critère par critère (comme le script de l'équipe) : chaque critère est son propre groupe,
    # les poids portent directement sur les critères. Le thème d'un critère ne sert qu'à choisir l'action proposée.
    criteres = [{**c, "dimension": c["code"]} for c in m["criteres"]]
    m["dimensions_egales"] = False
    if len(criteres) < 2:
        raise ValueError("Il faut au moins 2 critères.")

    X, criteres, avertissements = nettoyer(matrice, criteres)
    if X.shape[1] < 2 or len(X) < m["nb_classes"]:
        raise ValueError("Pas assez de critères ou de communes après nettoyage.")
    X = orienter(X, criteres)
    N = normaliser(X, m["normalisation"])
    M = minmax(X)
    poids = ponderer(X, criteres, m["ponderation"], m["poids_dimensions"], m["dimensions_egales"])
    S = scores_dimensions(M, poids, criteres)
    score = agreger(N, M, S, poids, criteres, m["agregation"])

    critiques = S >= S.quantile(SEUIL_CRITIQUE)
    score = score.round(1)  # deux communes au même score affiché ont le même rang
    res = pd.DataFrame({
        "score": score,
        "rang": score.rank(ascending=False, method="min").astype(int),
        "classe": classer(score, m["classification"], m["nb_classes"]).astype(str),
        "nb_dimensions_critiques": critiques.sum(axis=1).astype(int),
    })
    res["scores_dimensions"] = S.round(1).to_dict(orient="records")
    res["dimensions_critiques"] = [list(S.columns[ligne]) for ligne in critiques.values]
    return res, poids.round(4).to_dict(), avertissements


# ---------------------------------------------------------------- comparer deux scénarios
def comparer(a: pd.DataFrame, b: pd.DataFrame, top: int = 20) -> dict:
    """a, b : index = code commune, colonnes score et rang."""
    communs = a.index.intersection(b.index)
    a, b = a.loc[communs], b.loc[communs]
    rho = spearmanr(a.score, b.score)[0]
    top_a, top_b = set(a.nsmallest(top, "rang").index), set(b.nsmallest(top, "rang").index)
    ecart = (b.rang - a.rang).sort_values(key=abs, ascending=False)
    return {
        "nb_communes": len(communs),
        "correlation_rang": round(float(rho), 3),
        "top": top,
        "communes_communes_top": len(top_a & top_b),
        "plus_grands_ecarts": [{"code": c, "rang_a": int(a.rang[c]), "rang_b": int(b.rang[c]), "ecart": int(e)}
                               for c, e in ecart.head(10).items()],
    }
