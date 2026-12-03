import { useEffect, useState } from 'react'
import { api } from '../api.js'
import EnTete, { Message } from '../components/EnTete.jsx'

// Chaque choix de méthode avec une phrase qui dit ce qu'il change.
const PONDERATIONS = {
  critic: ['Automatique (CRITIC)', 'Les données décident : un critère qui varie beaucoup et ne répète pas les autres pèse plus.'],
  manuelle: ['Réglage manuel', 'Vous réglez le poids de chaque critère avec les curseurs du tableau.'],
}
const AGREGATIONS = {
  arithmetique: ['Moyenne', 'Un bon critère peut compenser un mauvais.'],
  geometrique: ['Moyenne géométrique', 'Un très mauvais critère ne peut pas être compensé par les autres.'],
  topsis: ['TOPSIS', 'Compare chaque commune à la pire et à la meilleure situation possibles.'],
  vikor: ['VIKOR', 'Tient compte à la fois du score global et du pire critère de la commune.'],
}
const TRANSFORMATIONS = { aucune: 'aucune', log: 'log(1 + x)', winsor: 'winsorisation 1 %' }

// Étape 2 : choisir les critères de la matrice et la méthode, puis calculer l'indice.
export default function Indice({ jeux, jeuId, setJeuId, dimensions, onCalcule }) {
  const [criteres, setCriteres] = useState([])
  const [methode, setMethode] = useState(null)
  const [detail, setDetail] = useState(false)
  const [nom, setNom] = useState('')
  const [erreur, setErreur] = useState(null)
  const [occupe, setOccupe] = useState(false)

  useEffect(() => { api.methodeParDefaut().then((m) => setMethode({ ...m, ponderation: 'critic' })) }, [])  
  useEffect(() => {
    if (!jeuId) return
    api.criteres(jeuId).then((liste) => setCriteres(liste.map((c) => ({
      ...c, inclus: !!c.dimension && c.role === 'critere', poids: 1, transformation: c.transformation || 'aucune',
    }))))
  }, [jeuId])

  const modifier = (code, champ, valeur) =>
    setCriteres((liste) => liste.map((c) => (c.code === code ? { ...c, [champ]: valeur } : c)))

  async function calculer() {
    setErreur(null); setOccupe(true)
    const choisis = criteres.filter((c) => c.inclus).map((c) => ({
      code: c.code, dimension: c.dimension, sens: Number(c.sens), transformation: c.transformation, poids: Number(c.poids),
    }))
    const titre = nom || `${jeux.find((j) => j.id === jeuId)?.nom} · ${PONDERATIONS[methode.ponderation][0]} · ${AGREGATIONS[methode.agregation][0]}`
    try {
      const rep = await api.calculer(titre, jeuId, { ...methode, criteres: choisis })
      await onCalcule(rep.scenario_id)
    } catch (err) { setErreur(err.message) } finally { setOccupe(false) }
  }

  if (!methode) return <div className="contenu">Chargement…</div>
  const utilises = criteres.filter((c) => c.inclus).length
  const principaux = criteres.filter((c) => c.role === 'critere' && c.dimension)
  const autres = criteres.filter((c) => !(c.role === 'critere' && c.dimension))
  const manuel = methode.ponderation === 'manuelle'

  const ligne = (c) => (
    <tr key={c.code} className={c.inclus ? '' : 'grise'}>
      <td><input type="checkbox" checked={c.inclus} onChange={(e) => modifier(c.code, 'inclus', e.target.checked)} /></td>
      <td>{c.libelle} {c.unite && <span className="discret">({c.unite})</span>}
        {c.origine ? <span className="nom-colonne">calculé : {c.origine}</span>
          : c.libelle !== c.code && <span className="nom-colonne">colonne « {c.code} »</span>}</td>
      <td>
        <select value={c.sens} onChange={(e) => modifier(c.code, 'sens', Number(e.target.value))}>
          <option value={1}>enclave plus</option><option value={-1}>enclave moins</option>
        </select>
      </td>
      {detail && <>
        <td>
          <select value={c.dimension ?? ''} onChange={(e) => modifier(c.code, 'dimension', e.target.value || null)}>
            <option value="">—</option>
            {dimensions.map((d) => <option key={d.code} value={d.code}>{d.libelle}</option>)}
          </select>
        </td>
        <td>
          <select value={c.transformation} onChange={(e) => modifier(c.code, 'transformation', e.target.value)}>
            {Object.entries(TRANSFORMATIONS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </td>
        <td className="num discret">{c.min} · {c.moyenne} · {c.max}</td>
      </>}
      {manuel && <td>
        <input type="range" min="0" max="5" step="0.5" value={c.poids}
          onChange={(e) => modifier(c.code, 'poids', e.target.value)} />
        <span className="discret"> {c.poids}</span>
      </td>}
    </tr>
  )

  return (
    <div className="page">
      <EnTete titre="Analyses" aide="Choisissez la matrice, les critères et la méthode, puis lancez le calcul. Le résultat s'ouvre dans l'onglet Résultats." />
      <Message message={erreur && { type: 'erreur', texte: erreur }} onFermer={() => setErreur(null)} />
      <div className="contenu">
        <div className="colonne-centree">
          <section className="carte-section">
            <h2>1. Matrice</h2>
            <select value={jeuId ?? ''} onChange={(e) => setJeuId(Number(e.target.value))}>
              {jeux.map((j) => <option key={j.id} value={j.id}>{j.nom} ({j.nb_communes} communes)</option>)}
            </select>
          </section>

          <section className="carte-section">
            <h2>2. Critères <span className="compte">{utilises} retenus</span></h2>
            <p className="aide">Cochez les critères à utiliser. Pour chacun, dites si une valeur plus haute rend la commune plus ou moins enclavée.</p>
            <label className="case"><input type="checkbox" checked={detail} onChange={(e) => setDetail(e.target.checked)} />
              Afficher les réglages détaillés (thème de l'action, transformation, valeurs)</label>
            <table className="tableau fixe">
              <thead>
                <tr><th></th><th>Critère</th><th>Une valeur plus haute…</th>
                  {detail && <><th>Thème (action proposée)</th><th>Transformation</th><th className="num">min · moyenne · max</th></>}
                  {manuel && <th>Poids</th>}</tr>
              </thead>
              <tbody>
                {principaux.map(ligne)}
                {autres.length > 0 && (
                  <tr className="separateur"><td colSpan={9}>Autres colonnes (information, validation) : non utilisées par défaut</td></tr>
                )}
                {autres.map(ligne)}
              </tbody>
            </table>
          </section>

          <section className="carte-section">
            <h2>3. Méthode</h2>
            <Choix titre="Poids des critères" options={PONDERATIONS} valeur={methode.ponderation}
              onChange={(v) => setMethode({ ...methode, ponderation: v })} />
              {manuel && (
                <button className="bouton petit-bouton" onClick={() => setMethode({ ...methode, ponderation: 'critic' })}>
                  Revenir aux poids CRITIC
                </button>
              )}
            <details className="avance">
              <summary>Réglages avancés</summary>
              <div className="grille-reglages">
                <label>Mise à l'échelle
                  <select value={methode.normalisation} onChange={(e) => setMethode({ ...methode, normalisation: e.target.value })}>
                    <option value="minmax">Min-max (0 à 100)</option><option value="zscore">Score z</option>
                  </select>
                </label>
                <label>Classes
                  <select value={methode.classification} onChange={(e) => setMethode({ ...methode, classification: e.target.value })}>
                    <option value="quantiles">Même nombre de communes par classe</option>
                    <option value="seuils">Seuils fixes (0-20, 20-40…)</option>
                  </select>
                </label>
                <label>Nombre de classes
                  <select value={methode.nb_classes} onChange={(e) => setMethode({ ...methode, nb_classes: Number(e.target.value) })}>
                    {[3, 4, 5].map((n) => <option key={n} value={n}>{n}</option>)}
                  </select>
                </label>
              </div>
            </details>
          </section>

          <div className="pied-calcul">
            <input type="text" value={nom} onChange={(e) => setNom(e.target.value)} placeholder="Nom du résultat (facultatif)" />
            <button className="principal" onClick={calculer} disabled={occupe || utilises < 2}>
              {occupe ? 'Calcul…' : `Calculer l'indice (${utilises} critères)`}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

// Un choix parmi quelques options, chacune avec sa phrase d'explication.
function Choix({ titre, options, valeur, onChange }) {
  return (
    <div className="choix-groupe">
      <div className="titre-bloc">{titre}</div>
      <div className="choix-options">
        {Object.entries(options).map(([cle, [nom, aide]]) => (
          <label key={cle} className={`choix ${valeur === cle ? 'actif' : ''}`}>
            <input type="radio" checked={valeur === cle} onChange={() => onChange(cle)} />
            <span><b>{nom}</b><span className="discret">{aide}</span></span>
          </label>
        ))}
      </div>
    </div>
  )
}
