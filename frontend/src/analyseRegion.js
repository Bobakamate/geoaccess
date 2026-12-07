// Appels et conversions pour l'onglet « Autre région » (calcul sans base de données).
export const pct = (x) => (x == null ? '–' : `${Number(x).toLocaleString('fr-FR', { maximumFractionDigits: 1 })} %`)

async function envoyer(url, fichier, nom) {
  const f = new FormData()
  f.append('fichier', fichier)
  if (nom) f.append('nom', nom)
  const r = await fetch(url, { method: 'POST', body: f })
  if (!r.ok) {
    let msg = `Erreur ${r.status}`
    try { msg = (await r.json()).detail || msg } catch { /* réponse non JSON */ }
    throw new Error(msg)
  }
  return r
}

export async function calculerRegion(fichier, nom) {
  return (await envoyer('/api/analyse/region', fichier, nom)).json()
}

export async function poidsReference() {
  const r = await fetch('/api/analyse/reference')
  return r.ok ? (await r.json()).poids : null
}

export async function exporterRegion(fichier) {
  const blob = await (await envoyer('/api/analyse/region/export', fichier)).blob()
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `indice_${fichier.name.replace(/\.[^.]+$/, '')}.xlsx`
  a.click()
  URL.revokeObjectURL(a.href)
}

// Met le résultat au format attendu par AnalyseIndice (le même que le classement d'un scénario).
export function versDonnees(rep) {
  return {
    lignes: rep.communes.map((c) => ({
      code: c.code_commune ?? c.nom_commune, nom_fr: c.nom_commune ?? c.code_commune, province: c.province,
      rang: c.rang, classe: c.classe, score: c.indice * 100,
      scores_dimensions: Object.fromEntries(Object.entries(c.normalisees).map(([k, v]) => [k, v * 100])),
    })),
    matrice: rep.communes.map((c) => ({ code: c.code_commune ?? c.nom_commune, ...c.valeurs })),
    criteres: rep.poids.map((p) => ({ code: p.code, libelle: p.libelle, unite: p.unite })),
  }
}