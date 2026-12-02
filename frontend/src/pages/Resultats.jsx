import { useEffect, useMemo, useState } from 'react'
import { GeoJSON } from 'react-leaflet'
import { api } from '../api.js'
import FondCarte from '../components/FondCarte.jsx'
import FicheCommune from '../components/FicheCommune.jsx'
import EnTete from '../components/EnTete.jsx'
import Legende, { COULEUR_CLASSE, calculerSeuils, couleur } from '../components/Legende.jsx'
import { Nuage, ParProvince, correlation } from '../components/Graphiques.jsx'

// Plusieurs façons de lire le même résultat ; chacune répond à une question.
const VUES = {
  carte: ['Carte', 'Plus la commune est foncée, plus elle est enclavée. Cliquez sur une commune pour voir sa fiche.'],
  classement: ['Classement', 'Les communes de la plus à la moins enclavée.'],
  profils: ['Par critère', "La note de chaque critère, de 0 (la commune la mieux placée) à 100 (la plus mal placée) : on voit pourquoi une commune est enclavée."],
  relations: ['Corrélations', "Deux colonnes face à face, un point par commune : plus les points sont alignés, plus le lien entre les deux est fort."],
  provinces: ['Par province', "L'indice des communes de chaque province."],
}
const nombre = (x, d = 1) => (x == null ? '–' : Number(x).toLocaleString('fr-FR', { maximumFractionDigits: d }))
const mediane = (v) => { const s = v.filter((x) => x != null).sort((a, b) => a - b); return s.length ? s[Math.floor((s.length - 1) / 2)] : null }

export default function Resultats({ scenarios, scenarioId, setScenarioId }) {
  const [vue, setVue] = useState('carte')
  const [geojson, setGeojson] = useState(null)
  const [lignes, setLignes] = useState([])        // classement : une ligne par commune calculée
  const [matrice, setMatrice] = useState([])      // valeurs brutes des critères du jeu
  const [criteres, setCriteres] = useState([])
  const [province, setProvince] = useState('')
  const [choisi, setChoisi] = useState(null)

  const scenario = scenarios.find((s) => s.id === scenarioId)
  useEffect(() => {
    setGeojson(null)
    api.carte(scenarioId).then(setGeojson)
    api.classement(scenarioId).then(setLignes)
  }, [scenarioId])
  useEffect(() => {
    if (!scenario) return
    api.matrice(scenario.jeu_id).then(setMatrice)
    api.criteres(scenario.jeu_id).then(setCriteres)
  }, [scenario?.jeu_id])

  // Critères utilisés dans ce résultat, chacun avec sa note de 0 à 100 (stockée dans scores_dimensions).
  const dims = useMemo(() => {
    const presentes = new Set(lignes.flatMap((l) => Object.keys(l.scores_dimensions || {})))
    return criteres.filter((c) => presentes.has(c.code)).map((c) => ({ code: c.code, libelle: c.libelle }))
  }, [lignes, criteres])
  const medianes = useMemo(() => Object.fromEntries(dims.map((d) => [d.code, mediane(lignes.map((l) => l.scores_dimensions[d.code]))])), [lignes, dims])
  const provinces = [...new Set(lignes.map((l) => l.province))].sort()
  const filtrees = lignes.filter((l) => !province || l.province === province)
  const tresFort = lignes.filter((l) => l.classe === 'très fort').length

  return (
    <div className="page-resultats">
      <EnTete titre="Résultats" aide={VUES[vue][1]}>
        <label className="discret">Résultat
          <select value={scenarioId} onChange={(e) => { setScenarioId(Number(e.target.value)); setChoisi(null) }} className="choix-scenario">
            {scenarios.map((s) => <option key={s.id} value={s.id}>{s.reference ? '★ ' : ''}{s.nom} ({s.nb_communes} communes)</option>)}
          </select>
        </label>
      </EnTete>
      <div className="barre-resultats">
        <nav className="onglets">
          {Object.entries(VUES).map(([cle, [nom]]) => (
            <button key={cle} className={vue === cle ? 'actif' : ''} onClick={() => setVue(cle)}>{nom}</button>
          ))}
        </nav>
        <span className="espace" />
        <span className="discret">{lignes.length} communes · {tresFort} très enclavées</span>
        <span className="discret">Télécharger :</span>
        <a className="bouton petit-bouton" href={api.lienExport(scenarioId, 'csv')}>CSV</a>
        <a className="bouton petit-bouton" href={api.lienExport(scenarioId, 'geojson')} download={`geoaccess_${scenarioId}.geojson`}>GeoJSON</a>
      </div>

      <div className="corps-resultats">
        <section className="vue">
          {vue === 'carte' && <VueCarte geojson={geojson} dims={dims} choisi={choisi} setChoisi={setChoisi} scenarioId={scenarioId} />}
          {vue === 'classement' && (
            <VueClassement lignes={filtrees} provinces={provinces} province={province} setProvince={setProvince}
              dims={dims} choisi={choisi} setChoisi={setChoisi} />
          )}
          {vue === 'profils' && (
            <VueProfils lignes={filtrees} provinces={provinces} province={province} setProvince={setProvince} criteres={criteres}
              dims={dims} choisi={choisi} setChoisi={setChoisi} />
          )}
          {vue === 'relations' && <VueRelations lignes={lignes} matrice={matrice} criteres={criteres} choisi={choisi} setChoisi={setChoisi} />}
          {vue === 'provinces' && <VueProvinces lignes={lignes} provinces={provinces} choisi={choisi} setChoisi={setChoisi} />}
        </section>
        <aside className="panneau">
          {choisi
            ? <FicheCommune scenarioId={scenarioId} code={choisi} criteres={dims} medianes={medianes} onFermer={() => setChoisi(null)} />
            : <Apercu lignes={lignes} setChoisi={setChoisi} />}
        </aside>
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
      <div className="legende-flottante">
        <select value={affiche} onChange={(e) => setAffiche(e.target.value)}>
          <option value="indice">Indice global</option>
          {dims.map((d) => <option key={d.code} value={d.code}>{d.libelle}</option>)}
        </select>
        <Legende seuils={seuils} titre={titre} note="0 = accessible · 100 = très enclavé" />
      </div>
    </div>
  )
}

