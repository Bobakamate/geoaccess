"""Accès à la base PostGIS : connexion et toutes les requêtes SQL de l'application.

Les tables sont dans le schéma `plateforme` (créées par init_db.py).
Les paramètres de connexion sont lus dans le fichier .env (voir .env.example).
"""
import json
import os
from contextlib import contextmanager
from pathlib import Path

import geopandas as gpd
import pandas as pd
import psycopg2
import shapely
import psycopg2.extras
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))


@contextmanager
def connexion():
    conn = psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"), port=os.getenv("DB_PORT", "5432"),
        user=os.getenv("DB_USER", "postgres"), password=os.getenv("DB_PASSWORD", ""),
        dbname=os.getenv("DB_NAME", "geoaccess"), options="-c search_path=plateforme,public",
    )
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def lire(sql: str, params=None) -> list[dict]:
    with connexion() as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]


def lire_un(sql: str, params=None) -> dict | None:
    lignes = lire(sql, params)
    return lignes[0] if lignes else None


# ---------------------------------------------------------------- territoire
def codes_communes() -> set:
    return {r["code"] for r in lire("SELECT code FROM commune")}


def provinces() -> list[dict]:
    return lire("SELECT code, nom FROM province ORDER BY nom")


def dimensions() -> list[dict]:
    return lire("SELECT code, libelle, action FROM dimension ORDER BY ordre")


def carte(scenario_id: int) -> dict:
    """Toutes les communes (GeoJSON) avec leur résultat dans le scénario (vide si la commune n'y est pas)."""
    lignes = lire("""
        SELECT c.code, c.nom_fr, c.nom_ar, p.nom AS province, c.population,
               r.score, r.rang, r.classe, r.nb_dimensions_critiques, r.scores_dimensions,
               ST_AsGeoJSON(ST_SimplifyPreserveTopology(c.geom, 0.0005), 5) AS geom
        FROM commune c
        JOIN province p ON p.code = c.province_code
        LEFT JOIN resultat r ON r.commune_code = c.code AND r.scenario_id = %s
        ORDER BY c.code""", (scenario_id,))
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": json.loads(l.pop("geom")), "properties": l} for l in lignes]}


# ---------------------------------------------------------------- jeux de données et critères
def jeux() -> list[dict]:
    return lire("""SELECT j.id, j.nom, j.source, j.date_import, j.nb_communes,
                          (SELECT count(DISTINCT critere_code) FROM valeur v WHERE v.jeu_id = j.id) AS nb_criteres
                   FROM jeu_donnees j ORDER BY j.id""")


def jeu(jeu_id: int) -> dict | None:
    return lire_un("SELECT * FROM jeu_donnees WHERE id = %s", (jeu_id,))


def creer_jeu_vide(nom: str, communes: list[str]) -> int:
    """Matrice sans colonne, à remplir avec des critères calculés à partir des couches."""
    return lire_un("""INSERT INTO jeu_donnees (nom, source, nb_communes, communes)
                      VALUES (%s, 'calculée par la plateforme', %s, %s) RETURNING id""",
                   (nom, len(communes), communes))["id"]


def enregistrer_jeu(nom: str, source: str, matrice: pd.DataFrame, criteres: list[dict], valeurs: list[tuple]) -> int:
    """Crée le jeu, ajoute les critères inconnus au catalogue, puis insère toutes les valeurs."""
    with connexion() as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO jeu_donnees (nom, source, nb_communes, communes) VALUES (%s, %s, %s, %s) RETURNING id",
                    (nom, source, len(matrice), list(matrice.index)))
        jeu_id = cur.fetchone()[0]
        for c in criteres:
            cur.execute("""INSERT INTO critere (code, libelle, unite, dimension_code, sens, role)
                           VALUES (%(code)s, %(libelle)s, %(unite)s, %(dimension)s, %(sens)s, %(role)s)
                           ON CONFLICT (code) DO NOTHING""", c)
        psycopg2.extras.execute_values(
            cur, "INSERT INTO valeur (jeu_id, commune_code, critere_code, valeur) VALUES %s",
            [(jeu_id, *v) for v in valeurs])
    return jeu_id


