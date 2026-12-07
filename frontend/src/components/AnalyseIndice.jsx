
import { useEffect, useMemo, useState } from 'react'
import { api } from '../api.js'
import { Nuage } from './Graphiques.jsx'
const nombre = (x, d = 2) => (x == null ? '–' : Number(x).toLocaleString('fr-FR', { maximumFractionDigits: d }))

function stats(valeurs) {
  const s = valeurs.filter((x) => x != null && !Number.isNaN(x)).sort((a, b) => a - b)
  const n = s.length
  if (!n) return null
  const q = (p) => { const i = (n - 1) * p, bas = Math.floor(i), haut = Math.ceil(i); return s[bas] + (s[haut] - s[bas]) * (i - bas) }
  const moy = s.reduce((a, b) => a + b, 0) / n
  const sd = Math.sqrt(s.reduce((a, b) => a + (b - moy) ** 2, 0) / (n - 1))
  return { n, moy, sd, min: s[0], q1: q(0.25), med: q(0.5), q3: q(0.75), max: s[n - 1] }
}
function rangs(v) {
  const t = v.map((x, i) => [x, i]).sort((a, b) => a[0] - b[0])
  const r = Array(v.length)
  let i = 0
  while (i < t.length) {
    let j = i
    while (j + 1 < t.length && t[j + 1][0] === t[i][0]) j++
    for (let k = i; k <= j; k++) r[t[k][1]] = (i + j) / 2 + 1
    i = j + 1
  }
  return r
}
function pearson(a, b) {
  const n = a.length
  if (n < 3) return null
  const ma = a.reduce((s, x) => s + x, 0) / n, mb = b.reduce((s, x) => s + x, 0) / n
  let num = 0, da = 0, db = 0
  for (let i = 0; i < n; i++) { num += (a[i] - ma) * (b[i] - mb); da += (a[i] - ma) ** 2; db += (b[i] - mb) ** 2 }
  return da && db ? num / Math.sqrt(da * db) : null
}
function correlation(x, y, methode) {
  const xs = [], ys = []
  x.forEach((v, i) => { if (v != null && y[i] != null) { xs.push(v); ys.push(y[i]) } })
  return methode === 'spearman' ? pearson(rangs(xs), rangs(ys)) : pearson(xs, ys)
}
const fond = (r) => (r == null ? {} : {
  background: r >= 0 ? `rgba(200,65,43,${Math.abs(r)})` : `rgba(42,120,214,${Math.abs(r)})`,
  color: Math.abs(r) > 0.55 ? '#fff' : 'inherit',
})

