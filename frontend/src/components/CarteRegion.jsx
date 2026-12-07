import { useMemo, useState } from 'react'
import { GeoJSON } from 'react-leaflet'
import FondCarte from './FondCarte.jsx'
import Legende, { calculerSeuils, couleur } from './Legende.jsx'
import { exporterCarte } from '../exportCarte.js'

const NOTE = '0 = accessible · 100 = très enclavé'
const TITRE = "Indice d'enclavement"
const NON_CALCULE = 'non calculé'

// Carte de l'indice : les communes de la matrice en couleur, les autres communes des mêmes provinces en gris
// (non calculé). Export PNG / SVG (même mise en page que la carte interactive) et shapefile.
export default function CarteRegion({ carte, nomRegion, onShapefile }) {
  const [erreur, setErreur] = useState(null)
  const geojson = carte.geojson
  const valeur = (p) => p.score
  const seuils = useMemo(() => calculerSeuils(geojson.features.map((f) => f.properties.score).filter((v) => v != null)), [geojson])
  const zone = nomRegion || carte.zone   // le nom donné par l'utilisateur, sinon la région trouvée

  const telecharger = (format) => exporterCarte({
    format, geojson, valeur, seuils, titre: TITRE, region: zone, note: NOTE, sansDonnee: NON_CALCULE,
    source: "Source : GeoAccess – même méthode que la référence (CRITIC, agrégation géométrique). Limites : équipe GeoAccess et OpenStreetMap.",
  }).catch(() => setErreur("L'export de la carte a échoué."))
  const shapefile = () => { setErreur(null); onShapefile().catch((e) => setErreur(e.message)) }

  return (
    <section className="carte-section">
      <h2>Carte de l'indice <span className="compte">{carte.nb_reliees} / {carte.nb_communes} communes placées</span></h2>
      <p className="aide">
        Chaque commune du fichier est placée sur la carte d'après son code ou son nom.
        {carte.nb_non_calculees > 0 && ' En gris, les communes voisines qui ne sont pas dans le fichier.'}
      </p>
      {carte.introuvables.length > 0 && (
        <p className="aide">⚠ Communes introuvables, absentes de la carte : {carte.introuvables.join(', ')}.</p>
      )}
      {geojson.features.length === 0
        ? <p className="aide">⚠ Aucune commune n'a pu être placée sur la carte : vérifiez la colonne nom_commune du fichier.</p>
        : (
          <div className="carte-region">
            <FondCarte cadrage={geojson}>
              <GeoJSON key={JSON.stringify(seuils) + geojson.features.length} data={geojson}
                style={(f) => {
                  const v = valeur(f.properties)
                  return { fillColor: couleur(v, seuils), fillOpacity: v == null ? 0.75 : 0.9, color: '#ffffff', weight: 1, opacity: 1 }
                }}
                onEachFeature={(f, couche) => {
                  const p = f.properties
                  couche.bindTooltip(`<b>${p.nom_fr}</b>${p.province ? ` · ${p.province}` : ''}<br>`
                    + (p.score == null ? NON_CALCULE : `${p.score.toFixed(1)} / 100 · rang ${p.rang} · ${p.classe}`), { sticky: true })
                }} />
            </FondCarte>
            <div className="legende-flottante" style={{ left: 'auto', bottom: 'auto', top: 12, right: 12, width: 230 }}>
              <Legende seuils={seuils} titre={TITRE} note={NOTE} classes sansDonnee={NON_CALCULE} />
              <div style={{ display: 'flex', gap: 8, marginTop: 10 }}>
                <button className="bouton petit-bouton" onClick={() => telecharger('png')}>Télécharger la carte (PNG)</button>
                <button className="bouton petit-bouton" onClick={() => telecharger('svg')}>SVG</button>
              </div>
              <button className="bouton petit-bouton" style={{ width: '100%', marginTop: 8 }} onClick={shapefile}>
                Exporter en shapefile (.zip)
              </button>
            </div>
          </div>
        )}
      {erreur && <p className="aide">⚠ {erreur}</p>}
    </section>
  )
}
