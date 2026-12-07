import { useEffect } from 'react'
import L from 'leaflet'
import { MapContainer, TileLayer, useMap } from 'react-leaflet'

// Recentre la carte sur les communes au premier chargement.
function Cadrer({ geojson }) {
  const map = useMap()
  useEffect(() => {
    if (!geojson) return
    map.invalidateSize()   // au cas où la taille du conteneur a changé après le premier affichage
    map.fitBounds(L.geoJSON(geojson).getBounds(), { padding: [10, 10] })
  }, [geojson, map])
  return null
}

// Fond de carte commun (OSM en gris clair) ; les couches sont passées en enfants.
export default function FondCarte({ cadrage, children }) {
  return (
    <MapContainer center={[35.2, -5.3]} zoom={8} zoomSnap={0.25} zoomDelta={0.5} preferCanvas style={{ height: '100%', width: '100%' }}>
      <TileLayer
        url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}"
        maxZoom={18}
        attribution="Tiles © Esri — Esri, HERE, Garmin, OpenStreetMap contributors" />
      {children}
      <Cadrer geojson={cadrage} />
    </MapContainer>
  )
}
