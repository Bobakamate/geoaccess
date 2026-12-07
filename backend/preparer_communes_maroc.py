"""Prépare donnees/communes_maroc.gpkg : les limites de toutes les communes du Maroc, avec leur nom en lettres
latines, leur province et leur région. Sert à placer sur la carte les communes d'une matrice importée
(onglet Analyses > Autre région), d'après leur nom.

Sources :
  - région Tanger-Tétouan-Al Hoceïma : les communes de l'équipe (geoaccess_base.gpkg, couche « communes ») ;
  - reste du Maroc : OpenStreetMap (extrait Geofabrik du Maroc, gis_osm_adminareas_a_free_1.shp),
    communes = admin_level 8, provinces = admin_level 5, régions = admin_level 4.

Lancer une seule fois (le résultat est dans le dépôt) :
    py -3.12 preparer_communes_maroc.py <dossier de l'extrait OSM>
"""
import os
import re
import sys
from pathlib import Path

os.environ.pop("PROJ_LIB", None)
import geopandas as gpd
import pandas as pd

DONNEES = Path(__file__).resolve().parents[1] / "donnees"
SORTIE = DONNEES / "communes_maroc.gpkg"
TTA = "Tanger-Tétouan-Al Hoceïma"


def nom_latin(nom: str) -> str:
    """« Chefchaouen ⵜⵛⴻⴼⵜⵛⴰⵡⴻⵏ شفشاون » -> « Chefchaouen » (on garde le début écrit en lettres latines)."""
    m = re.match(r"[A-Za-zÀ-ÿ'’\-\. ()0-9]+", nom or "")
    return (m.group(0) if m else nom or "").strip(" -")


def sans_prefixe(nom: str) -> str:
    """« Province de Boulemane » -> « Boulemane », « Préfecture de Fès » -> « Fès »."""
    return re.sub(r"^(Province|Préfecture|Prefecture)\s+(de\s+|d'|du\s+|des\s+)?", "", nom_latin(nom), flags=re.I).strip()


def main(dossier_osm: Path):
    osm = gpd.read_file(dossier_osm / "gis_osm_adminareas_a_free_1.shp").to_crs(4326)
    communes = osm[osm.fclass == "admin_level8"].copy()
    provinces = osm[osm.fclass == "admin_level5"][["name", "geometry"]].rename(columns={"name": "province"})
    regions = osm[osm.fclass == "admin_level4"][["name", "geometry"]].rename(columns={"name": "region"})

    points = communes.copy()
    points["geometry"] = communes.representative_point()
    points = gpd.sjoin(points, provinces, how="left", predicate="within").drop(columns="index_right")
    points = gpd.sjoin(points, regions, how="left", predicate="within").drop(columns="index_right")
    points = points[~points.index.duplicated()]
    communes["province"] = points["province"].map(lambda p: sans_prefixe(p) if isinstance(p, str) else None)
    communes["region"] = points["region"].map(lambda r: nom_latin(r) if isinstance(r, str) else None)
    communes["nom_commune"] = communes["name"].map(nom_latin)
    communes["nom_ar"] = communes["name"].map(lambda n: " ".join(re.findall(r"[؀-ۿ]+", n or "")))
    communes["code_commune"] = None
    communes["source"] = "OpenStreetMap"
    communes = communes[~communes["region"].fillna("").str.startswith("Tanger")]   # remplacées par celles de l'équipe
    communes = communes[~communes["region"].isin(["Ceuta", "Melilla", "Plazas de Soberanía"])]

    equipe = gpd.read_file(DONNEES / "geoaccess_base.gpkg", layer="communes").to_crs(4326)
    print("colonnes TTA :", list(equipe.columns))
    col = {c.lower(): c for c in equipe.columns}
    tta = gpd.GeoDataFrame({
        "code_commune": equipe[col.get("code_commune", col.get("code"))].astype(str),
        "nom_commune": equipe[col.get("nom_fr", col.get("nom_commune"))],
        "nom_ar": equipe[col["nom_ar"]] if "nom_ar" in col else None,
        "province": equipe[col["province"]] if "province" in col else None,
        "region": TTA, "source": "équipe GeoAccess",
    }, geometry=equipe.geometry.values, crs=4326)

    cols = ["code_commune", "nom_commune", "nom_ar", "province", "region", "source", "geometry"]
    tout = pd.concat([tta[cols], communes[cols]], ignore_index=True)
    tout["geometry"] = tout.geometry.simplify(0.0005, preserve_topology=True)
    tout = gpd.GeoDataFrame(tout, geometry="geometry", crs=4326)
    SORTIE.unlink(missing_ok=True)
    tout.to_file(SORTIE, layer="communes", driver="GPKG")
    print(f"{len(tout)} communes ({len(tta)} TTA + {len(communes)} OSM) -> {SORTIE} "
          f"({SORTIE.stat().st_size / 1e6:.1f} Mo)")
    print(tout.groupby("region", dropna=False).size())


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "donnees_osm")
