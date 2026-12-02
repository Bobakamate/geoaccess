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
| `src/App.jsx` | Menu des 3 pages et données partagées entre elles (matrice et résultat choisis) |
| `src/api.js` | Tous les appels au backend |
| `src/pages/Donnees.jsx` | Page 1 : matrice des critères (import, réinitialisation, carte, tableau) et couches géographiques (affichage, import, calcul d'un nouveau critère) |
| `src/pages/Indice.jsx` | Page 2 : choix des critères, de leur sens et de la méthode, puis calcul |
| `src/pages/Resultats.jsx` | Page 3 : carte, classement, note par critère, corrélations, provinces, export |
| `src/components/FicheCommune.jsx` | Fiche d'une commune : indice, rang, note par critère, actions proposées |
| `src/components/EnTete.jsx` | En-tête de page, bouton d'import, messages |
| `src/components/FondCarte.jsx` | Fond de carte OpenStreetMap |
| `src/components/Legende.jsx` | Couleurs et légende des cartes |
| `src/components/Graphiques.jsx` | Nuage de points, graphique par province, corrélation |
| `src/style.css` | Styles |