def criteres_du_jeu(jeu_id: int) -> list[dict]:
    """Critères présents dans le jeu, avec leurs réglages par défaut et quelques statistiques."""
    return lire("""
        SELECT k.code, k.libelle, k.unite, k.dimension_code AS dimension, k.sens, k.transformation, k.role, k.origine,
               count(v.valeur) AS nb_valeurs, round(min(v.valeur)::numeric, 2) AS min,
               round(avg(v.valeur)::numeric, 2) AS moyenne, round(max(v.valeur)::numeric, 2) AS max
        FROM valeur v JOIN critere k ON k.code = v.critere_code
        WHERE v.jeu_id = %s
        GROUP BY k.code ORDER BY k.dimension_code NULLS LAST, k.code""", (jeu_id,))


def matrice(jeu_id: int) -> pd.DataFrame:
    """La matrice communes × critères d'un jeu (index = code commune)."""
    lignes = lire("SELECT commune_code, critere_code, valeur FROM valeur WHERE jeu_id = %s", (jeu_id,))
    df = pd.DataFrame(lignes, columns=["commune_code", "critere_code", "valeur"])
    m = df.pivot(index="commune_code", columns="critere_code", values="valeur").astype(float)
    return m.reindex(jeu(jeu_id)["communes"])  # garde aussi les communes d'un jeu encore sans critère


def ajouter_critere(jeu_id: int, critere: dict, serie: pd.Series):
    """Ajoute (ou remplace) une colonne calculée dans un jeu, pour les communes du jeu seulement."""
    serie = serie.reindex(jeu(jeu_id)["communes"])
    with connexion() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO critere (code, libelle, unite, dimension_code, sens, role, origine)
                       VALUES (%(code)s, %(libelle)s, %(unite)s, %(dimension)s, %(sens)s, 'critere', %(origine)s)
                       ON CONFLICT (code) DO UPDATE SET libelle = EXCLUDED.libelle, unite = EXCLUDED.unite,
                         dimension_code = EXCLUDED.dimension_code, sens = EXCLUDED.sens, role = 'critere',
                         origine = EXCLUDED.origine""", critere)
        cur.execute("DELETE FROM valeur WHERE jeu_id = %s AND critere_code = %s", (jeu_id, critere["code"]))
        psycopg2.extras.execute_values(
            cur, "INSERT INTO valeur (jeu_id, commune_code, critere_code, valeur) VALUES %s",
            [(jeu_id, c, critere["code"], None if pd.isna(v) else float(v)) for c, v in serie.items()])


def remplacer_valeurs(jeu_id: int, valeurs: list[tuple]):
    """Remet le jeu dans l'état donné : toutes ses valeurs actuelles (y compris calculées) sont remplacées."""
    with connexion() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM valeur WHERE jeu_id = %s", (jeu_id,))
        psycopg2.extras.execute_values(
            cur, "INSERT INTO valeur (jeu_id, commune_code, critere_code, valeur) VALUES %s",
            [(jeu_id, *v) for v in valeurs])


def supprimer_jeu(jeu_id: int):
    """Supprime la matrice, ses valeurs et les résultats calculés dessus."""
    with connexion() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM jeu_donnees WHERE id = %s", (jeu_id,))


def supprimer_critere(jeu_id: int, code: str):
    with connexion() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM valeur WHERE jeu_id = %s AND critere_code = %s", (jeu_id, code))


def tableau_matrice(jeu_id: int) -> list[dict]:
    """La matrice prête à afficher : une ligne par commune avec son nom et sa province."""
    noms = pd.DataFrame(lire("""SELECT c.code, c.nom_fr, p.nom AS province FROM commune c
                                JOIN province p ON p.code = c.province_code""")).set_index("code")
    t = noms.join(matrice(jeu_id), how="right").reset_index(names="code")
    return json.loads(t.to_json(orient="records"))


