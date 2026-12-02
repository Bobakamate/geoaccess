# Valider l'indice avec des études extérieures

Question : est-ce que les communes que notre indice classe comme enclavées le sont aussi pour d'autres organismes,
qui ont travaillé avec d'autres données ?

## Dans la plateforme

1. Ajouter à la matrice Excel une colonne avec les valeurs de l'étude, en face du bon `code_commune`. Exemple prêt :
   `matrice_avec_icdl_ondh.xlsx` (matrice des critères + colonne `icdl_ondh_2014`).
2. Données › Importer une matrice. La colonne de l'étude arrive dans les colonnes non utilisées : elle n'entre pas
   dans l'indice.
3. Indice › Calculer l'indice.
4. Résultats › Corrélations : l'indice en ordonnée, la colonne de l'étude en abscisse ; lire r.

Avec la matrice des critères (79 communes, poids égaux, moyenne) : r = −0,59 avec l'indice de l'ONDH et r = +0,52
avec le taux de pauvreté multidimensionnelle du HCP. Les deux liens sont forts et dans le bon sens.

Les chiffres ci-dessous ont été calculés avant la plateforme, avec la corrélation de Spearman (sur les rangs).

## Principe

On ne cherche pas une corrélation parfaite. Ces études mesurent le développement ou la pauvreté, pas exactement
l'enclavement. Une corrélation de 1 voudrait dire qu'on a refait leur indice. On cherche un lien **net et dans le
bon sens**.

## 1. ONDH : indice de développement local par commune (2014)

- **Source** : ONDH, « Cartographie du développement local multidimensionnel », 2014, construit à partir du
  recensement 2014. Le fichier par commune a été mis en ligne par l'association Tafra sur openAFRICA :
  `ondh_idlm_2014_communes.xlsx`.
- **Indice** : ICDL, de 0 à 1 (1 = développé), avec 6 composantes de déficit : éducation, santé, économie,
  habitat, services sociaux, niveau de vie.
- **Appariement** : 145 communes sur 146 retrouvées par leur nom, province par province (Tanger ville n'a pas été
  retrouvée). Le détail est dans `ondh_idlm_2014_appariement_tta.csv`.

| Notre indice | Communes | Corrélation avec l'ICDL (Spearman) | Top 20 % chez nous qui sont aussi dans les 20 % les moins développées selon l'ONDH |
|---|---|---|---|
| Indice actuel (scénario de référence) | 129 | **−0,62** | 13 sur 26 (le hasard en donnerait environ 5) |
| Matrice de l'équipe v2 + 2 critères calculés | 79 | **−0,64** | 9 sur 18 |

Le signe est négatif, ce qui est le bon sens : plus la commune est enclavée, moins elle est développée.

Les composantes qui suivent le plus notre indice :

| Composante de déficit | Corrélation |
|---|---|
| Économie | +0,66 |
| Services sociaux | +0,40 à +0,58 |
| Habitat | +0,35 à +0,47 |

La santé (−0,11) et le niveau de vie (−0,03) ne sont pas liés à notre indice. À comprendre avant le jury :
regarder ce que l'ONDH met dans ces deux composantes.

## 2. HCP : pauvreté multidimensionnelle (recensement 2024)

Même date que nos données. Corrélation **+0,44** sur 129 communes (indicateurs HCP 2024, colonne `ipm`).
Plus la commune est enclavée, plus elle est pauvre.

## 3. Banque mondiale : Rural Access Index (édition 2023)

- **Définition** : part de la population rurale à moins de 2 km d'une route praticable toute l'année (ODD 9.1.1).
- **Échelle** : la province seulement. Ce sont les anciennes provinces : Ouezzane et M'diq-Fnideq n'existent pas
  dans ces données, il en reste donc 6 de la région.
- **Source** : CIESIN, service ArcGIS `CIESIN_SDG_911_v1`. Fichier : `banque_mondiale_rai_2023_maroc.json`.

| Province | RAI Banque mondiale | Population rurale à plus de 2 km d'une route goudronnée, selon le HCP 2024 (nos données) |
|---|---|---|
| Chefchaouen | 89 % | 48 % |
| Al Hoceima | 94 % | 41 % |
| Larache | 93 % | 18 % |
| Tétouan | 96 % | 19 % |
| Tanger-Assilah | 97 % | 2 % |
| Fahs-Anjra | 100 % | 11 % |

- **L'ordre des provinces** est assez proche : corrélation +0,77 sur 6 provinces, pour notre dimension « accès
  routier » comme pour la part de population loin de la route.
- **Les niveaux sont très différents.** La Banque mondiale compte comme « praticables » des routes OSM que le HCP ne
  considère pas comme goudronnées. Elle estime aussi la population par un modèle (WorldPop), pas par le recensement.
  À dire au jury : **le RAI mondial sous-estime l'enclavement des montagnes du Rif**. C'est un argument pour des
  données locales comme les nôtres.

## 4. Repère historique : ministère de l'Équipement (DRCR)

Ces chiffres viennent des publications du ministère de l'Équipement sur le programme national des routes rurales
(article de M. Rmili sur l'accessibilité rurale, et document « enclavement » du ministère).

- Taux d'accessibilité national : 54 % en 2005.
- Province de Chefchaouen : 24 % en 2005 ; l'objectif du PNRR2 était 65 % en 2012.

Avec nos données (HCP 2024), 52 % de la population rurale de Chefchaouen vit à moins de 2 km d'une route
goudronnée. Ces chiffres ne sont pas strictement comparables, car les définitions diffèrent : le DRCR compte les
douars de plus de 50 ménages et une piste praticable. Mais l'ordre de grandeur et la progression sont cohérents.

## Cohérence des dates

| Donnée | Année | Remarque |
|---|---|---|
| Nos distances douar → route et services | Recensement HCP 2024 | Donnée principale |
| Routes et services OSM | Extraction 2026 | Plus récente que le recensement |
| MNT | Environ 2000 (SRTM) | Le relief ne change pas |
| Pluie et neige | Moyenne 2001-2024 | Période qui encadre 2024 |
| ONDH ICDL | Recensement 2014 | **10 ans avant** : des routes ont été construites depuis (fin du PNRR2 en 2016). Le lien reste fort parce que l'enclavement de montagne change lentement. |
| HCP pauvreté multidimensionnelle | Recensement 2024 | Même date que nos données |
| RAI Banque mondiale | Édition 2023 (population 2020) | Proche, mais à l'échelle de la province seulement |
| DRCR | 2005 | Repère historique, pas de validation |

## Ce qui manque encore

- Une liste officielle des communes ou des douars ciblés par le PRDTS (2017-2023). Le Programme de développement
  régional de TTA (2022) parle de « 58 communes souffrant d'enclavement » (seuil : plus de 3 km à Chefchaouen et à
  Al Hoceima, plus de 5 km ailleurs), mais ne donne pas la liste. À demander au Conseil régional ou à l'Agence de
  développement du Nord (APDN). Ce serait la meilleure validation : comparer leurs 58 communes à notre top 58.
