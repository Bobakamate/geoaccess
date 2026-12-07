import { useEffect, useState } from 'react'
import { api } from '../api.js'
import EnTete, { Message } from '../components/EnTete.jsx'
import AnalyseIndice from '../components/AnalyseIndice.jsx'
import CarteRegion from '../components/CarteRegion.jsx'
import { calculerRegion, exporterRegion, exporterShapefile, poidsReference, versDonnees, pct } from '../analyseRegion.js'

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
export default function Indice({ jeux, jeuId, setJeuId, dimensions, onCalcule, scenarios }) {
  const [criteres, setCriteres] = useState([])
  const [methode, setMethode] = useState(null)
  const [detail, setDetail] = useState(false)
  const [nom, setNom] = useState('')
  const [erreur, setErreur] = useState(null)
  const [occupe, setOccupe] = useState(false)
  const [onglet, setOnglet] = useState('reference')
  const [monId, setMonId] = useState(null)
  const [fichier, setFichier] = useState(null)
  const [nomRegion, setNomRegion] = useState('')
  const [region, setRegion] = useState(null)   // { rep, donnees, fichier }
  const [refPoids, setRefPoids] = useState(null)
  const [calculRegion, setCalculRegion] = useState(false)
  const reference = scenarios.find((s) => s.reference) ?? scenarios[0]
  const mon = scenarios.find((s) => s.id === monId)

  useEffect(() => { api.methodeParDefaut().then((m) => setMethode({ ...m, ponderation: 'critic' })) }, [])  
  useEffect(() => {
    if (!jeuId) return
    api.criteres(jeuId).then((liste) => setCriteres(liste.map((c) => ({
      ...c, inclus: !!c.dimension && c.role === 'critere', poids: 1, transformation: c.transformation || 'aucune',
    }))))
  }, [jeuId])

  const modifier = (code, champ, valeur) =>
    setCriteres((liste) => liste.map((c) => (c.code === code ? { ...c, [champ]: valeur } : c)))

  async function lancerRegion() {
    setErreur(null); setCalculRegion(true)
    try {
      const rep = await calculerRegion(fichier, nomRegion)
      setRegion({ rep, donnees: versDonnees(rep), fichier, nom: nomRegion.trim() })
      if (!refPoids) setRefPoids(await poidsReference())
    } catch (err) { setErreur(err.message) } finally { setCalculRegion(false) }
  }

  async function calculer() {
    setErreur(null); setOccupe(true)
    const choisis = criteres.filter((c) => c.inclus).map((c) => ({
      code: c.code, dimension: c.dimension, sens: Number(c.sens), transformation: c.transformation, poids: Number(c.poids),
    }))
    const titre = nom || `${jeux.find((j) => j.id === jeuId)?.nom} · ${PONDERATIONS[methode.ponderation][0]} · ${AGREGATIONS[methode.agregation][0]}`
    try {
      const rep = await api.calculer(titre, jeuId, { ...methode, criteres: choisis })
      await onCalcule(rep.scenario_id)
      setMonId(rep.scenario_id)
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
      <EnTete titre="Analyses" aide="Analysez l'indice GeoAccess de référence, ou appliquez la même méthode à une autre région." />

      <nav className="onglets" style={{ margin: '0 24px' }}>
        <button className={onglet === 'reference' ? 'actif' : ''} onClick={() => setOnglet('reference')}>
          Analyse de référence (indice GeoAccess)
        </button>
        <button className={onglet === 'perso' ? 'actif' : ''} onClick={() => setOnglet('perso')}>
          Autre région
        </button>
      </nav>

      {onglet === 'reference' && (
        <div className="contenu">
          <div className="colonne-centree">
            <AnalyseIndice scenario={reference} />
          </div>
        </div>
      )}

      {onglet === 'perso' && (
        <>
          <Message message={erreur && { type: 'erreur', texte: erreur }} onFermer={() => setErreur(null)} />
          <div className="contenu">
            <div className="colonne-centree">
              <section className="carte-section">
                <h2>Appliquer la même méthode à une autre région</h2>
                <p className="aide">Chargez la matrice d'une autre région avec les mêmes 7 critères (tous positifs : une valeur élevée augmente l'enclavement). La plateforme recalcule la normalisation, les poids CRITIC et l'indice avec exactement la méthode de la référence.</p>
                <p className="aide">Exposition physique : donnez les <b>jours de fortes pluies par an</b> et la <b>part du terrain accidenté</b>, la plateforme calcule l'indice composite (chacun ramené entre 0 et 1, puis moyenne). Si vous l'avez déjà calculé, ajoutez plutôt la colonne <code>contrainte_physique_climatique</code>.</p>
                <p><a href="/api/analyse/modele">Télécharger le fichier modèle (.xlsx)</a></p>
                <div className="champs-region">
                  <label>
                    <span><b>Matrice des communes</b> <span className="discret">.xlsx ou .csv · le nom de chaque commune sert à la placer sur la carte du Maroc</span></span>
                    <input type="file" accept=".xlsx,.xls,.csv" onChange={(e) => setFichier(e.target.files[0] ?? null)} />
                  </label>
                  <label>
                    <span><b>Nom de l'analyse</b> <span className="discret">facultatif · affiché sur les résultats et sur la carte exportée</span></span>
                    <input type="text" value={nomRegion} onChange={(e) => setNomRegion(e.target.value)} placeholder="ex. Région de l'Oriental" />
                  </label>
                </div>
                <div className="ligne-boutons">
                  <button className="principal" onClick={() => lancerRegion()} disabled={!fichier || calculRegion}>
                    {calculRegion ? 'Calcul…' : "Calculer l'indice"}
                  </button>
                </div>
              </section>

              {region && (
                <>
                  <section className="carte-section">
                    <h2>{region.rep.nom} <span className="compte">{region.rep.n_communes} communes</span></h2>
                    {region.rep.notes?.map((a) => <p className="aide" key={a}>ℹ {a}</p>)}
                    {region.rep.avertissements.map((a) => <p className="aide" key={a}>⚠ {a}</p>)}
                    <p className="aide">Les poids et la normalisation sont recalculés sur les données de cette région : son indice est relatif à elle-même et n'est pas comparable à celui de la référence.</p>
                    <button className="bouton" onClick={() => exporterRegion(region.fichier).catch((e) => setErreur(e.message))}>
                      Exporter en Excel
                    </button>
                  </section>

                  <CarteRegion carte={region.rep.carte} nomRegion={region.nom}
                    onShapefile={() => exporterShapefile(region.fichier, region.nom)} />

                  <section className="carte-section">
                    <h2>Poids CRITIC : référence et cette région</h2>
                    <table className="tableau compact">
                      <thead><tr><th>Critère</th><th className="num">Référence</th><th className="num">Cette région</th></tr></thead>
                      <tbody>{region.rep.poids.map((p) => (
                        <tr key={p.code}>
                          <td>{p.libelle}</td>
                          <td className="num">{pct(refPoids?.find((r) => r.code === p.code)?.poids_pct)}</td>
                          <td className="num">{pct(p.poids_pct)}</td>
                        </tr>
                      ))}</tbody>
                    </table>
                  </section>

                  <AnalyseIndice donnees={region.donnees} />
                </>
              )}
            </div>
          </div>
        </>
      )}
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