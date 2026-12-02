# Backend

API FastAPI en Python. Elle lit et écrit dans PostgreSQL/PostGIS (schéma `plateforme`), calcule des critères à
partir des couches géographiques et calcule l'indice d'enclavement.

## Lancer

```bash
pip install -r requirements.txt
cp .env.example .env        # puis renseigner le mot de passe PostgreSQL
python init_db.py           # une fois : tables + données de départ (dossier ../donnees)
uvicorn main:app --port 8000 --reload
```

Documentation interactive de l'API : http://localhost:8000/docs.

## Les fichiers

| Fichier | Rôle |
|---|---|
| `main.py` | Les adresses de l'API, une fonction par adresse |
| `moteur.py` | Calcul de l'indice : nettoyer, orienter, normaliser, pondérer, combiner, classer, comparer |
| `couches.py` | Couches géographiques : lecture des fichiers importés, aperçu du MNT, calcul d'un critère par commune |
| `donnees.py` | Lecture des matrices importées, contrôle qualité, catalogue des critères connus et des actions |
| `db.py` | Connexion à PostGIS et toutes les requêtes SQL |
| `init_db.py` | Création des tables et chargement des données de départ |
| `fichiers/` | Rasters importés, aperçus PNG et copie d'origine de chaque matrice (créé automatiquement, hors git) |

## Le calcul de l'indice (`moteur.py`)

Le calcul se fait critère par critère :

1. **Nettoyer** : écarter les communes à qui il manque une valeur (jamais remplacée par 0) et les critères constants ;
   appliquer le logarithme ou la winsorisation si demandé.
2. **Orienter** : retourner les critères dont une valeur plus haute veut dire moins enclavé.
3. **Normaliser** : min-max de 0 à 100 (ou score z).
4. **Pondérer** : poids égaux, manuels, entropie ou CRITIC.
5. **Combiner** : moyenne pondérée, moyenne géométrique (on multiplie les accès : un très mauvais critère n'est pas
   compensé), TOPSIS ou VIKOR.
6. **Classer** : rang et classes (quantiles ou seuils fixes).

Un critère est « critique » pour une commune quand elle fait partie des 25 % les plus enclavées pour ce critère. Chaque
critère a un thème (santé, eau, éducation…) qui sert uniquement à choisir l'action proposée dans la fiche de la
commune.

## Les calculs de critères (`couches.py`)

| Calcul | Couche | Résultat pour chaque commune |
|---|---|---|
| Altitude moyenne, pente moyenne | raster | Moyenne des pixels de la commune |
| Part du territoire en forte pente | raster | % des pixels où la pente dépasse le seuil (15 % par défaut) |
| Longueur, densité de réseau | lignes | Km, ou km/km², de lignes dans la commune, avec filtre possible |
| Nombre, nombre pour 10 000 habitants | points | Objets situés dans la commune |
| Distance moyenne au plus proche | points ou lignes | Distance moyenne des lieux de départ à la cible la plus proche, à vol d'oiseau ou par le réseau (Dijkstra depuis un nœud fictif relié à toutes les cibles, EPSG:26191) |
| Part des lieux plus loin qu'un seuil | points ou lignes | % des lieux de départ au-delà de X km, par exemple 2 km d'une route revêtue |
| Rapport A ÷ B × 100 | matrice | Par exemple population desservie ÷ population = taux d'accès |

## Formats acceptés à l'import

| Type | Format |
|---|---|
| Raster | GeoTIFF (.tif), une bande, n'importe quel système de coordonnées |
| Points ou lignes | GeoPackage, GeoJSON ou Shapefile zippé (.shp + .shx + .dbf + .prj). Un polygone est remplacé par un point à l'intérieur |
| Matrice | Excel ou CSV : une ligne par commune, une colonne `code_commune` (code HCP, par exemple 01.051.03.01), une colonne chiffrée par critère. Feuille facultative `criteres` (code, libelle, unite, dimension, sens) |

## Ajouter ou changer quelque chose

- **Méthode par défaut** : `METHODE_PAR_DEFAUT` en haut de `moteur.py`.
- **Nouveau calcul de critère** : une entrée dans `OPERATIONS` (en haut de `couches.py`) et son code dans
  `calculer_critere()`. Le formulaire de l'interface se construit tout seul à partir de `OPERATIONS`.
- **Nouvelle méthode de pondération** : une fonction dans `moteur.py`, appelée dans `ponderer()`, puis l'option dans
  `PONDERATIONS` en haut de `frontend/src/pages/Indice.jsx`.
- **Critère connu** (libellé, unité, thème, sens) : le dictionnaire `CATALOGUE` de `donnees.py`.
- **Action proposée pour un thème** : la liste `DIMENSIONS` de `donnees.py`, puis relancer `init_db.py`.