# ---------------------------------------------------------------- scénarios et résultats
def scenarios() -> list[dict]:
    return lire("""SELECT s.id, s.nom, s.jeu_id, j.nom AS jeu, s.methode, s.avertissements, s.date_calcul,
                          s.reference, count(r.*) AS nb_communes
                   FROM scenario s JOIN jeu_donnees j ON j.id = s.jeu_id
                   LEFT JOIN resultat r ON r.scenario_id = s.id
                   GROUP BY s.id, j.nom ORDER BY s.id""")


def scenario(scenario_id: int) -> dict | None:
    return lire_un("SELECT * FROM scenario WHERE id = %s", (scenario_id,))


def enregistrer_scenario(nom: str, jeu_id: int, methode: dict, poids: dict,
                         avertissements: list, resultats: pd.DataFrame) -> int:
    with connexion() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO scenario (nom, jeu_id, methode, poids, avertissements)
                       VALUES (%s, %s, %s, %s, %s) RETURNING id""",
                    (nom, jeu_id, json.dumps(methode), json.dumps(poids), json.dumps(avertissements)))
        sid = cur.fetchone()[0]
        psycopg2.extras.execute_values(cur, """
            INSERT INTO resultat (scenario_id, commune_code, score, rang, classe, nb_dimensions_critiques,
                                  scores_dimensions, dimensions_critiques) VALUES %s""",
            [(sid, code, float(r.score), int(r.rang), r.classe, int(r.nb_dimensions_critiques),
              json.dumps(r.scores_dimensions), json.dumps(r.dimensions_critiques))
             for code, r in resultats.iterrows()])
    return sid


def remplacer_resultats(scenario_id: int, poids: dict, avertissements: list, resultats: pd.DataFrame):
    """Recalcule un scénario existant sur place (même id, même nom)."""
    with connexion() as conn, conn.cursor() as cur:
        cur.execute("UPDATE scenario SET poids = %s, avertissements = %s, date_calcul = now() WHERE id = %s",
                    (json.dumps(poids), json.dumps(avertissements), scenario_id))
        cur.execute("DELETE FROM resultat WHERE scenario_id = %s", (scenario_id,))
        psycopg2.extras.execute_values(cur, """
            INSERT INTO resultat (scenario_id, commune_code, score, rang, classe, nb_dimensions_critiques,
                                  scores_dimensions, dimensions_critiques) VALUES %s""",
            [(scenario_id, code, float(r.score), int(r.rang), r.classe, int(r.nb_dimensions_critiques),
              json.dumps(r.scores_dimensions), json.dumps(r.dimensions_critiques))
             for code, r in resultats.iterrows()])


def definir_reference(scenario_id: int):
    with connexion() as conn, conn.cursor() as cur:
        cur.execute("UPDATE scenario SET reference = (id = %s)", (scenario_id,))


def supprimer_scenario(scenario_id: int):
    with connexion() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM scenario WHERE id = %s", (scenario_id,))


def classement(scenario_id: int, province: str | None = None, min_critiques: int = 0) -> list[dict]:
    return lire("""
        SELECT r.rang, c.code, c.nom_fr, c.nom_ar, p.nom AS province, c.population, r.score, r.classe,
               r.nb_dimensions_critiques, r.dimensions_critiques, r.scores_dimensions
        FROM resultat r JOIN commune c ON c.code = r.commune_code JOIN province p ON p.code = c.province_code
        WHERE r.scenario_id = %s AND (%s::text IS NULL OR p.code = %s) AND r.nb_dimensions_critiques >= %s
        ORDER BY r.rang""", (scenario_id, province, province, min_critiques))


def resultats(scenario_id: int) -> pd.DataFrame:
    lignes = lire("SELECT commune_code, score, rang FROM resultat WHERE scenario_id = %s", (scenario_id,))
    return pd.DataFrame(lignes).set_index("commune_code")


def fiche(scenario_id: int, code: str) -> dict | None:
    """Une commune : identité, résultat et valeurs brutes des critères du jeu."""
    commune = lire_un("""
        SELECT c.code, c.nom_fr, c.nom_ar, p.nom AS province, c.population, c.menages,
               r.score, r.rang, r.classe, r.nb_dimensions_critiques, r.scores_dimensions, r.dimensions_critiques,
               (SELECT count(*) FROM resultat WHERE scenario_id = %s) AS nb_communes
        FROM commune c JOIN province p ON p.code = c.province_code
        LEFT JOIN resultat r ON r.commune_code = c.code AND r.scenario_id = %s
        WHERE c.code = %s""", (scenario_id, scenario_id, code))
    if commune is None:
        return None
    commune["valeurs"] = lire("""
        SELECT k.code, k.libelle, k.unite, k.dimension_code AS dimension, k.role, v.valeur
        FROM valeur v JOIN critere k ON k.code = v.critere_code
        JOIN scenario s ON s.jeu_id = v.jeu_id
        WHERE s.id = %s AND v.commune_code = %s
        ORDER BY k.dimension_code NULLS LAST, k.code""", (scenario_id, code))
    return commune


# ---------------------------------------------------------------- couches brutes (MNT, routes, services…)
def couches() -> list[dict]:
    return lire("SELECT id, nom, type, source, nb_objets, attributs, style, emprise, date_import FROM couche ORDER BY id")


def couche(couche_id: int) -> dict | None:
    return lire_un("SELECT * FROM couche WHERE id = %s", (couche_id,))


def enregistrer_couche(nom: str, type_couche: str, source: str, attributs: dict | None = None,
                       style: str | None = None, objets: list[tuple] | None = None) -> int:
    """Crée la couche ; pour un vecteur, insère ses objets (attributs JSON, géométrie WKB)."""
    with connexion() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO couche (nom, type, source, attributs, style, nb_objets)
                       VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
                    (nom, type_couche, source, json.dumps(attributs or {}), style, len(objets or [])))
        couche_id = cur.fetchone()[0]
        if objets:
            psycopg2.extras.execute_values(
                cur, "INSERT INTO objet (couche_id, attributs, geom) VALUES %s",
                [(couche_id, json.dumps(a), w) for a, w in objets],
                template="(%s, %s, ST_SetSRID(ST_GeomFromWKB(decode(%s, 'hex')), 4326))", page_size=2000)
            cur.execute("""UPDATE couche SET emprise = (SELECT json_build_array(
                               json_build_array(ST_YMin(e), ST_XMin(e)), json_build_array(ST_YMax(e), ST_XMax(e)))
                           FROM (SELECT ST_Extent(geom)::geometry AS e FROM objet WHERE couche_id = %s) x)
                           WHERE id = %s""", (couche_id, couche_id))
    return couche_id


def definir_fichier_couche(couche_id: int, fichier: str, emprise: list):
    with connexion() as conn, conn.cursor() as cur:
        cur.execute("UPDATE couche SET fichier = %s, emprise = %s WHERE id = %s",
                    (fichier, json.dumps(emprise), couche_id))


def supprimer_couche(couche_id: int):
    with connexion() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM couche WHERE id = %s", (couche_id,))


def _filtre(attribut: str | None, valeurs: list | None) -> tuple[str, tuple]:
    """Condition SQL « garder seulement les objets dont l'attribut vaut une de ces valeurs »."""
    if attribut and valeurs:
        return " AND o.attributs->>%s = ANY(%s)", (attribut, list(valeurs))
    return "", ()


