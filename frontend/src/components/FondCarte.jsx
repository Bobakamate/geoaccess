import { useEffect } from 'react'
import L from 'leaflet'
import { MapContainer, TileLayer, useMap } from 'react-leaflet'

// Recentre la carte sur les communes au premier chargement.
function Cadrer({ geojson }) {
  const map = useMap()
  useEffect(() => {
    if (geojson) map.fitBounds(L.geoJSON(geojson).getBounds(), { padding: [10, 10] })
  }, [geojson])
  return null
}

// Fond de carte commun (OSM en gris clair) ; les couches sont passées en enfants.
export default function FondCarte({ cadrage, children }) {
  return (
    <MapContainer center={[35.2, -5.3]} zoom={8} preferCanvas style={{ height: '100%', width: '100%' }}>
      <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" className="fond-gris"
        attribution="© contributeurs OpenStreetMap" />
      {children}
      <Cadrer geojson={cadrage} />
    </MapContainer>
  )
}
