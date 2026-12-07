# Frontend

Interface web en React (Vite), avec Leaflet pour les cartes et Recharts pour les graphiques.

## Lancer

```bash
npm install
npm run dev        # http://localhost:3000
```

Le backend doit tourner sur le port 8000 : en développement, Vite lui transmet tous les appels `/api`
(voir `vite.config.js`). `npm run build` produit une version statique dans `dist/`.

## Les fichiers

| Fichier | Rôle |
|---|---|
| `src/App.jsx` | Barre latérale et menu des 4 pages |
| `src/api.js` | Appels au backend |
| `src/pages/TableauDeBord.jsx` | Tableau de bord : chiffres clés, répartition, top 5, indice par province |
| `src/pages/Resultats.jsx` | Carte interactive : carte de l'indice et des critères, fiche commune, exports (PNG, SVG, CSV, GeoJSON, Shapefile) |
| `src/pages/Indice.jsx` | Analyses : analyse de référence et onglet « Autre région » (import d'une matrice, carte, exports) |
| `src/pages/Donnees.jsx` | Données : couches géographiques, téléchargement des données par commune, colonnes calculées |
| `src/analyseRegion.js` | Appels de l'onglet « Autre région » |
| `src/exportCarte.js` | Mise en page de la carte exportée en PNG ou SVG |
| `src/components/AnalyseIndice.jsx` | Statistiques descriptives, corrélations, lien de chaque critère avec l'indice |
| `src/components/CarteRegion.jsx` | Carte de l'indice d'une autre région (communes non calculées en gris) et ses exports |
| `src/components/FicheCommune.jsx` | Fiche d'une commune : indice, rang, note par critère, actions proposées |
| `src/components/EnTete.jsx` | En-tête de page, bouton d'import, messages |
| `src/components/FondCarte.jsx` | Fond de carte |
| `src/components/Legende.jsx` | Couleurs et légende des cartes |
| `src/components/Graphiques.jsx` | Nuage de points et graphiques |
| `src/style.css`, `src/theme.css` | Styles |
