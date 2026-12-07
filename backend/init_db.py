"""Crée les tables (schéma `plateforme`) et charge les données de départ.

Lancer une fois :  python init_db.py
ATTENTION : supprime et recrée le schéma `plateforme` (les autres schémas de la base ne sont pas touchés).

Données de départ, toutes dans le dossier ../donnees :
  - communes, provinces, région, routes, services, lieux habités : geoaccess_base.gpkg
  - jeu « Matrice de référence » : matrice_reference.xlsx (129 communes, les 7 critères de l'indice GeoAccess),
                             chargé en premier ; c'est le seul résultat calculé (la référence) :
                             min-max, poids CRITIC, moyenne géométrique, 5 classes
  - jeu « Matrice des critères » : matrice_communes_criteresFinal.xlsx (79 communes)
  - jeu « Indicateurs HCP 2024 » : indice_enclavement.xlsx (129 communes rurales)
    (ces deux jeux servent aux données par commune : carte et export Excel de la page Données)
  - couches brutes         : MNT 30 m (mnt_tta.tif), routes, services et lieux habités OSM
"""
from pathlib import Path

import geopandas as gpd
import pandas as pd

import couches
import db
import donnees
import moteur

DONNEES = Path(__file__).resolve().parents[1] / "donnees"
GPKG = DONNEES / "geoaccess_base.gpkg"
INDICE_XLSX = DONNEES / "indice_enclavement.xlsx"
MATRICE = DONNEES / "matrice_communes_criteresFinal.xlsx"
REFERENCE = DONNEES / "matrice_reference.xlsx"
MNT = DONNEES / "mnt_tta.tif"

SCHEMA = """
CREATE EXTENSION IF NOT EXISTS postgis;
DROP SCHEMA IF EXISTS plateforme CASCADE;
CREATE SCHEMA plateforme;
SET search_path TO plateforme, public;

CREATE TABLE province (code text PRIMARY KEY, nom text NOT NULL, geom geometry(MultiPolygon, 4326));
CREATE TABLE commune (
    code text PRIMARY KEY, nom_fr text NOT NULL, nom_ar text,
    province_code text REFERENCES province, population int, menages int,
    geom geometry(MultiPolygon, 4326));
CREATE INDEX ON commune USING gist (geom);
CREATE TABLE dimension (code text PRIMARY KEY, libelle text NOT NULL, action text, ordre int);
CREATE TABLE critere (
    code text PRIMARY KEY, libelle text, unite text, dimension_code text REFERENCES dimension,
    sens int DEFAULT 1, transformation text DEFAULT 'aucune', role text DEFAULT 'critere',
    origine text);  -- d'où vient la valeur : « fichier importé » ou le calcul fait par la plateforme
CREATE TABLE jeu_donnees (
    id serial PRIMARY KEY, nom text NOT NULL, source text, date_import timestamptz DEFAULT now(),
    nb_communes int, communes text[]);
CREATE TABLE couche (  -- données brutes : raster (fichier GeoTIFF sur disque) ou vecteur (table objet)
    id serial PRIMARY KEY, nom text NOT NULL, type text NOT NULL CHECK (type IN ('raster', 'point', 'ligne')),
    source text, fichier text, nb_objets int, attributs jsonb, style text, emprise jsonb,
    date_import timestamptz DEFAULT now());
CREATE TABLE objet (
    id serial PRIMARY KEY, couche_id int REFERENCES couche ON DELETE CASCADE, attributs jsonb,
    geom geometry(Geometry, 4326));
CREATE INDEX ON objet USING gist (geom);
CREATE INDEX ON objet (couche_id);
CREATE TABLE valeur (
    jeu_id int REFERENCES jeu_donnees ON DELETE CASCADE, commune_code text REFERENCES commune,
    critere_code text REFERENCES critere, valeur double precision,
    PRIMARY KEY (jeu_id, commune_code, critere_code));
CREATE TABLE scenario (
    id serial PRIMARY KEY, nom text NOT NULL, jeu_id int REFERENCES jeu_donnees ON DELETE CASCADE,
    methode jsonb, poids jsonb, avertissements jsonb, date_calcul timestamptz DEFAULT now(),
    reference boolean DEFAULT false);
CREATE TABLE resultat (
    scenario_id int REFERENCES scenario ON DELETE CASCADE, commune_code text REFERENCES commune,
    score double precision, rang int, classe text, nb_dimensions_critiques int,
    scores_dimensions jsonb, dimensions_critiques jsonb,
    PRIMARY KEY (scenario_id, commune_code));
"""