def objets(couche_id: int, attribut: str | None = None, valeurs: list | None = None,
           avec_commune: bool = False) -> gpd.GeoDataFrame:
    """Objets d'une couche (EPSG:4326). avec_commune : seulement ceux situés dans une commune, avec son code."""
    sql_filtre, params = _filtre(attribut, valeurs)
    if avec_commune:
        sql = f"""SELECT c.code AS commune, ST_AsBinary(o.geom) AS wkb FROM objet o
                  JOIN commune c ON ST_Within(o.geom, c.geom) WHERE o.couche_id = %s {sql_filtre}"""
    else:
        sql = f"SELECT ST_AsBinary(o.geom) AS wkb FROM objet o WHERE o.couche_id = %s {sql_filtre}"
    lignes = lire(sql, (couche_id, *params))
    geoms = shapely.from_wkb([bytes(l.pop("wkb")) for l in lignes])
    return gpd.GeoDataFrame(lignes, geometry=geoms, crs=4326)


def geojson_couche(couche_id: int, style: str | None, type_couche: str) -> dict:
    """GeoJSON léger pour l'affichage. Lignes : regroupées et simplifiées par valeur de l'attribut de style."""
    cle = style or ""
    if type_couche == "ligne":
        lignes = lire("""SELECT o.attributs->>%s AS valeur, count(*) AS nb,
                                ST_AsGeoJSON(ST_Simplify(ST_Collect(o.geom), 0.0004), 5) AS geom
                         FROM objet o WHERE o.couche_id = %s GROUP BY 1
                         ORDER BY nb DESC""", (cle, couche_id))  # les groupes rares (routes revêtues) dessinés au-dessus
    else:
        lignes = lire("""SELECT o.attributs->>%s AS valeur, o.attributs->>'name' AS nom, ST_AsGeoJSON(o.geom, 5) AS geom
                         FROM objet o WHERE o.couche_id = %s LIMIT 20000""", (cle, couche_id))
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": json.loads(l.pop("geom")), "properties": l} for l in lignes]}


