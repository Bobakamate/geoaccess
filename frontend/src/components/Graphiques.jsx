// Graphiques des résultats (bibliothèque recharts). Une seule série = une seule couleur ;
// la commune choisie est mise en évidence ; chaque point a une infobulle.
import {
  CartesianGrid, PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer,
  Scatter, ScatterChart, Tooltip, XAxis, YAxis, Legend,
} from 'recharts'
import { COULEURS } from './Legende.jsx'

const BLEU = '#2a78d6'
const CHOISI = '#8c1d10'
const AXE = { stroke: '#9ca3af', fontSize: 12 }
const nombre = (x, d = 1) => (x == null ? '–' : Number(x).toLocaleString('fr-FR', { maximumFractionDigits: d }))

function Bulle({ active, payload, x, y }) {
  if (!active || !payload?.length) return null
  const p = payload[0].payload
  return (
    <div className="bulle">
      <b>{p.nom}</b>{p.province && <span className="discret"> · {p.province}</span>}
      {x && <div>{x} : {nombre(p.x, 2)}</div>}
      {y && <div>{y} : {nombre(p.y, 1)}</div>}
    </div>
  )
}

// Point plus grand et foncé pour la commune choisie, entouré d'un anneau blanc.
const point = (choisi) => (props) => {
  const moi = props.payload.code === choisi
  return <circle cx={props.cx} cy={props.cy} r={moi ? 7 : 4.5} fill={moi ? CHOISI : BLEU}
    fillOpacity={moi ? 1 : 0.75} stroke="#ffffff" strokeWidth={moi ? 2 : 1} style={{ cursor: 'pointer' }} />
}

// Coefficient de corrélation de Pearson.
export function correlation(points) {
  const n = points.length
  if (n < 3) return null
  const mx = points.reduce((s, p) => s + p.x, 0) / n
  const my = points.reduce((s, p) => s + p.y, 0) / n
  let sxy = 0, sxx = 0, syy = 0
  for (const p of points) { sxy += (p.x - mx) * (p.y - my); sxx += (p.x - mx) ** 2; syy += (p.y - my) ** 2 }
  return sxx && syy ? sxy / Math.sqrt(sxx * syy) : null
}

// Nuage de points : un critère (x) face à l'indice (y).
export function Nuage({ points, libelleX, libelleY, choisi, onChoisir }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <ScatterChart margin={{ top: 10, right: 24, bottom: 36, left: 10 }}>
        <CartesianGrid stroke="#eef0f3" />
        <XAxis type="number" dataKey="x" name={libelleX} tick={AXE} stroke="#d1d5db"
          label={{ value: libelleX, position: 'bottom', offset: 16, fill: '#6b7280', fontSize: 12 }} />
        <YAxis type="number" dataKey="y" name={libelleY} tick={AXE} stroke="#d1d5db"
          label={{ value: libelleY, angle: -90, position: 'insideLeft', fill: '#6b7280', fontSize: 12, style: { textAnchor: 'middle' } }} />
        <Tooltip content={<Bulle x={libelleX} y={libelleY} />} cursor={{ strokeDasharray: '3 3' }} />
        <Scatter data={points} shape={point(choisi)} onClick={(p) => onChoisir(p.code)} isAnimationActive={false} />
      </ScatterChart>
    </ResponsiveContainer>
  )
}

// Une ligne par province, un point par commune (légèrement décalé pour ne pas se superposer).
export function ParProvince({ lignes, provinces, choisi, onChoisir }) {
  const rang = Object.fromEntries(provinces.map((p, i) => [p, i]))
  const points = lignes.map((l, i) => ({
    code: l.code, nom: l.nom_fr, province: l.province, x: l.score,
    y: rang[l.province] + (((i * 37) % 11) / 11 - 0.5) * 0.5,
  }))
  return (
    <ResponsiveContainer width="100%" height="100%">
      <ScatterChart margin={{ top: 10, right: 24, bottom: 36, left: 20 }}>
        <CartesianGrid stroke="#eef0f3" horizontal={false} />
        <XAxis type="number" dataKey="x" domain={[0, 100]} tick={AXE} stroke="#d1d5db"
          label={{ value: "Indice d'enclavement (0 à 100)", position: 'bottom', offset: 16, fill: '#6b7280', fontSize: 12 }} />
        <YAxis type="number" dataKey="y" domain={[-0.6, provinces.length - 0.4]} ticks={provinces.map((_, i) => i)}
          tickFormatter={(i) => provinces[i] ?? ''} tick={AXE} stroke="#d1d5db" width={110} reversed />
        <Tooltip content={<Bulle x="Indice" />} cursor={false} />
        <Scatter data={points} shape={point(choisi)}
          onClick={(p) => onChoisir(p.code)} isAnimationActive={false} />
      </ScatterChart>
    </ResponsiveContainer>
  )
}

// Profil d'une commune : ses scores par dimension face à la médiane des communes.
export function Profil({ donnees }) {
  return (
    <ResponsiveContainer width="100%" height={250}>
      <RadarChart data={donnees} outerRadius="70%" margin={{ top: 4, right: 30, bottom: 4, left: 30 }}>
        <PolarGrid stroke="#e5e7eb" />
        <PolarAngleAxis dataKey="libelle" tick={{ fontSize: 11, fill: '#374151' }} />
        <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
        <Radar name="Médiane des communes" dataKey="mediane" stroke="#6b7280" strokeDasharray="4 3" strokeWidth={1.5}
          fill="#6b7280" fillOpacity={0.06} isAnimationActive={false} />
        <Radar name="Cette commune" dataKey="commune" stroke={COULEURS[3]} strokeWidth={2} fill={COULEURS[3]}
          fillOpacity={0.25} isAnimationActive={false} />
        <Legend iconType="plainline" wrapperStyle={{ fontSize: 12 }} />
        <Tooltip formatter={(v) => nombre(v, 0)} />
      </RadarChart>
    </ResponsiveContainer>
  )
}