def main():
    with db.connexion() as conn, conn.cursor() as cur:
        cur.execute(SCHEMA)
        print("Tables créées (schéma plateforme).")

        provinces = gpd.read_file(GPKG, layer="provinces").to_crs(4326)
        for p in provinces.itertuples():
            cur.execute("INSERT INTO province VALUES (%s, %s, ST_Multi(ST_GeomFromText(%s, 4326)))",
                        (p.code_province, p.province, p.geometry.wkt))
        communes = gpd.read_file(GPKG, layer="communes").to_crs(4326)
        for c in communes.itertuples():
            cur.execute("INSERT INTO commune VALUES (%s, %s, %s, %s, %s, %s, ST_Multi(ST_GeomFromText(%s, 4326)))",
                        (c.code_commune, c.nom_fr, c.nom_ar, c.code_province,
                         int(c.population), int(c.menages), c.geometry.wkt))
        print(f"{len(provinces)} provinces et {len(communes)} communes chargées.")

        for i, (code, libelle, action) in enumerate(donnees.DIMENSIONS):
            cur.execute("INSERT INTO dimension VALUES (%s, %s, %s, %s)", (code, libelle, action, i))
        for code in donnees.CATALOGUE:
            d = donnees.description(code)
            cur.execute("INSERT INTO critere (code, libelle, unite, dimension_code, sens, role) "
                        "VALUES (%(code)s, %(libelle)s, %(unite)s, %(dimension)s, %(sens)s, %(role)s)", d)

    # 0. La matrice de référence (7 critères) et l'indice de référence, le seul résultat de la plateforme
    ref, meta = donnees.lire_fichier(REFERENCE.name, REFERENCE.read_bytes())
    ref = ref[ref.index.isin(db.codes_communes())]
    crit_ref = [donnees.description(c, meta) for c in ref.columns]
    jid = db.enregistrer_jeu("Matrice de référence", REFERENCE.name, ref, crit_ref, donnees.en_valeurs(ref))
    donnees.sauver_origine(jid, ref)
    print(f"Jeu {jid} : {len(ref)} communes, {ref.shape[1]} colonnes.")
    db.definir_reference(calculer_scenario("Indice GeoAccess (référence)", jid, ref, crit_ref))

    # 1. La matrice des critères (79 communes), telle qu'envoyée
    if MATRICE.exists():
        m, meta = donnees.lire_fichier(MATRICE.name, MATRICE.read_bytes())
        m = m[m.index.isin(db.codes_communes())]
        crit = [donnees.description(c, meta) for c in m.columns]
        jid = db.enregistrer_jeu("Matrice des critères", MATRICE.name, m, crit, donnees.en_valeurs(m))
        donnees.sauver_origine(jid, m)
        print(f"Jeu {jid} : {len(m)} communes, {m.shape[1]} colonnes.")

    # 2. Les indicateurs HCP 2024 (129 communes) : 16 critères + l'IPM pour la validation
    brut = pd.read_excel(INDICE_XLSX, sheet_name="donnees", dtype={"code_commune": str})
    gardes = [c for c, v in donnees.CATALOGUE.items() if c in brut.columns and v[4] in ("critere", "validation")]
    matrice = brut.set_index("code_commune")[gardes + ["pop_douars"]].astype(float)
    criteres = [donnees.description(c) for c in matrice.columns]
    jeu_id = db.enregistrer_jeu("Indicateurs HCP 2024", INDICE_XLSX.name,
                                matrice, criteres, donnees.en_valeurs(matrice))
    donnees.sauver_origine(jeu_id, matrice)
    print(f"Jeu {jeu_id} : {len(matrice)} communes, {matrice.shape[1]} colonnes.")


    charger_couches()


def calculer_scenario(nom, jeu_id, matrice, criteres):
    """Scénario avec la méthode par défaut sur tous les critères rattachés à une dimension."""
    methode = {**moteur.METHODE_PAR_DEFAUT, "criteres": [
        {"code": c["code"], "dimension": c["dimension"], "sens": c["sens"], "transformation": "aucune", "poids": 1}
        for c in criteres if c["role"] == "critere" and c["dimension"]]}
    res, poids, avertissements = moteur.calculer(matrice, methode)
    sid = db.enregistrer_scenario(nom, jeu_id, methode, poids, avertissements, res)
    print(f"Scénario {sid} « {nom} » : {len(res)} communes.")
    return sid


def charger_couches():
    """Couches brutes de départ : MNT 30 m, routes et services OSM, lieux habités OSM."""
    if MNT.exists():
        cid = db.enregistrer_couche("MNT 30 m (altitude)", "raster", "SRTM 30 m (donnees/mnt_tta.tif)")
        db.definir_fichier_couche(cid, str(MNT), couches.faire_apercu(MNT, cid))
        print(f"Couche {cid} : MNT")

    routes = gpd.read_file(GPKG, layer="routes", columns=["fclass", "niveau", "name"])
    services = gpd.read_file(GPKG, layer="services", columns=["categorie", "sous_categorie", "name"])
    lieux = gpd.read_file(GPKG, layer="lieux", columns=["fclass", "name"])  # villages, hameaux et lieux-dits de la région
    for nom, type_couche, gdf in [("Routes et pistes (OSM)", "ligne", routes),
                                  ("Services : écoles, santé… (OSM)", "point", services),
                                  ("Lieux habités : villages et hameaux (OSM)", "point", lieux)]:
        gdf = gdf.to_crs(4326).reset_index(drop=True)
        attrs = couches.attributs(gdf)
        cid = db.enregistrer_couche(nom, type_couche, "OpenStreetMap (Geofabrik)", attrs,
                                    couches.colonne_style(attrs), couches.tableau(gdf))
        print(f"Couche {cid} : {nom}, {len(gdf)} objets")


if __name__ == "__main__":
    main()