export default function AnalyseIndice({ scenario, donnees }) {
  const [lignes, setLignes] = useState([])
  const [matrice, setMatrice] = useState([])
  const [criteres, setCriteres] = useState([])
  const [methode, setMethode] = useState('spearman')
  const [cleX, setCleX] = useState('')

  useEffect(() => {
    if (donnees) { setLignes(donnees.lignes); setMatrice(donnees.matrice); setCriteres(donnees.criteres); return }
    if (!scenario) return
    api.classement(scenario.id).then(setLignes)
    api.matrice(scenario.jeu_id).then(setMatrice)
    api.criteres(scenario.jeu_id).then(setCriteres)
  }, [scenario?.id, donnees])

  const cols = useMemo(() => {
    const presentes = new Set(lignes.flatMap((l) => Object.keys(l.scores_dimensions || {})))
    return criteres.filter((c) => presentes.has(c.code))
  }, [lignes, criteres])
  const brut = useMemo(() => Object.fromEntries(matrice.map((m) => [m.code, m])), [matrice])
  const colonne = (code) => lignes.map((l) => { const v = brut[l.code]?.[code]; return v == null ? null : Number(v) })
  const indice = lignes.map((l) => l.score)
  const nom = (c) => `${c.libelle}${c.unite ? ` (${c.unite})` : ''}`

  const tableStats = useMemo(() => cols.map((c) => ({ c, s: stats(colonne(c.code)) })), [cols, lignes, brut])
  const corrCriteres = useMemo(() => cols.map((a) => cols.map((b) =>
    (a.code === b.code ? 1 : correlation(colonne(a.code), colonne(b.code), methode)))), [cols, lignes, brut, methode])
  const lienIndice = useMemo(() => cols.map((c) => ({ c, r: correlation(colonne(c.code), indice, methode) }))
    .sort((a, b) => Math.abs(b.r ?? 0) - Math.abs(a.r ?? 0)), [cols, lignes, brut, methode])

  if (!scenario && !donnees) return <div className="message">Aucun résultat de référence n'est disponible.</div>
  const choisi = cols.find((c) => c.code === (cleX || lienIndice[0]?.c.code))
  const points = choisi ? lignes.map((l, i) => ({ code: l.code, nom: l.nom_fr, province: l.province, x: colonne(choisi.code)[i], y: l.score }))
    .filter((p) => p.x != null && p.y != null) : []

  return (
    <div>

        <section className="carte-section">
          <h2>Statistiques descriptives</h2>
          <table className="tableau compact">
            <thead><tr><th>Critère</th><th className="num">Moyenne</th><th className="num">Médiane</th><th className="num">Écart-type</th>
              <th className="num">Min</th><th className="num">Q1</th><th className="num">Q3</th><th className="num">Max</th></tr></thead>
            <tbody>{tableStats.map(({ c, s }) => s && (
              <tr key={c.code}><td>{nom(c)}</td><td className="num">{nombre(s.moy)}</td><td className="num">{nombre(s.med)}</td>
                <td className="num">{nombre(s.sd)}</td><td className="num">{nombre(s.min)}</td><td className="num">{nombre(s.q1)}</td>
                <td className="num">{nombre(s.q3)}</td><td className="num">{nombre(s.max)}</td></tr>
            ))}</tbody>
          </table>
        </section>

        <section className="carte-section">
          <h2>Corrélations entre critères</h2>
          <div className="barre-outils">
            <select value={methode} onChange={(e) => setMethode(e.target.value)}>
              <option value="spearman">Spearman (recommandé : valeurs asymétriques)</option>
              <option value="pearson">Pearson</option>
            </select>
          </div>
          <table className="tableau compact">
            <thead><tr><th></th>{cols.map((c, i) => <th key={c.code} className="num" title={c.libelle}>{i + 1}</th>)}</tr></thead>
            <tbody>{cols.map((a, i) => (
              <tr key={a.code}><td>{i + 1}. {a.libelle}</td>
                {corrCriteres[i].map((r, j) => <td key={cols[j].code} className="num" style={fond(r)}>{nombre(r)}</td>)}</tr>
            ))}</tbody>
          </table>
          <p className="aide">Rouge : les deux critères augmentent ensemble. Bleu : l'un augmente quand l'autre diminue.</p>
        </section>

        <section className="carte-section">
          <h2>Lien de chaque critère avec l'indice</h2>
          {lienIndice.map(({ c, r }) => (
            <div key={c.code} style={{ display: 'grid', gridTemplateColumns: '1fr 160px 48px', gap: 12, alignItems: 'center', margin: '6px 0' }}>
              <span>{nom(c)}</span>
              <div className="barre"><div style={{ width: `${Math.abs(r ?? 0) * 100}%`, background: (r ?? 0) >= 0 ? '#C8412B' : '#2a78d6' }} /></div>
              <b>{nombre(r)}</b>
            </div>
          ))}
          <div className="barre-outils" style={{ marginTop: 16 }}>
            <select value={choisi?.code ?? ''} onChange={(e) => setCleX(e.target.value)}>
              {cols.map((c) => <option key={c.code} value={c.code}>{nom(c)}</option>)}
            </select>
          </div>
          <div className="graphique" style={{ height: 420 }}>
            {choisi && <Nuage points={points} libelleX={nom(choisi)} libelleY="Indice d'enclavement" choisi={null} onChoisir={() => {}} />}
          </div>
        </section>

        <section className="carte-section">
          <details>
            <summary><b>Méthodologie de l'indice</b></summary>
            <p>Les critères sont normalisés par Min-Max (0 = situation la plus favorable, 1 = la plus défavorable), pondérés par la méthode CRITIC, puis agrégés en un indice de 0 à 100.</p>
            <p><b>Exposition physique.</b> Les jours de fortes pluies par an et la part de terrain accidenté relèvent d'un même mécanisme : l'exposition physique. Pour ne pas sur-pondérer ce thème, ils sont regroupés en un critère composite. Chacun est d'abord normalisé séparément (r = (x − min) / (max − min)), puis les deux scores sont moyennés : C = (r<sub>pluie</sub> + r<sub>terrain</sub>) / 2. Le composite, compris entre 0 et 1, entre dans CRITIC comme n'importe quel autre critère.</p>
          </details>
        </section>

      
    </div>
  )
}