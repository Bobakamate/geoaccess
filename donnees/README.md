# Données de départ

`backend/init_db.py` charge tout ce dossier dans PostgreSQL et calcule l'indice de référence à partir de
`matrice_reference.xlsx`. Les fichiers couvrent la région Tanger-Tétouan-Al Hoceïma, sauf `communes_maroc.gpkg`
qui couvre tout le Maroc.

| Fichier | Contenu | Source |
|---|---|---|
| `matrice_reference.xlsx` | **Matrice de l'indice de référence** : 129 communes rurales × 7 critères | Équipe GeoAccess (détail ci-dessous) |
| `geoaccess_base.gpkg` | 6 couches en EPSG:4326 (détail ci-dessous) | OpenStreetMap, codes communaux HCP |
| `mnt_tta.tif` | Modèle numérique de terrain, pixels de 30 m, altitude en mètres (entiers, nodata −32768) | SRTM 30 m (USGS EarthExplorer) |
| `indice_enclavement.xlsx` | Indicateurs de 129 communes rurales (feuille `donnees`) | HCP, recensement 2024, au niveau des douars, agrégés par commune ; MNT |
| `matrice_communes_criteresFinal.xlsx` | Matrice des critères : 79 communes × 17 colonnes chiffrées | Équipe GeoAccess (détail ci-dessous) |
| `communes_maroc.gpkg` | Limites des 1 504 communes du Maroc | Équipe GeoAccess (TTA), OpenStreetMap (reste du Maroc) |
| `validation/` | Études extérieures pour vérifier l'indice | ONDH 2014, Banque mondiale 2023 (voir `validation/VALIDATION.md`) |

`indice_enclavement.xlsx` et `matrice_communes_criteresFinal.xlsx` ne servent pas au calcul de l'indice : leurs
valeurs sont proposées dans la page Données (carte, téléchargement Excel).

## `matrice_reference.xlsx`

La matrice à partir de laquelle la plateforme calcule l'indice GeoAccess de la zone d'étude (CRITIC + moyenne
géométrique). Une ligne par commune ; elle a les mêmes colonnes que le fichier modèle de l'onglet
Analyses → Autre région, ce qui permet d'appliquer la même méthode à une autre région.

| Colonne | Signification | Unité |
|---|---|---|
| `nom_commune`, `province`, `code_commune` | Identification de la commune (code HCP, par exemple 01.051.03.01) | |
| `dist_moy_primaire_km`, `dist_moy_college_km`, `dist_moy_lycee_km` | Distance moyenne par la route des douars à l'établissement le plus proche | km |
| `dist_moy_sante_km` | Distance moyenne par la route au centre de santé | km |
| `dist_route_goudronnee_km`, `dist_route_carrossable_km` | Distance moyenne à la route goudronnée, à la route carrossable | km |
| `contrainte_physique_climatique` | Exposition physique : moyenne des jours de fortes pluies par an et de la part de terrain accidenté, chacun normalisé entre 0 et 1 (pluies : précipitations satellitaires, Google Earth Engine ; terrain : MNT) | indice 0-1 |

Pour changer les données de référence : remplacer ce fichier par un fichier avec les mêmes colonnes, puis relancer
`init_db.py`.

## `geoaccess_base.gpkg`

| Couche | Objets | Contenu |
|---|---|---|
| `provinces` | 8 | Limites des provinces, code HCP |
| `communes` | 146 | Limites des communes, code HCP (`code_commune`), nom français et arabe, population, ménages |
| `region` | 1 | Limite de la région |
| `routes` | 77 795 | Routes et pistes OSM : type OSM (`fclass`), niveau (revêtue, carrossable, piste, piétonne), nom |
| `services` | 2 428 | Écoles, établissements de santé et autres services OSM : catégorie, sous-catégorie, nom |
| `lieux` | 3 600 | Villages, hameaux et lieux-dits OSM situés dans la région |

Les routes, services et lieux viennent de l'extraction OpenStreetMap du Maroc (Geofabrik, novembre 2026), découpée
sur la région. Les limites communales OSM ont été reliées aux codes des communes du HCP. Le fichier est enregistré
sans index spatial pour rester sous 50 Mo ; PostGIS recrée les index au chargement.

## `matrice_communes_criteresFinal.xlsx`

Une ligne par commune, repérée par `code_commune`. Les colonnes de texte (`nom_commune`, `province`) servent
seulement à la lecture.

| Colonne | Signification |
|---|---|
| `dist_moy_ecole_primaire_km`, `dist_moy_college_km`, `dist_moy_lycee_km` | Distance moyenne par la route des douars à l'établissement le plus proche |
| `dist_moy_sante_km`, `dist_moy_hopital_km` | Distance moyenne par la route au centre de santé, à l'hôpital |
| `sans_eau_courante_pct` | Part des ménages sans eau courante (%) |
| `pct_terrain_accidente` | Part du territoire en pente ≥ 15 % (MNT) |
| `jours_fortes_pluies_an` | Nombre moyen de jours de fortes pluies (≥ 20 mm) par an, 2001-2024 |
| `taux_pauvrete_multidimensionnelle_pct` | Taux de pauvreté multidimensionnelle (HCP) |
| `superficie_km2`, `densite_hab_km2`, `nb_douars`, `menages_par_douar`, `habitants_par_douar`, `km_piste`, `nb_maisons`, `population_desservie_route_goudronnee` | Description de la commune |

## `communes_maroc.gpkg`

Limites de toutes les communes du Maroc (1 504), avec leur nom en lettres latines, leur province et leur région.
Elles servent à placer sur la carte les communes d'une matrice importée dans **Analyses → Autre région**, d'après
leur code ou leur nom.

- Région Tanger-Tétouan-Al Hoceïma : communes de l'équipe (`geoaccess_base.gpkg`).
- Reste du Maroc : OpenStreetMap (extrait Geofabrik du Maroc, communes = admin_level 8), licence ODbL.

Le fichier est produit par `backend/preparer_communes_maroc.py`.

## Licences

- OpenStreetMap : © contributeurs OpenStreetMap, licence ODbL. Toute réutilisation doit citer cette source.
- SRTM : données publiques (NASA, USGS).
- HCP et ONDH : données publiques des organismes cités.
