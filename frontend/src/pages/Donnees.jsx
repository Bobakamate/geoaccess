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

// Étape 1 : deux onglets. « Matrice » = une valeur par commune et par critère ; « Couches » = les données
// géographiques brutes (MNT, routes, services…) dont on peut tirer de nouveaux critères.
export default function Donnees({ jeux, jeuId, setJeuId, chargerJeux, dimensions }) {
  const [onglet, setOnglet] = useState('matrice')
  const [communes, setCommunes] = useState(null)
  const [criteres, setCriteres] = useState([])
  const [lignes, setLignes] = useState([])
  const [critereVu, setCritereVu] = useState(null)
  const [message, setMessage] = useState(null)
  const [occupe, setOccupe] = useState(false)

  useEffect(() => { api.communes().then(setCommunes) }, [])

  async function chargerMatrice(choisir) {
    if (!jeuId) return
    const [c, m] = await Promise.all([api.criteres(jeuId), api.matrice(jeuId)])
    setCriteres(c); setLignes(m)
    // par défaut : le premier critère de la liste, dans l'ordre des dimensions
    const premier = dimensions.map((d) => c.find((x) => x.role === 'critere' && x.dimension === d.code)).find(Boolean)
    setCritereVu(choisir ?? premier?.code ?? c[0]?.code ?? null)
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

  const jeu = jeux.find((j) => j.id === jeuId)

  return (
    <div className="page">
      <EnTete titre="Données"
        aide="La matrice donne, pour chaque commune, la valeur de chaque critère. Les couches géographiques servent à calculer de nouveaux critères." />
      <Message message={message} onFermer={() => setMessage(null)} />
      <div className="segments">
        <button className={onglet === 'matrice' ? 'actif' : ''} onClick={() => setOnglet('matrice')}>Matrice des critères</button>
        <button className={onglet === 'couches' ? 'actif' : ''} onClick={() => setOnglet('couches')}>Couches géographiques</button>
      </div>

      {onglet === 'matrice' ? (
        <OngletMatrice {...{ jeux, jeuId, setJeuId, communes, criteres, lignes, critereVu, setCritereVu, occupe, dimensions }}
          importer={(fichier) => action(async () => {
            const r = await api.importerMatrice(fichier)
            await chargerJeux(r.jeu_id)
            const erreurs = r.diagnostic.filter((d) => d.niveau === 'erreur').length
            return `« ${fichier.name} » importé : ${r.criteres.length} colonnes.`
              + (erreurs ? ` ${erreurs} problème(s) à vérifier (communes inconnues, valeurs manquantes…).` : '')
          })}
          retirer={(c) => action(async () => {
            await api.supprimerCritere(jeuId, c.code); await chargerMatrice(); await chargerJeux()
            return `« ${c.libelle} » retiré. Le bouton « Réinitialiser » le remet.`
          })}
          reinitialiser={() => {
            if (!window.confirm(`Remettre « ${jeu?.nom} » telle qu'importée ?\n\nLes colonnes retirées reviennent. Les critères calculés par la plateforme dans cette matrice sont effacés.`)) return
            action(async () => {
              const r = await api.reinitialiserMatrice(jeuId); await chargerMatrice(); await chargerJeux()
              return `Matrice réinitialisée : ${r.nb_colonnes} colonnes, comme à l'import.`
            })
          }}
          supprimer={() => {
            if (!window.confirm(`Supprimer la matrice « ${jeu?.nom} » ?\n\nLes résultats calculés sur cette matrice sont aussi supprimés. Les autres matrices ne changent pas.`)) return
            action(async () => { const nom = jeu?.nom; await api.supprimerMatrice(jeuId); await chargerJeux(); return `Matrice « ${nom} » supprimée.` })
          }} />
      ) : (
        <OngletCouches {...{ communes, criteres, dimensions, occupe, action }} nomMatrice={jeu?.nom}
          calculer={(demande) => action(async () => {
            const r = await api.calculerCritere(jeuId, demande)
            await chargerMatrice(r.critere.code); await chargerJeux()
            setOnglet('matrice')
            return `« ${r.critere.libelle} » ajouté à la matrice : ${r.nb_valeurs} communes, de ${nombre(r.min, 2)} à ${nombre(r.max, 2)} ${r.critere.unite}.`
              + (r.nb_manquantes ? ` ${r.nb_manquantes} commune(s) sans valeur : elles seront écartées de l'indice.` : '')
          })} />
      )}
    </div>
  )
}

// ---------------------------------------------------------------- onglet Matrice
function OngletMatrice({ jeux, jeuId, setJeuId, communes, criteres, lignes, critereVu, setCritereVu, occupe, dimensions,
  importer, retirer, reinitialiser, supprimer }) {
  const [vue, setVue] = useState('carte')
  const jeu = jeux.find((j) => j.id === jeuId)
  // Trois groupes : d'où vient la colonne, et est-ce qu'elle entre dans l'indice.
  const duFichier = criteres.filter((c) => !c.origine)
  const groupes = [
    ["Colonnes du fichier utilisées dans l'indice", duFichier.filter((c) => c.role === 'critere' && c.dimension)],
    ['Colonnes du fichier non utilisées (information, validation)', duFichier.filter((c) => !(c.role === 'critere' && c.dimension))],
    ['Critères calculés par la plateforme', criteres.filter((c) => c.origine)],
  ]

  const ligneCritere = (c) => (
    <li key={c.code} className={c.code === critereVu ? 'actif' : ''} onClick={() => setCritereVu(c.code)}>
      <span>
        {c.libelle} {c.unite && <span className="discret">({c.unite})</span>}
        {c.origine
          ? <span className="nom-colonne" title={c.origine}>{c.origine}</span>
          : c.libelle !== c.code && <span className="nom-colonne">colonne « {c.code} »</span>}
      </span>
      <button className="fermer" title="Retirer de la matrice (« Réinitialiser » le remet)" onClick={(e) => { e.stopPropagation(); retirer(c) }}>×</button>
    </li>
  )

  return (
    <div className="deux-zones">
      <aside className="colonne">
        <div className="bloc">
          <div className="titre-bloc">Matrice</div>
          <select value={jeuId ?? ''} onChange={(e) => setJeuId(Number(e.target.value))} className="large">
            {jeux.map((j) => <option key={j.id} value={j.id}>{j.nom} ({j.nb_communes} communes)</option>)}
          </select>
          {jeu && <p className="aide">Fichier d'origine : <b>{jeu.source}</b> · {jeu.nb_communes} communes · {criteres.length} colonnes</p>}
          <BoutonImport libelle="Importer une matrice" accept=".xlsx,.xls,.csv" onFichier={importer} occupe={occupe} />
          <div className="ligne-boutons egaux">
            <button onClick={reinitialiser} disabled={occupe} title="Remettre la matrice telle qu'importée">Réinitialiser</button>
            <button onClick={supprimer} disabled={occupe || jeux.length < 2} className="danger" title="Supprimer cette matrice">Supprimer</button>
          </div>
          <p className="aide">Excel ou CSV : une ligne par commune, avec une colonne <code>code_commune</code>.</p>
        </div>
        <div className="bloc remplit">
          <p className="aide">Chaque ligne est une colonne chiffrée de la matrice. Le nom affiché est un nom lisible ; en gris, le nom
            de la colonne dans le fichier. Les colonnes de texte (nom, province) servent seulement à reconnaître les communes.</p>
          {groupes.map(([titre, liste]) => liste.length > 0 && (
            <div key={titre}>
              <div className="titre-bloc secondaire">{titre} <span className="compte">{liste.length}</span></div>
              <ul className="liste-criteres">{liste.map(ligneCritere)}</ul>
            </div>
          ))}
          {criteres.length === 0 && <p className="aide">Cette matrice n'a plus de colonne : cliquez sur « Réinitialiser ».</p>}
        </div>
      </aside>
      <section className="zone-carte">
        <div className="bascule-vue">
          <button className={vue === 'carte' ? 'actif' : ''} onClick={() => setVue('carte')}>Carte</button>
          <button className={vue === 'tableau' ? 'actif' : ''} onClick={() => setVue('tableau')}>Tableau</button>
        </div>
        {vue === 'carte'
          ? <CarteCritere {...{ communes, criteres, lignes, critereVu, jeuId }} />
          : <TableauMatrice lignes={lignes} criteres={criteres} />}
      </section>
    </div>
  )
}

function CarteCritere({ communes, criteres, lignes, critereVu, jeuId }) {
  const valeurCommune = useMemo(() => Object.fromEntries(lignes.map((l) => [l.code, l[critereVu]])), [lignes, critereVu])
  const valeurs = lignes.map((l) => l[critereVu]).filter((v) => v != null)
  const seuils = critereVu ? calculerSeuils(valeurs) : []
  const info = criteres.find((c) => c.code === critereVu)
  return (
    <>
      <FondCarte cadrage={communes}>
        {communes && (
          <GeoJSON key={`${jeuId}-${critereVu}-${lignes.length}`} data={communes}
            style={(f) => {
              const v = valeurCommune[f.properties.code]
              return { fillColor: couleur(v, seuils), fillOpacity: v == null ? 0.35 : 0.85, color: '#ffffff', weight: 0.8 }
            }}
            onEachFeature={(f, couche) => couche.bindTooltip(() => {
              const v = valeurCommune[f.properties.code]
              return `<b>${f.properties.nom_fr}</b><br>${v == null ? 'pas de valeur' : `${nombre(v, 2)} ${info?.unite ?? ''}`}`
            }, { sticky: true })} />
        )}
      </FondCarte>
      {info && valeurs.length > 0 && (
        <div className="legende-flottante">
          <Legende seuils={seuils} titre={`${info.libelle}${info.unite ? ` (${info.unite})` : ''}`}
            min={Math.min(...valeurs)} max={Math.max(...valeurs)} sansDonnee="pas dans la matrice" />
        </div>
      )}
    </>
  )
}

function TableauMatrice({ lignes, criteres }) {
  return (
    <div className="contenu tableau-defilant">
      <table className="tableau compact">
        <thead>
          <tr><th>Commune</th><th>Province</th>
            {criteres.map((c) => <th key={c.code} className="num" title={c.origine ?? 'importé'}>{c.libelle}{c.unite && <div className="discret">{c.unite}</div>}</th>)}</tr>
        </thead>
        <tbody>
          {lignes.map((l) => (
            <tr key={l.code}><td><b>{l.nom_fr}</b></td><td className="discret">{l.province}</td>
              {criteres.map((c) => <td key={c.code} className="num" style={l[c.code] == null ? { background: SANS_DONNEE } : null}>{nombre(l[c.code], 2)}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

// ---------------------------------------------------------------- onglet Couches
function OngletCouches({ communes, criteres, dimensions, occupe, action, nomMatrice, calculer }) {
  const [couches, setCouches] = useState([])
  const [operations, setOperations] = useState({})
  const [visibles, setVisibles] = useState(new Set())
  const [geojsons, setGeojsons] = useState({})       // couche id -> GeoJSON déjà chargé
  const [formulaire, setFormulaire] = useState(false)

  useEffect(() => { api.couches().then(setCouches); api.operations().then(setOperations) }, [])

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
          <div className="titre-bloc">Créer un critère à partir d'une couche</div>
          <p className="aide">Le calcul donne une valeur par commune, ajoutée à la matrice « {nomMatrice} ».</p>
          {formulaire
            ? <Calcul {...{ operations, couches, criteres, dimensions, occupe }} onCalculer={calculer} onAnnuler={() => setFormulaire(false)} />
            : <button className="principal" onClick={() => setFormulaire(true)}>Nouveau critère</button>}
        </div>
      </aside>
      <section className="zone-carte">
        {occupe && <div className="chargement">Calcul en cours…</div>}
        <FondCarte cadrage={communes}>
          {couches.filter((c) => c.type === 'raster' && visibles.has(c.id)).map((c) => (
            <ImageOverlay key={c.id} url={api.lienImage(c.id)} bounds={c.emprise} opacity={0.85} />
          ))}
          {communes && <GeoJSON data={communes} style={{ fillOpacity: 0, color: '#475569', weight: 0.7 }}
            onEachFeature={(f, l) => l.bindTooltip(f.properties.nom_fr, { sticky: true })} />}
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
      </section>
    </div>
  )
}

// Formulaire « Nouveau critère » : choisir un calcul, sa couche et ses réglages.
function Calcul({ operations, couches, criteres, dimensions, occupe, onCalculer, onAnnuler }) {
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
      <label>Nom du critère
        <input type="text" value={libelle} onChange={(e) => setLibelle(e.target.value)} required />
      </label>
      <div className="deux">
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
      </div>
      <div className="ligne-boutons">
        <button type="button" onClick={onAnnuler}>Annuler</button>
        <button type="submit" className="principal" disabled={occupe}>Calculer et ajouter</button>
      </div>
    </form>
  )
}
