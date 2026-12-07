import { useEffect, useMemo, useState } from 'react'
import { GeoJSON, ImageOverlay, CircleMarker, Tooltip } from 'react-leaflet'
import { api } from '../api.js'
import FondCarte from '../components/FondCarte.jsx'
import EnTete, { BoutonImport, Message } from '../components/EnTete.jsx'
import Legende, { CATEGORIES, SANS_DONNEE, calculerSeuils, couleur } from '../components/Legende.jsx'

const TYPES = { raster: 'raster', ligne: 'lignes', point: 'points' }
const GROUPES = {
  raster: 'Relief (à partir d\'un MNT)', ligne: 'Réseau (lignes)', point: 'Comptages (points)',
  cible: 'Accessibilité (distances)', matrice: 'À partir de la matrice',
}
const nombre = (x, d = 1) => (x == null ? '–' : Number(x).toLocaleString('fr-FR', { maximumFractionDigits: d }))
const enCode = (texte) => texte.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
  .replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '').slice(0, 50)

// Page Données : les couches géographiques utilisées, à afficher sur la carte, et en bas de la colonne de gauche
// de quoi récupérer les données (tout, ou une sélection) et calculer ses propres colonnes.
export default function Donnees({ jeux, jeuId, chargerJeux, dimensions }) {
  const [communes, setCommunes] = useState(null)
  const [criteres, setCriteres] = useState([])
  const [lignes, setLignes] = useState([])
  const [critereVu, setCritereVu] = useState(null)
  const [message, setMessage] = useState(null)
  const [occupe, setOccupe] = useState(false)

  useEffect(() => { api.communes().then(setCommunes) }, [])

  async function chargerMatrice() {
    if (!jeuId) return
    const [c, m] = await Promise.all([api.criteres(jeuId), api.matrice(jeuId)])
    setCriteres(c); setLignes(m)
  }
  useEffect(() => { chargerMatrice() }, [jeuId])

  async function action(fonction) {
    setMessage(null); setOccupe(true)
    try {
      const texte = await fonction()
      if (texte) setMessage({ type: 'ok', texte })
    } catch (e) { setMessage({ type: 'erreur', texte: e.message }) }
    finally { setOccupe(false) }
  }

  return (
    <div className="page">
      <EnTete titre="Données"
        aide="Les données utilisées par GeoAccess : affichez-les sur la carte, téléchargez-les ou calculez vos propres colonnes pour vos analyses." />
      <Message message={message} onFermer={() => setMessage(null)} />
      <OngletCouches {...{ communes, criteres, lignes, critereVu, setCritereVu, dimensions, occupe, action }}
        calculer={(demande) => action(async () => {
          const r = await api.calculerCritere(jeuId, demande)
          await chargerMatrice(); await chargerJeux()
          setCritereVu(r.critere.code)
          return `Colonne « ${r.critere.libelle} » calculée pour ${r.nb_valeurs} communes (de ${nombre(r.min, 2)} à ${nombre(r.max, 2)} ${r.critere.unite}). Elle est affichée sur la carte et ajoutée aux données téléchargées.`
            + (r.nb_manquantes ? ` ${r.nb_manquantes} commune(s) sans valeur.` : '')
        })}
        retirer={(c) => action(async () => {
          await api.supprimerCritere(jeuId, c.code); await chargerMatrice(); await chargerJeux()
          if (critereVu === c.code) setCritereVu(null)
          return `« ${c.libelle} » supprimé.`
        })} />
    </div>
  )
}

