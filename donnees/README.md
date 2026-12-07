# Données de départ

`backend/init_db.py` charge tout ce dossier dans PostgreSQL. Les fichiers couvrent la région Tanger-Tétouan-Al
Hoceïma.

| Fichier | Contenu | Source |
|---|---|---|
| `geoaccess_base.gpkg` | 6 couches en EPSG:4326 (détail ci-dessous) | OpenStreetMap, codes communaux HCP |
| `mnt_tta.tif` | Modèle numérique de terrain, pixels de 30 m, altitude en mètres (entiers, nodata −32768) | SRTM 30 m |
| `matrice_communes_criteresFinal.xlsx` | Matrice des critères : 79 communes × 17 colonnes chiffrées | Équipe GeoAccess (détail ci-dessous) |
| `indice_enclavement.xlsx` | Indicateurs de 129 communes rurales (feuille `donnees`) | HCP, recensement 2024, au niveau des douars, agrégés par commune ; MNT |
| `validation/` | Études extérieures pour vérifier l'indice | ONDH 2014, Banque mondiale 2023 (voir `validation/VALIDATION.md`) |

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

| Colonne | Signification | Utilisée dans l'indice |
|---|---|---|
| `dist_moy_ecole_primaire_km`, `dist_moy_college_km`, `dist_moy_lycee_km` | Distance moyenne par la route des douars à l'établissement le plus proche | Oui |
| `dist_moy_sante_km`, `dist_moy_hopital_km` | Distance moyenne par la route au centre de santé, à l'hôpital | Oui |
| `sans_eau_courante_pct` | Part des ménages sans eau courante (%) | Oui |
| `pct_terrain_accidente` | Part du territoire en pente ≥ 15 % (MNT) | Oui |
| `jours_fortes_pluies_an` | Nombre moyen de jours de fortes pluies (≥ 20 mm) par an, 2001-2024 | Oui |
| `taux_pauvrete_multidimensionnelle_pct` | Taux de pauvreté multidimensionnelle (HCP) | Non : sert à vérifier l'indice |
| `superficie_km2`, `densite_hab_km2`, `nb_douars`, `menages_par_douar`, `habitants_par_douar`, `km_piste`, `nb_maisons`, `population_desservie_route_goudronnee` | Description de la commune | Non : information |

## Licences

- OpenStreetMap : © contributeurs OpenStreetMap, licence ODbL. Toute réutilisation doit citer cette source.
- SRTM : données publiques (NASA, USGS).
- HCP et ONDH : données publiques des organismes cités.

## communes_maroc.gpkg

Limites de toutes les communes du Maroc (1 504), avec leur nom en lettres latines, leur province et leur région.
Elles servent à placer sur la carte les communes d'une matrice importée dans **Analyses → Autre région**, d'après leur nom.

- Région Tanger-Tétouan-Al Hoceïma : communes de l'équipe (`geoaccess_base.gpkg`).
- Reste du Maroc : OpenStreetMap (extrait Geofabrik du Maroc, communes = admin_level 8), licence ODbL.

Le fichier est produit par `backend/preparer_communes_maroc.py`.

## matrice_reference.xlsx

La matrice de l'indice GeoAccess de référence : 129 communes, les 7 critères de la méthode (mêmes colonnes que le
fichier modèle de l'onglet Analyses → Autre région). C'est la seule matrice dont la plateforme calcule l'indice
au démarrage (CRITIC + moyenne géométrique).

- Les 6 distances et la part de terrain accidenté viennent de `indice_enclavement.xlsx`.
- Les jours de fortes pluies viennent de `matrice_communes_criteresFinal.xlsx` (79 communes). Pour les 50 autres,
  ils sont estimés à partir des communes voisines (feuille `composantes`, colonne `pluie_estimee`).

Le fichier est produit par `backend/preparer_matrice_reference.py`.
