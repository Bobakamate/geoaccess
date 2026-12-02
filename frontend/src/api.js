// Tous les appels au backend FastAPI (adresses /api/..., voir backend/main.py).

async function requete(url, options) {
  const reponse = await fetch(url, options)
  if (!reponse.ok) {
    let message = reponse.statusText
    try { message = (await reponse.json()).detail } catch { /* réponse sans JSON */ }
    throw new Error(message)
  }
  return reponse.json()
}

const json = (methode, corps) => ({
  method: methode,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(corps),
})

// Sans nom, le backend prend celui du fichier.
const envoyerFichier = (url, fichier, nom = '') => {
  const formulaire = new FormData()
  formulaire.append('fichier', fichier)
  formulaire.append('nom', nom)
  return requete(url, { method: 'POST', body: formulaire })
}

export const api = {
  provinces: () => requete('/api/provinces'),
  dimensions: () => requete('/api/dimensions'),
  communes: () => requete('/api/communes'),
  methodeParDefaut: () => requete('/api/methode/defaut'),

  // Couches brutes (MNT, routes, services…) et calculs possibles
  couches: () => requete('/api/couches'),
  operations: () => requete('/api/operations'),
  importerCouche: (fichier, nom) => envoyerFichier('/api/couches', fichier, nom),
  supprimerCouche: (id) => requete(`/api/couches/${id}`, { method: 'DELETE' }),
  geojsonCouche: (id) => requete(`/api/couches/${id}/geojson`),
  lienImage: (id) => `/api/couches/${id}/image`,

  // Matrices communes × critères
  jeux: () => requete('/api/jeux'),
  importerMatrice: (fichier, nom) => envoyerFichier('/api/jeux', fichier, nom),
  reinitialiserMatrice: (jeuId) => requete(`/api/jeux/${jeuId}/reinitialiser`, { method: 'POST' }),
  supprimerMatrice: (jeuId) => requete(`/api/jeux/${jeuId}`, { method: 'DELETE' }),
  jeuVide: (nom, communesDe) => requete('/api/jeux/vide', json('POST', { nom, communes_de: communesDe })),
  criteres: (jeuId) => requete(`/api/jeux/${jeuId}/criteres`),
  matrice: (jeuId) => requete(`/api/jeux/${jeuId}/matrice`),
  diagnostic: (jeuId) => requete(`/api/jeux/${jeuId}/diagnostic`),
  calculerCritere: (jeuId, demande) => requete(`/api/jeux/${jeuId}/calculs`, json('POST', demande)),
  supprimerCritere: (jeuId, code) => requete(`/api/jeux/${jeuId}/criteres/${code}`, { method: 'DELETE' }),

  // Indice (scénarios) et résultats
  scenarios: () => requete('/api/scenarios'),
  calculer: (nom, jeuId, methode) => requete('/api/scenarios', json('POST', { nom, jeu_id: jeuId, methode })),
  carte: (id) => requete(`/api/scenarios/${id}/carte`),
  classement: (id) => requete(`/api/scenarios/${id}/classement`),
  fiche: (id, code) => requete(`/api/scenarios/${id}/communes/${code}`),
  lienExport: (id, format) => `/api/scenarios/${id}/export?format=${format}`,
}