// ---------------------------------------------------------------- onglet Couches
function OngletCouches({ communes, criteres, lignes, critereVu, setCritereVu, dimensions, occupe, action, calculer, retirer }) {
  const [couches, setCouches] = useState([])
  const [operations, setOperations] = useState({})
  const [visibles, setVisibles] = useState(new Set())
  const [geojsons, setGeojsons] = useState({})       // couche id -> GeoJSON déjà chargé
  const [formulaire, setFormulaire] = useState(false)

  useEffect(() => { api.couches().then(setCouches); api.operations().then(setOperations) }, [])

  // Critères calculés par la plateforme et carte du critère choisi
  const calcules = criteres.filter((c) => c.origine)
  const info = calcules.find((c) => c.code === critereVu)
  const valeurCommune = useMemo(() => Object.fromEntries(lignes.map((l) => [l.code, l[critereVu]])), [lignes, critereVu])
  const valeursVues = info ? lignes.map((l) => l[critereVu]).filter((v) => v != null) : []
  const seuils = info ? calculerSeuils(valeursVues) : []

  async function basculer(couche) {
    const s = new Set(visibles)
    if (s.has(couche.id)) s.delete(couche.id)
    else {
      s.add(couche.id)
      if (couche.type !== 'raster' && !geojsons[couche.id]) {
        const g = await api.geojsonCouche(couche.id)
        setGeojsons((x) => ({ ...x, [couche.id]: g }))
      }
    }
    setVisibles(s)
  }

  // Une couleur par valeur de l'attribut de style (ex. revêtue / carrossable / piste).
  const couleurs = (couche) => Object.fromEntries((couche.attributs?.[couche.style] ?? []).map((v, i) => [v, CATEGORIES[i % 8]]))

  const importer = (fichier) => action(async () => {
    const c = await api.importerCouche(fichier)
    setCouches(await api.couches())
    await basculer(c)
    return `Couche « ${c.nom} » importée et affichée.`
  })

  return (
    <div className="deux-zones">
      <aside className="colonne">
        <div className="bloc">
          <div className="titre-bloc">Couches <span className="compte">{couches.length}</span></div>
          {couches.map((c) => (
            <div key={c.id} className="couche">
              <label>
                <input type="checkbox" checked={visibles.has(c.id)} onChange={() => basculer(c)} />
                <span>{c.nom}</span>
              </label>
              <span className="discret">{TYPES[c.type]}{c.type !== 'raster' && ` · ${nombre(c.nb_objets, 0)}`}</span>
              {visibles.has(c.id) && c.style && (
                <div className="couche-legende">
                  {Object.entries(couleurs(c)).map(([v, col]) => <span key={v}><i style={{ background: col }} />{v}</span>)}
                </div>
              )}
            </div>
          ))}
          <BoutonImport libelle="Importer une couche" accept=".tif,.tiff,.gpkg,.geojson,.json,.zip" onFichier={importer} occupe={occupe} />
          <p className="aide">MNT en GeoTIFF, ou points et lignes en GeoJSON, GeoPackage ou Shapefile zippé.</p>
        </div>
        <div className="bloc">
          <div className="titre-bloc">Récupérer les données</div>
          <p className="aide">Toutes les valeurs par commune (indice, critères, indicateurs HCP…), pour vos propres analyses.</p>
          <RecupererDonnees communes={communes} couches={couches} visibles={visibles} calcules={calcules.length} />
          <div className="titre-bloc secondaire">Vos colonnes calculées <span className="compte">{calcules.length}</span></div>
          {calcules.length > 0 && (
            <ul className="liste-criteres">{calcules.map((c) => (
              <li key={c.code} className={c.code === critereVu ? 'actif' : ''} onClick={() => setCritereVu(c.code === critereVu ? null : c.code)}>
                <span>{c.libelle} {c.unite && <span className="discret">({c.unite})</span>}
                  <span className="nom-colonne" title={c.origine}>{c.origine}</span></span>
                <button className="fermer" title="Supprimer cette colonne" onClick={(e) => { e.stopPropagation(); retirer(c) }}>×</button>
              </li>
            ))}</ul>
          )}
          {formulaire
            ? <Calcul {...{ operations, couches, criteres, dimensions, occupe }} simple onCalculer={calculer} onAnnuler={() => setFormulaire(false)} />
            : <button onClick={() => setFormulaire(true)}>+ Calculer une colonne à partir des couches</button>}
          {!formulaire && <p className="aide">Par exemple le nombre de services ou la distance des villages à l'école dans chaque commune. Cliquez sur une colonne pour la voir sur la carte.</p>}
        </div>
      </aside>
      <section className="zone-carte">
        {occupe && <div className="chargement">Calcul en cours…</div>}
        <FondCarte cadrage={communes}>
          {couches.filter((c) => c.type === 'raster' && visibles.has(c.id)).map((c) => (
            <ImageOverlay key={c.id} url={api.lienImage(c.id)} bounds={c.emprise} opacity={0.85} />
          ))}
          {communes && (info
            ? <GeoJSON key={`critere-${critereVu}-${lignes.length}`} data={communes}
                style={(f) => {
                  const v = valeurCommune[f.properties.code]
                  return { fillColor: couleur(v, seuils), fillOpacity: v == null ? 0.35 : 0.8, color: '#ffffff', weight: 0.8 }
                }}
                onEachFeature={(f, l) => l.bindTooltip(() => {
                  const v = valeurCommune[f.properties.code]
                  return `<b>${f.properties.nom_fr}</b><br>${v == null ? 'pas de valeur' : `${nombre(v, 2)} ${info.unite ?? ''}`}`
                }, { sticky: true })} />
            : <GeoJSON key="contours" data={communes} style={{ fillOpacity: 0, color: '#475569', weight: 0.7 }}
                onEachFeature={(f, l) => l.bindTooltip(f.properties.nom_fr, { sticky: true })} />)}
          {couches.filter((c) => c.type === 'ligne' && visibles.has(c.id) && geojsons[c.id]).map((c) => {
            const col = couleurs(c)
            return <GeoJSON key={c.id} data={geojsons[c.id]} interactive={false}
              style={(f) => ({ color: col[f.properties.valeur] ?? '#334155', weight: 1.2, opacity: 0.8 })} />
          })}
          {couches.filter((c) => c.type === 'point' && visibles.has(c.id) && geojsons[c.id]).map((c) => {
            const col = couleurs(c)
            return geojsons[c.id].features.map((f, i) => (
              <CircleMarker key={`${c.id}-${i}`} center={[f.geometry.coordinates[1], f.geometry.coordinates[0]]} radius={3}
                pathOptions={{ color: '#ffffff', weight: 0.6, fillColor: col[f.properties.valeur] ?? '#334155', fillOpacity: 0.95 }}>
                <Tooltip>{f.properties.nom || 'sans nom'} · {f.properties.valeur}</Tooltip>
              </CircleMarker>
            ))
          })}
        </FondCarte>
        {info && valeursVues.length > 0 && (
          <div className="legende-flottante">
            <Legende seuils={seuils} titre={`${info.libelle}${info.unite ? ` (${info.unite})` : ''}`}
              min={Math.min(...valeursVues)} max={Math.max(...valeursVues)} sansDonnee="pas de valeur" />
          </div>
        )}
      </section>
    </div>
  )
}

// Téléchargement : tout en un clic, ou une sélection (zone, colonnes, couches cochées sur la carte).
function RecupererDonnees({ communes, couches, visibles, calcules }) {
  const [catalogue, setCatalogue] = useState([])
  const [ouvert, setOuvert] = useState(false)
  const [typeZone, setTypeZone] = useState('')
  const [code, setCode] = useState('')
  const [colonnes, setColonnes] = useState([])
  const [format, setFormat] = useState('gpkg')
  const [etat, setEtat] = useState(null)
  const [erreur, setErreur] = useState(null)

  useEffect(() => {
    fetch('/api/donnees/catalogue').then((r) => r.json()).then((c) => {
      setCatalogue(c)
      setColonnes((l) => (l.length ? l : c.slice(0, 2).flatMap((g) => g.colonnes.map((x) => x.code))))
    })
  }, [calcules])

  const toutes = catalogue.flatMap((g) => g.colonnes.map((c) => c.code))
  const provinces = useMemo(() => [...new Map((communes?.features ?? []).map((f) => [f.properties.code.split('.')[1], f.properties.province])).entries()]
    .sort((a, b) => a[1].localeCompare(b[1], 'fr')), [communes])
  const listeCommunes = useMemo(() => (communes?.features ?? []).map((f) => f.properties).sort((a, b) => a.nom_fr.localeCompare(b.nom_fr, 'fr')), [communes])
  const coche = (c) => colonnes.includes(c)
  const basculer = (codes, oui) => setColonnes((l) => (oui ? [...l, ...codes.filter((c) => !l.includes(c))] : l.filter((c) => !codes.includes(c))))
  const cochees = ['communes', ...couches.filter((c) => visibles.has(c.id)).map((c) => `couche_${c.id}`)]

  async function telecharger(url, quoi) {
    setErreur(null); setEtat(quoi)
    try {
      const r = await fetch(url)
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `Erreur ${r.status}`)
      const nom = /filename=([^;]+)/.exec(r.headers.get('Content-Disposition') ?? '')?.[1] ?? 'geoaccess'
      const a = document.createElement('a')
      a.href = URL.createObjectURL(await r.blob()); a.download = nom; a.click()
      setTimeout(() => URL.revokeObjectURL(a.href), 1000)
    } catch (e) { setErreur(e.message) } finally { setEtat(null) }
  }
  const params = (extra) => new URLSearchParams({ zone: code ? typeZone : '', code, colonnes: colonnes.join(','), ...extra })

  return (
    <>
      <button className="principal" disabled={!toutes.length || etat}
        onClick={() => telecharger(`/api/donnees/tableau?${new URLSearchParams({ colonnes: toutes.join(','), format: 'xlsx' })}`, 'tout')}>
        {etat === 'tout' ? 'Préparation…' : 'Tout télécharger (Excel)'}
      </button>
      <button onClick={() => setOuvert(!ouvert)}>{ouvert ? 'Fermer la sélection' : 'Choisir les données…'}</button>
      {ouvert && (
        <div className="selection-donnees">
          <label className="champ">Zone
            <select value={typeZone} onChange={(e) => { setTypeZone(e.target.value); setCode('') }}>
              <option value="">Toute la région</option>
              <option value="province">Une province</option>
              <option value="commune">Une commune</option>
            </select>
          </label>
          {typeZone === 'province' && (
            <select value={code} onChange={(e) => setCode(e.target.value)}>
              <option value="">choisir…</option>
              {provinces.map(([c, nom]) => <option key={c} value={c}>{nom}</option>)}
            </select>
          )}
          {typeZone === 'commune' && (
            <select value={code} onChange={(e) => setCode(e.target.value)}>
              <option value="">choisir…</option>
              {listeCommunes.map((c) => <option key={c.code} value={c.code}>{c.nom_fr} ({c.province})</option>)}
            </select>
          )}
          <div className="champ">Colonnes</div>
          {catalogue.filter((g) => g.colonnes.length).map((g) => {
            const codes = g.colonnes.map((c) => c.code)
            const nb = codes.filter(coche).length
            return (
              <details key={g.groupe} className="groupe-colonnes">
                <summary>
                  <input type="checkbox" checked={nb === codes.length} ref={(el) => { if (el) el.indeterminate = nb > 0 && nb < codes.length }}
                    onClick={(e) => e.stopPropagation()} onChange={(e) => basculer(codes, e.target.checked)} />
                  {g.groupe} <span className="discret">{nb}/{codes.length}</span>
                </summary>
                {g.colonnes.map((c) => (
                  <label key={c.code} className="colonne-choix">
                    <input type="checkbox" checked={coche(c.code)} onChange={(e) => basculer([c.code], e.target.checked)} />
                    <span>{c.libelle}{c.unite && <span className="discret"> ({c.unite})</span>}</span>
                  </label>
                ))}
              </details>
            )
          })}
          <button className="principal" disabled={!colonnes.length || (typeZone && !code) || etat}
            onClick={() => telecharger(`/api/donnees/tableau?${params({ format: 'xlsx' })}`, 'tableau')}>
            {etat === 'tableau' ? 'Préparation…' : `Télécharger le tableau (${colonnes.length} colonnes)`}
          </button>
          <div className="ligne-boutons egaux">
            <select value={format} onChange={(e) => setFormat(e.target.value)}>
              <option value="gpkg">GeoPackage</option><option value="shp">Shapefile</option><option value="geojson">GeoJSON</option>
            </select>
            <button disabled={(typeZone && !code) || etat}
              onClick={() => telecharger(`/api/donnees/couches?${params({ format, elements: cochees.join(',') })}`, 'couches')}>
              {etat === 'couches' ? 'Préparation…' : 'Couches (.zip)'}
            </button>
          </div>
          <p className="aide">Le .zip contient les communes avec les colonnes choisies et les couches cochées sur la carte, découpées sur la zone.</p>
        </div>
      )}
      {erreur && <p className="aide">⚠ {erreur}</p>}
    </>
  )
}

