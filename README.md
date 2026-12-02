# GeoAccess : enclavement rural de la région Tanger-Tétouan-Al Hoceïma

Plateforme web qui mesure l'enclavement des communes rurales de la région Tanger-Tétouan-Al Hoceïma.
Elle part de données brutes (relief, routes, écoles, centres de santé, villages), calcule des critères pour chaque
commune, les combine en un indice de 0 (accessible) à 100 (très enclavé), classe les communes et propose des actions
de désenclavement.

Projet réalisé par l'équipe GeoAccess pour le Datathon de la région Tanger-Tétouan-Al Hoceïma (2026).

![Page Résultats : carte de l'indice et fiche d'une commune](docs/resultats.png)

## Ce que fait la plateforme

L'interface a trois pages, dans l'ordre du travail.

| Page | On y fait | On en sort |
|---|---|---|
| **1. Données** | Choisir ou importer une matrice (une ligne par commune, une colonne par critère), voir chaque critère sur la carte, afficher les couches géographiques et calculer de nouveaux critères à partir d'elles | La matrice |
| **2. Indice** | Cocher les critères, indiquer leur sens, choisir la méthode (poids et combinaison) | Un résultat |
| **3. Résultats** | Lire le résultat : carte, classement, note par critère, corrélations, provinces ; fiche de chaque commune avec les actions proposées ; export CSV et GeoJSON | Le classement et les actions |

Le calcul de l'indice suit 5 étapes : mise à l'échelle de chaque critère (0 à 100), orientation (plus haut = plus
enclavé), pondération (poids égaux, CRITIC, entropie ou poids manuels), combinaison (moyenne, moyenne géométrique,
TOPSIS ou VIKOR), puis classement en 5 classes.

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

`init_db.py` crée le schéma `plateforme` dans la base et y charge tout le contenu du dossier `donnees/`. Le relancer
remet la plateforme à zéro ; les autres schémas de la base ne sont pas touchés.

La documentation de l'API est sur http://localhost:8000/docs.

### 3. Frontend (interface, port 3000)

Dans un second terminal :

```bash
cd frontend
npm install
npm run dev
```

Ouvrir http://localhost:3000. Le frontend envoie ses appels `/api` au backend du port 8000.

## Organisation du dépôt

```
plateforme/
├── backend/     API FastAPI : calcul des critères, de l'indice, requêtes PostGIS (voir backend/README.md)
├── frontend/    Interface React + Leaflet (voir frontend/README.md)
├── donnees/     Données de départ chargées par init_db.py (voir donnees/README.md)
└── docs/        Captures d'écran
```

## Données

Toutes les données nécessaires sont dans `donnees/` : limites des communes, routes, services et lieux habités
(OpenStreetMap), modèle numérique de terrain (SRTM 30 m), matrice des critères et indicateurs HCP 2024. Le détail des
sources et de leur préparation est dans [donnees/README.md](donnees/README.md).

## Vérifier l'indice avec une autre étude

La vue **Résultats › Corrélations** met deux colonnes face à face (l'indice, un critère ou une colonne venue d'une
autre étude) et donne leur corrélation. Le fichier `donnees/validation/matrice_avec_icdl_ondh.xlsx` contient la
matrice des critères avec l'indice de développement local de l'ONDH (2014) ; après import et calcul, on obtient
r = −0,59 entre cet indice et le nôtre : plus une commune est enclavée, moins elle est développée. La démarche
complète est décrite dans [donnees/validation/VALIDATION.md](donnees/validation/VALIDATION.md).
