import { useEffect, useMemo, useState } from 'react'
import { GeoJSON } from 'react-leaflet'
import { api } from '../api.js'
import FondCarte from '../components/FondCarte.jsx'
import FicheCommune from '../components/FicheCommune.jsx'
import EnTete from '../components/EnTete.jsx'
import Legende, { calculerSeuils, couleur } from '../components/Legende.jsx'
import { exporterCarte } from '../exportCarte.js'
// Plusieurs façons de lire le même résultat ; chacune répond à une question.
const AIDE = 'Plus la commune est foncée, plus elle est enclavée. Cliquez sur une commune pour voir sa fiche.'

const nombre = (x, d = 1) => (x == null ? '–' : Number(x).toLocaleString('fr-FR', { maximumFractionDigits: d }))
const mediane = (v) => { const s = v.filter((x) => x != null).sort((a, b) => a - b); return s.length ? s[Math.floor((s.length - 1) / 2)] : null }

export default function Resultats({ scenarios, scenarioId, setScenarioId }) {
  const [geojson, setGeojson] = useState(null)
  const [lignes, setLignes] = useState([])        // classement : une ligne par commune calculée
  const [criteres, setCriteres] = useState([])
  const [choisi, setChoisi] = useState(null)
  

  const scenario = scenarios.find((s) => s.id === scenarioId)
  useEffect(() => {
    setGeojson(null)
    api.carte(scenarioId).then(setGeojson)
    api.classement(scenarioId).then(setLignes)
  }, [scenarioId])
  useEffect(() => {
    if (!scenario) return
    api.criteres(scenario.jeu_id).then(setCriteres)
  }, [scenario?.jeu_id])

  // Critères utilisés dans ce résultat, chacun avec sa note de 0 à 100 (stockée dans scores_dimensions).
  const dims = useMemo(() => {
    const presentes = new Set(lignes.flatMap((l) => Object.keys(l.scores_dimensions || {})))
    return criteres.filter((c) => presentes.has(c.code)).map((c) => ({ code: c.code, libelle: c.libelle }))
  }, [lignes, criteres])
  const medianes = useMemo(() => Object.fromEntries(dims.map((d) => [d.code, mediane(lignes.map((l) => l.scores_dimensions[d.code]))])), [lignes, dims])
  const tresFort = lignes.filter((l) => l.classe === 'très fort').length

  return (
    <div className="page-resultats">
      <EnTete titre="Carte interactive" aide={AIDE}>
        {scenarios.length > 1 && (
          <label className="discret">Résultat
            <select value={scenarioId} onChange={(e) => { setScenarioId(Number(e.target.value)); setChoisi(null) }} className="choix-scenario">
              {scenarios.map((s) => <option key={s.id} value={s.id}>{s.reference ? '★ ' : ''}{s.nom} ({s.nb_communes} communes)</option>)}
            </select>
          </label>
        )}
      </EnTete>
      <div className="barre-resultats">
        
        <span className="espace" />
        <span className="discret">{lignes.length} communes · {tresFort} très enclavées</span>
        <span className="discret">Télécharger :</span>
        <a className="bouton petit-bouton" href={api.lienExport(scenarioId, 'csv')}>CSV</a>
        <a className="bouton petit-bouton" href={api.lienExport(scenarioId, 'geojson')} download={`geoaccess_${scenarioId}.geojson`}>GeoJSON</a>
        <a className="bouton petit-bouton" href={api.lienExport(scenarioId, 'shp')}>Shapefile</a>
      </div>

      <div className="corps-resultats" style={{ display: 'flex' }}>
        <section className="vue" style={{ flex: 1, minWidth: 0, position: 'relative' }}>
          <VueCarte geojson={geojson} dims={dims} choisi={choisi} setChoisi={setChoisi} scenarioId={scenarioId} />
          {choisi && (
            <aside className="panneau panneau-fiche" style={{ position: 'absolute', top: 12, left: 64, bottom: 12, width: 560, maxWidth: 'calc(100% - 320px)',
              overflowY: 'auto', zIndex: 1000, background: '#fff', borderRadius: 12, boxShadow: '0 6px 24px rgba(0,0,0,.25)' }}>
              <FicheCommune scenarioId={scenarioId} code={choisi} criteres={dims} medianes={medianes} onFermer={() => setChoisi(null)} />
            </aside>
          )}
        </section>
      </div>
    </div>
  )
}

function Apercu({ lignes, setChoisi }) {
  return (
    <div className="fiche">
      <h2>Les plus enclavées</h2>
      <ul className="top">
        {lignes.slice(0, 10).map((l) => (
          <li key={l.code} onClick={() => setChoisi(l.code)}>
            <span className="rang">{l.rang}.</span>
            <span className="nom">{l.nom_fr} <span className="discret">({l.province})</span></span>
            <b>{nombre(l.score)}</b>
          </li>
        ))}
      </ul>
      <p className="discret">Cliquez sur une commune (carte, tableau ou graphique) pour voir sa fiche et les actions proposées.</p>
    </div>
  )
}

function VueCarte({ geojson, dims, choisi, setChoisi, scenarioId }) {
  const [affiche, setAffiche] = useState('indice')  // 'indice' ou le code d'une dimension
  const valeur = (p) => (affiche === 'indice' ? p.score : p.scores_dimensions?.[affiche] ?? null)
  const seuils = useMemo(() => (geojson ? calculerSeuils(geojson.features.map((f) => valeur(f.properties))) : []), [geojson, affiche])
  const titre = affiche === 'indice' ? "Indice d'enclavement" : dims.find((d) => d.code === affiche)?.libelle
  const noteLegende = affiche === 'indice' ? '0 = accessible · 100 = très enclavé'
    : '0 = commune la moins défavorisée de la région · 100 = la plus défavorisée'
  const telecharger = (format) => exporterCarte({ format, geojson, valeur, seuils, titre, note: noteLegende })
    .catch(() => alert("L'export de la carte a échoué."))

  return (
    <div className="zone-carte">
      <FondCarte cadrage={geojson}>
        {geojson && (
          <GeoJSON key={`${scenarioId}-${affiche}-${choisi}`} data={geojson}
            style={(f) => ({
              fillColor: couleur(valeur(f.properties), seuils), fillOpacity: 0.85,
              color: f.properties.code === choisi ? '#111' : '#ffffff', weight: f.properties.code === choisi ? 3 : 0.8,
            })}
            onEachFeature={(f, couche) => {
              const v = valeur(f.properties)
              couche.bindTooltip(`<b>${f.properties.nom_fr}</b><br>${v == null ? 'non calculé' : `${v.toFixed(1)} / 100`}`, { sticky: true })
              couche.on('click', () => f.properties.score != null && setChoisi(f.properties.code))
            }} />
        )}
      </FondCarte>
      <div className="legende-flottante" style={{ left: 'auto', bottom: 'auto', top: 12, right: 12, width: 230 }}>
        <select value={affiche} onChange={(e) => setAffiche(e.target.value)}>
          <option value="indice">Indice global</option>
          {dims.map((d) => <option key={d.code} value={d.code}>{d.libelle}</option>)}
        </select>
        <Legende seuils={seuils} titre={titre} note="0 = accessible · 100 = très enclavé" classes />
        <div style={{ display: 'flex', gap: 8, marginTop: 10 }}>
          <button className="bouton petit-bouton" disabled={!geojson} onClick={() => telecharger('png')}>Télécharger la carte (PNG)</button>
          <button className="bouton petit-bouton" disabled={!geojson} onClick={() => telecharger('svg')}>SVG</button>
        </div>
      </div>
    </div>
  )
}