// Formulaire « Nouveau critère » : choisir un calcul, sa couche et ses réglages.
function Calcul({ operations, couches, criteres, dimensions, occupe, onCalculer, onAnnuler, simple = false }) {
  const [operation, setOperation] = useState('part_pente_forte')
  const [coucheId, setCoucheId] = useState('')
  const [parametres, setParametres] = useState({})
  const [libelle, setLibelle] = useState('')
  const [dimension, setDimension] = useState('')
  const [sens, setSens] = useState(1)

  const op = operations[operation]
  const compatibles = (type) => couches.filter((c) => (type === 'cible' ? c.type !== 'raster' : c.type === type))

  // Nouveau calcul : valeurs par défaut (première couche compatible, réglages par défaut).
  useEffect(() => {
    if (!op) return
    setCoucheId(compatibles(op.type)[0]?.id ?? '')
    setParametres(Object.fromEntries(op.parametres.filter((p) => p.defaut != null).map((p) => [p.nom, p.defaut])))
    setLibelle(op.libelle); setDimension(op.dimension ?? ''); setSens(1)
  }, [operation, operations, couches.length])

  if (!op) return null
  const couche = couches.find((c) => c.id === Number(coucheId))
  const regler = (nom, valeur) => setParametres((p) => ({ ...p, [nom]: valeur }))

  function champ(p) {
    const v = parametres[p.nom] ?? ''
    switch (p.type) {
      case 'nombre':
        return <input type="number" step="any" value={v} onChange={(e) => regler(p.nom, e.target.value)} />
      case 'couche_point':
      case 'couche_ligne':
        if (p.nom === 'reseau' && couche?.type === 'ligne') return <span className="discret">vol d'oiseau (la cible est déjà un réseau)</span>
        return (
          <select value={v} onChange={(e) => regler(p.nom, e.target.value)}>
            <option value="">{p.requis ? 'choisir…' : 'non (vol d\'oiseau)'}</option>
            {couches.filter((c) => c.type === (p.type === 'couche_point' ? 'point' : 'ligne')).map((c) => <option key={c.id} value={c.id}>{c.nom}</option>)}
          </select>
        )
      case 'attribut':
        return (
          <select value={v} onChange={(e) => { regler(p.nom, e.target.value); regler('filtre_valeurs', []) }}>
            <option value="">tout garder</option>
            {Object.keys(couche?.attributs ?? {}).map((a) => <option key={a} value={a}>{a}</option>)}
          </select>
        )
      case 'valeurs': {
        const attribut = parametres.filtre_attribut
        if (!attribut) return null
        const choisis = new Set(v || [])
        return (
          <div className="cases">
            {(couche?.attributs?.[attribut] ?? []).map((val) => (
              <label key={val}><input type="checkbox" checked={choisis.has(val)} onChange={(e) => {
                const s = new Set(choisis); e.target.checked ? s.add(val) : s.delete(val); regler(p.nom, [...s])
              }} />{val}</label>
            ))}
          </div>
        )
      }
      case 'critere':
        return (
          <select value={v} onChange={(e) => regler(p.nom, e.target.value)}>
            <option value="">choisir…</option>
            {criteres.map((c) => <option key={c.code} value={c.code}>{c.libelle}</option>)}
          </select>
        )
      default:
        return null
    }
  }

  function envoyer(e) {
    e.preventDefault()
    onCalculer({ operation, couche_id: op.type === 'matrice' ? null : Number(coucheId) || null, parametres,
      code: enCode(libelle), libelle, dimension: dimension || null, sens: Number(sens) })
  }

  return (
    <form onSubmit={envoyer} className="formulaire">
      <label>Calcul
        <select value={operation} onChange={(e) => setOperation(e.target.value)}>
          {Object.entries(GROUPES).map(([type, nom]) => (
            <optgroup key={type} label={nom}>
              {Object.entries(operations).filter(([, o]) => o.type === type).map(([k, o]) => <option key={k} value={k}>{o.libelle}</option>)}
            </optgroup>
          ))}
        </select>
      </label>
      {op.type !== 'matrice' && (
        <label>{op.type === 'cible' ? 'Vers le plus proche de' : 'Couche'}
          <select value={coucheId} onChange={(e) => { setCoucheId(e.target.value); regler('filtre_attribut', ''); regler('filtre_valeurs', []) }}>
            {compatibles(op.type).map((c) => <option key={c.id} value={c.id}>{c.nom}</option>)}
          </select>
        </label>
      )}
      {op.parametres.map((p) => {
        const contenu = champ(p)
        return contenu && <label key={p.nom}>{p.libelle}{contenu}</label>
      })}
      <label>{simple ? 'Nom de la colonne' : 'Nom du critère'}
        <input type="text" value={libelle} onChange={(e) => setLibelle(e.target.value)} required />
      </label>
      {!simple && <div className="deux">
        <label>Thème (action proposée)
          <select value={dimension} onChange={(e) => setDimension(e.target.value)}>
            <option value="">aucun (information)</option>
            {dimensions.map((d) => <option key={d.code} value={d.code}>{d.libelle}</option>)}
          </select>
        </label>
        <label>Une valeur plus haute…
          <select value={sens} onChange={(e) => setSens(e.target.value)}>
            <option value={1}>enclave plus</option>
            <option value={-1}>enclave moins</option>
          </select>
        </label>
      </div>}
      <div className="ligne-boutons">
        <button type="button" onClick={onAnnuler}>Annuler</button>
        <button type="submit" className="principal" disabled={occupe}>{simple ? 'Calculer' : 'Calculer et ajouter'}</button>
      </div>
    </form>
  )
}
