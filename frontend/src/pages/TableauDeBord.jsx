import { useEffect, useMemo, useState } from 'react'
import { api } from '../api.js'
import EnTete from '../components/EnTete.jsx'
import { COULEUR_CLASSE, LIBELLES, calculerSeuils, couleur } from '../components/Legende.jsx'

const CLASSES = ['très faible', 'faible', 'moyen', 'fort', 'très fort']
const nombre = (x, d = 1) => (x == null ? '–' : Number(x).toLocaleString('fr-FR', { maximumFractionDigits: d }))

export default function TableauDeBord({ scenarioId, onOuvrirCarte }) {
  const [lignes, setLignes] = useState([])
  useEffect(() => { api.classement(scenarioId).then(setLignes) }, [scenarioId])

  const calc = useMemo(() => {
    if (!lignes.length) return null
    const n = lignes.length
    const effectifs = CLASSES.map((c) => lignes.filter((l) => l.classe === c).length)
    const moyenne = lignes.reduce((s, l) => s + l.score, 0) / n
    const popTresFort = lignes.filter((l) => l.classe === 'très fort').reduce((s, l) => s + (l.population || 0), 0)
    const seuils = calculerSeuils(lignes.map((l) => l.score))
    const provinces = [...new Set(lignes.map((l) => l.province))].map((p) => {
      const l = lignes.filter((x) => x.province === p)
      return { province: p, nb: l.length, moyenne: l.reduce((s, x) => s + x.score, 0) / l.length,
        tresFort: l.filter((x) => x.classe === 'très fort').length }
    }).sort((a, b) => b.moyenne - a.moyenne)
    return { n, effectifs, moyenne, popTresFort, seuils, provinces }
  }, [lignes])

  if (!calc) return <div className="message">Chargement…</div>
  const { n, effectifs, moyenne, popTresFort, seuils, provinces } = calc

  return (
    <div className="tdb">
      <EnTete titre="Tableau de bord" aide="Où l'enclavement est le plus fort, et qui est concerné." />

      <div className="tdb-chiffres">
        <Chiffre valeur={n} libelle="Communes analysées" />
        <Chiffre valeur={effectifs[4]} libelle="Communes très enclavées" />
        <Chiffre valeur={nombre(moyenne)} libelle="Indice moyen (sur 100)" />
        <Chiffre valeur={nombre(popTresFort, 0)} libelle="Habitants en zone très enclavée" />
      </div>

      <div className="tdb-grille">
        <section className="tdb-carte">
          <h3>Répartition des communes</h3>
          <div className="tdb-anneau-bloc">
            <Anneau effectifs={effectifs} total={n} />
            <ul className="tdb-legende">
              {CLASSES.map((c, i) => (
                <li key={c}><span className="pastille" style={{ background: COULEUR_CLASSE[c] }} />
                  {LIBELLES[i]} <b>{nombre((effectifs[i] / n) * 100)} %</b></li>
              ))}
            </ul>
          </div>
        </section>

        <section className="tdb-carte">
          <h3>Top 5 des communes les plus enclavées</h3>
          <ol className="tdb-top">
            {lignes.slice(0, 5).map((l) => (
              <li key={l.code}>
                <span>{l.nom_fr} <span className="discret">({l.province})</span></span>
                <span className="classe" style={{ background: COULEUR_CLASSE[l.classe], color: '#fff' }}>{l.classe}</span>
                <b>{nombre(l.score)}</b>
              </li>
            ))}
          </ol>
        </section>

        <section className="tdb-carte tdb-large">
          <h3>Indice moyen par province</h3>
          {provinces.map((p) => (
            <div key={p.province} className="tdb-ligne">
              <span className="tdb-nom">{p.province}</span>
              <div className="barre"><div style={{ width: `${p.moyenne}%`, background: couleur(p.moyenne, seuils) }} /></div>
              <b>{nombre(p.moyenne)}</b>
              <span className="discret">{p.tresFort} très enclavée{p.tresFort > 1 ? 's' : ''} / {p.nb}</span>
            </div>
          ))}
        </section>
      </div>

      <button className="bouton" onClick={onOuvrirCarte}>Explorer la carte →</button>
    </div>
  )
}

function Chiffre({ valeur, libelle }) {
  return <div className="tdb-chiffre"><b>{valeur}</b><span>{libelle}</span></div>
}

function Anneau({ effectifs, total }) {
  const R = 60, C = 2 * Math.PI * R
  let decalage = 0
  return (
    <svg width="170" height="170" viewBox="0 0 170 170">
      <g transform="rotate(-90 85 85)">
        {effectifs.map((e, i) => {
          const part = (e / total) * C
          const cercle = (
            <circle key={i} cx="85" cy="85" r={R} fill="none" stroke={COULEUR_CLASSE[CLASSES[i]]} strokeWidth="26"
              strokeDasharray={`${part} ${C - part}`} strokeDashoffset={-decalage} />
          )
          decalage += part
          return cercle
        })}
      </g>
      <text x="85" y="82" textAnchor="middle" fontSize="26" fontWeight="700" fill="#14452f">{total}</text>
      <text x="85" y="102" textAnchor="middle" fontSize="12" fill="#6b7280">communes</text>
    </svg>
  )
}