def longueur_par_commune(couche_id: int, attribut=None, valeurs=None) -> pd.Series:
    sql_filtre, params = _filtre(attribut, valeurs)
    lignes = lire(f"""
        SELECT c.code, COALESCE(sum(ST_Length(ST_Transform(ST_Intersection(o.geom, c.geom), 26191))), 0) / 1000 AS km
        FROM commune c LEFT JOIN objet o ON o.couche_id = %s AND ST_Intersects(o.geom, c.geom) {sql_filtre}
        GROUP BY c.code""", (couche_id, *params))
    return pd.Series({l["code"]: round(l["km"], 2) for l in lignes})


def nombre_par_commune(couche_id: int, attribut=None, valeurs=None) -> pd.Series:
    sql_filtre, params = _filtre(attribut, valeurs)
    lignes = lire(f"""
        SELECT c.code, count(o.couche_id) AS n
        FROM commune c LEFT JOIN objet o ON o.couche_id = %s AND ST_Within(o.geom, c.geom) {sql_filtre}
        GROUP BY c.code""", (couche_id, *params))
    return pd.Series({l["code"]: float(l["n"]) for l in lignes})


def surfaces_km2() -> pd.Series:
    return pd.Series({l["code"]: l["km2"] for l in lire(
        "SELECT code, ST_Area(ST_Transform(geom, 26191)) / 1e6 AS km2 FROM commune")})


def populations() -> pd.Series:
    return pd.Series({l["code"]: l["population"] for l in lire("SELECT code, population FROM commune")}, dtype=float)


def geometries_communes() -> gpd.GeoDataFrame:
    lignes = lire("SELECT code, ST_AsBinary(geom) AS wkb FROM commune ORDER BY code")
    return gpd.GeoDataFrame({"code": [l["code"] for l in lignes]},
                            geometry=shapely.from_wkb([bytes(l["wkb"]) for l in lignes]), crs=4326).set_index("code")
