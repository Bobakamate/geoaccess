// Couleurs partagées par les cartes et les graphiques.

// Magnitude (indice, critère) : 5 classes de même effectif, du clair (faible) au foncé (fort).
// Magnitude : du vert (peu enclavé) au rouge (très enclavé), comme la maquette.
export const COULEURS = ['#2E7D4F', '#A8C97F', '#F5C96B', '#E8893C', '#C8412B']
export const SANS_DONNEE = '#d9d9d9'
// Catégories (types de routes, de services…) : ordre fixe, jamais recyclé.
export const CATEGORIES = ['#2a78d6', '#eb6834', '#1baf7a', '#eda100', '#e87ba4', '#008300', '#6250d6', '#e34948']
// Classes de l'indice -> couleur (même rampe que la carte).
export const COULEUR_CLASSE = {
  'très faible': COULEURS[0], faible: COULEURS[1], moyen: COULEURS[2], fort: COULEURS[3], 'très fort': COULEURS[4],
}
// Noms affichés dans la légende, dans l'ordre des 5 classes.
export const LIBELLES = ['Très faible', 'Faible', 'Modéré', 'Élevé', 'Très élevé']
export const LIBELLE_SANS_DONNEE = 'commune urbaine'
// Les 4 seuils qui coupent les valeurs en 5 groupes de même taille.
export function calculerSeuils(valeurs) {
  const v = valeurs.filter((x) => x != null).sort((a, b) => a - b)
  if (!v.length) return []
  return [0.2, 0.4, 0.6, 0.8].map((q) => v[Math.floor(q * (v.length - 1))])
}

export function couleur(valeur, seuils) {
  if (valeur == null) return SANS_DONNEE
  const i = seuils.findIndex((s) => valeur <= s)
  return COULEURS[i === -1 ? 4 : i]
}

const arrondi = (x) => (Math.abs(x) >= 10 ? Math.round(x) : Math.round(x * 10) / 10).toLocaleString('fr-FR')

// Légende d'une carte en classes. min et max : bornes extrêmes (0 et 100 pour l'indice).
export default function Legende({ seuils, titre, min = 0, max = 100, note, sansDonnee = 'commune urbaine', classes = false }) {
  if (seuils.length < 4) return null
  const bornes = [min, ...seuils, max]
  return (
    <div className="legende">
      <div className="legende-titre">{titre}</div>
      {COULEURS.map((c, i) => (
        <div key={c} className="legende-ligne">
          <span className="pastille" style={{ background: c }} />
          {classes && <strong>{LIBELLES[i]}</strong>}{' '}
          <span className={classes ? 'legende-bornes' : ''}>
            {arrondi(bornes[i])} – {arrondi(bornes[i + 1])}
          </span>
        </div>
      ))}
      {sansDonnee && <div className="legende-ligne"><span className="pastille" style={{ background: SANS_DONNEE }} />{sansDonnee}</div>}
      {note && <div className="legende-note">{note}</div>}
    </div>
  )
}