function FiltreProvince({ provinces, province, setProvince }) {
  return (
    <select value={province} onChange={(e) => setProvince(e.target.value)}>
      <option value="">Toutes les provinces</option>
      {provinces.map((p) => <option key={p} value={p}>{p}</option>)}
    </select>
  )
}

function VueClassement({ lignes, provinces, province, setProvince, dims, choisi, setChoisi }) {
  const libelle = Object.fromEntries(dims.map((d) => [d.code, d.libelle]))
  return (
    <div className="contenu">
      <div className="barre-outils"><FiltreProvince {...{ provinces, province, setProvince }} />
        <span className="discret">{lignes.length} communes · {nombre(lignes.reduce((s, l) => s + (l.population || 0), 0), 0)} habitants</span></div>
      <table className="tableau">
        <thead><tr><th>Rang</th><th>Commune</th><th>Province</th><th className="num">Population</th><th>Indice</th><th>Classe</th><th>Critères critiques</th></tr></thead>
        <tbody>
          {lignes.map((l) => (
            <tr key={l.code} onClick={() => setChoisi(l.code)} className={l.code === choisi ? 'choisi' : ''}>
              <td>{l.rang}</td>
              <td><b>{l.nom_fr}</b></td>
              <td className="discret">{l.province}</td>
              <td className="num">{nombre(l.population, 0)}</td>
              <td><div className="barre petite"><div style={{ width: `${l.score}%`, background: COULEUR_CLASSE[l.classe] }} /></div> {nombre(l.score)}</td>
              <td><span className="classe" style={{ background: COULEUR_CLASSE[l.classe], color: ['fort', 'très fort'].includes(l.classe) ? '#fff' : '#3b2a00' }}>{l.classe}</span></td>
              <td>{l.dimensions_critiques.map((d) => <span key={d} className="puce">{libelle[d] ?? d}</span>)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

// Tableau coloré communes × critères : on voit d'un coup d'œil POURQUOI une commune est enclavée.
function VueProfils({ lignes, provinces, province, setProvince, dims, choisi, setChoisi, criteres }) {
  const seuils = [20, 40, 60, 80]
  return (
    <div className="contenu">
      <div className="barre-outils"><FiltreProvince {...{ provinces, province, setProvince }} />
      </div>
      <table className="tableau chaleur">
        <thead><tr><th>Commune</th><th className="num">Indice</th>{dims.map((d) => (
          <th key={d.code} className="num entete-critere">{d.libelle}</th>
        ))}</tr></thead>
        <tbody>
          {lignes.map((l) => (
            <tr key={l.code} onClick={() => setChoisi(l.code)} className={l.code === choisi ? 'choisi' : ''}>
              <td><b>{l.nom_fr}</b> <span className="discret">{l.province}</span></td>
              <td className="num"><b>{nombre(l.score)}</b></td>
              {dims.map((d) => {
                const v = l.scores_dimensions[d.code]
                const fonce = v > 60
                return <td key={d.code} className="num cellule" style={{ background: couleur(v, seuils), color: fonce ? '#fff' : '#3b2a00' }}>{nombre(v, 0)}</td>
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

// Nuage de points : est-ce qu'un critère (ou une dimension) explique l'indice ?
// Nuage de points : deux colonnes au choix (l'indice ou n'importe quel critère), un point par commune.
function VueRelations({ lignes, matrice, criteres, choisi, setChoisi }) {
  const options = [{ cle: 'indice', libelle: "Indice d'enclavement" },
    ...criteres.map((c) => ({ cle: c.code, libelle: `${c.libelle}${c.unite ? ` (${c.unite})` : ''}` }))]
  const [x, setX] = useState('')
  const [y, setY] = useState('indice')
  const cleX = x || options[1]?.cle
  const brut = Object.fromEntries(matrice.map((m) => [m.code, m]))
  const valeur = (l, cle) => (cle === 'indice' ? l.score : brut[l.code]?.[cle])
  const points = lignes.map((l) => ({ code: l.code, nom: l.nom_fr, province: l.province, x: valeur(l, cleX), y: valeur(l, y) }))
    .filter((p) => p.x != null && p.y != null)
  const r = correlation(points)
  const libelle = (cle) => options.find((o) => o.cle === cle)?.libelle ?? ''
  const ra = r == null ? null : Math.abs(Math.round(r * 100) / 100)  // même arrondi que l'affichage
  const force = r == null ? '' : ra >= 0.5 ? 'lien fort' : ra >= 0.3 ? 'lien modéré' : 'lien faible ou nul'
  const choix = (valeur, onChange) => (
    <select value={valeur} onChange={(e) => onChange(e.target.value)}>
      {options.map((o) => <option key={o.cle} value={o.cle}>{o.libelle}</option>)}
    </select>
  )

  return (
    <div className="vue-graphique">
      <div className="barre-outils axes">
        <label>Abscisse {choix(cleX, setX)}</label>
        <button title="Échanger abscisse et ordonnée" onClick={() => { setX(y); setY(cleX) }}>⇄</button>
        <label>Ordonnée {choix(y, setY)}</label>
      </div>
      <div className="lecture-r">
        <b>r = {r == null ? '–' : nombre(r, 2)}</b> · {force}{r != null && ra >= 0.3 && (r > 0
          ? " : quand l'abscisse augmente, l'ordonnée augmente aussi."
          : " : quand l'abscisse augmente, l'ordonnée diminue.")} <span className="discret">({points.length} communes)</span>
      </div>
      <div className="graphique"><Nuage points={points} libelleX={libelle(cleX)} libelleY={libelle(y)} choisi={choisi} onChoisir={setChoisi} /></div>
    </div>
  )
}

function VueProvinces({ lignes, provinces, choisi, setChoisi }) {
  const resume = provinces.map((p) => {
    const l = lignes.filter((x) => x.province === p)
    return {
      province: p, nb: l.length, moyenne: l.reduce((s, x) => s + x.score, 0) / l.length, mediane: mediane(l.map((x) => x.score)),
      tresFort: l.filter((x) => x.classe === 'très fort').length, population: l.reduce((s, x) => s + (x.population || 0), 0),
    }
  }).sort((a, b) => b.mediane - a.mediane)
  const ordre = resume.map((r) => r.province)
  return (
    <div className="vue-graphique">
      <div className="graphique court"><ParProvince lignes={lignes} provinces={ordre} choisi={choisi} onChoisir={setChoisi} /></div>
      <table className="tableau compact">
        <thead><tr><th>Province</th><th className="num">Communes</th><th className="num">Population</th><th className="num">Indice médian</th><th className="num">Indice moyen</th><th className="num">Très enclavées</th></tr></thead>
        <tbody>{resume.map((r) => (
          <tr key={r.province}><td><b>{r.province}</b></td><td className="num">{r.nb}</td><td className="num">{nombre(r.population, 0)}</td>
            <td className="num">{nombre(r.mediane)}</td><td className="num">{nombre(r.moyenne)}</td><td className="num">{r.tresFort}</td></tr>
        ))}</tbody>
      </table>
    </div>
  )
}
