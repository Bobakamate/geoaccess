# GeoAccess : enclavement rural de la région Tanger-Tétouan-Al Hoceïma

Plateforme web qui mesure l'enclavement des communes rurales de la région Tanger-Tétouan-Al Hoceïma.
Elle combine 7 critères d'accès (distances aux écoles, au centre de santé, aux routes, exposition physique) en un
indice de 0 (accessible) à 100 (très enclavé), classe les communes et propose des actions de désenclavement.
La même méthode peut être appliquée à n'importe quelle autre région du Maroc.

Projet réalisé par l'équipe GeoAccess pour le Datathon de la région Tanger-Tétouan-Al Hoceïma (2026).

![Carte interactive : indice d'enclavement des communes](docs/resultats.png)

## Ce que fait la plateforme

| Page | Contenu |
|---|---|
| **Tableau de bord** | Chiffres clés de la zone d'étude : communes très enclavées, indice moyen, habitants concernés, top 5, indice par province |
| **Carte interactive** | Carte de l'indice et de chaque critère, fiche de chaque commune (note par critère, actions proposées, rapport PDF), export de la carte (PNG, SVG) et des résultats (CSV, GeoJSON, Shapefile) |
| **Analyses** | *Analyse de référence* : poids CRITIC, statistiques, corrélations entre critères. *Autre région* : l'utilisateur importe la matrice d'une autre région (un seul fichier Excel) ; la plateforme calcule l'indice avec la même méthode, place les communes sur la carte du Maroc d'après leur code ou leur nom, et exporte la carte (PNG, SVG) et le résultat (Excel, Shapefile) |
| **Données** | Les couches géographiques utilisées (MNT, routes, services, villages), à afficher sur la carte ; téléchargement de toutes les valeurs par commune ou d'une sélection (zone, colonnes, couches) ; calcul de nouvelles colonnes à partir des couches |

### La méthode

1. **Normalisation** min-max de chaque critère (0 = situation la plus favorable, 1 = la plus défavorable).
2. **Pondération CRITIC** : un critère pèse plus s'il varie beaucoup et s'il n'est pas redondant avec les autres.
3. **Agrégation géométrique** : un très mauvais critère n'est pas compensé par les autres.
4. **Classement** en 5 classes de même effectif.

Les 7 critères : distance par la route à l'école primaire, au collège, au lycée et au centre de santé, distance à la
route goudronnée et à la route carrossable, exposition physique. L'exposition physique est la moyenne des jours de
fortes pluies par an et de la part de terrain accidenté, chacun ramené entre 0 et 1 ; pour une autre région, la
plateforme la calcule à partir de ces deux colonnes.

## Installation

### Prérequis

- Python 3.11 ou plus récent
- Node.js 20 ou plus récent
- PostgreSQL 14 ou plus récent avec l'extension PostGIS

### 1. Base de données

Créer une base vide, par exemple `geoaccess` :

```bash
createdb -U postgres geoaccess
```

### 2. Backend (API, port 8000)

```bash
cd backend
python -m venv .venv
# Windows : .venv\Scripts\activate      Linux, macOS : source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # Windows : copy .env.example .env
```

Renseigner le mot de passe PostgreSQL dans `.env`, puis charger les données de départ (une minute environ) :

```bash
python init_db.py
uvicorn main:app --port 8000 --reload
```

`init_db.py` crée le schéma `plateforme` dans la base, y charge le contenu du dossier `donnees/` et calcule l'indice
de référence à partir de `donnees/matrice_reference.xlsx`. Le relancer remet la plateforme à zéro (les données
importées dans l'interface sont effacées) ; les autres schémas de la base ne sont pas touchés.

La documentation de l'API est sur http://localhost:8000/docs.

### 3. Frontend (interface, port 3000)

Dans un second terminal :

```bash
cd frontend
npm install
npm run dev
```

Ouvrir http://localhost:3000. Le frontend envoie ses appels `/api` au backend du port 8000.

## Mettre à jour

```bash
git pull
cd backend
python init_db.py      # à relancer si un fichier de donnees/ a changé (par exemple la matrice de référence)
```

## Organisation du dépôt

```
plateforme/
├── backend/     API FastAPI : calcul de l'indice, analyses, extraction, requêtes PostGIS (voir backend/README.md)
├── frontend/    Interface React + Leaflet (voir frontend/README.md)
├── donnees/     Données de départ chargées par init_db.py (voir donnees/README.md)
└── docs/        Captures d'écran
```

## Données

Toutes les données nécessaires sont dans `donnees/`. Le fichier principal est **`matrice_reference.xlsx`** : les
7 critères des 129 communes rurales de la zone d'étude, à partir desquels l'indice de référence est calculé. Le
dossier contient aussi les limites des communes et des provinces, les routes, services et lieux habités
(OpenStreetMap), le modèle numérique de terrain (SRTM 30 m), les indicateurs HCP 2024 et les limites de toutes les
communes du Maroc. Le détail des sources est dans [donnees/README.md](donnees/README.md).

Pour changer les données de référence : remplacer `donnees/matrice_reference.xlsx` par un fichier avec les mêmes
colonnes, puis relancer `init_db.py`.

## Vérifier l'indice avec une autre étude

Le dossier `donnees/validation/` contient des études extérieures (indice de développement local de l'ONDH 2014,
indicateur d'accès rural de la Banque mondiale) et la démarche pour les comparer à l'indice GeoAccess :
[donnees/validation/VALIDATION.md](donnees/validation/VALIDATION.md).
