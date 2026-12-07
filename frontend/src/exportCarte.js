// Export de la carte d'enclavement avec une mise en page : titre, carte, légende, échelle, flèche du nord, source.
// Le dessin est généré directement à partir des communes (SVG), sans capture d'écran : rendu net et fiable.
import { COULEURS, SANS_DONNEE, LIBELLE_SANS_DONNEE, LIBELLES, couleur } from './components/Legende.jsx'
const L = 1600, H = 1130                       // dimensions de la page (format paysage, ratio A4)
const ZONE = { x: 40, y: 150, l: 1120, h: 880 } // zone de la carte
const police = "'Segoe UI', Arial, sans-serif"
const esc = (t) => String(t).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
const arrondi = (x) => (Math.abs(x) >= 10 ? Math.round(x) : Math.round(x * 10) / 10).toLocaleString('fr-FR')

function anneaux(geom) {   // liste de contours [[lon, lat], ...] d'une géométrie Polygon / MultiPolygon
  if (!geom) return []
  if (geom.type === 'Polygon') return geom.coordinates
  if (geom.type === 'MultiPolygon') return geom.coordinates.flat()
  return []
}

export function construireSVG({ geojson, valeur, seuils, titre, region = 'Région Tanger-Tétouan-Al Hoceïma', note,
  sansDonnee = LIBELLE_SANS_DONNEE,
  source = "Source : GeoAccess – indice d'enclavement rural (méthode CRITIC, agrégation géométrique)." }) {
  const contours = geojson.features.map((f) => ({ f, c: anneaux(f.geometry) }))
  const pts = contours.flatMap(({ c }) => c.flat())
  const lons = pts.map((p) => p[0]), lats = pts.map((p) => p[1])
  const [x0, x1, y0, y1] = [Math.min(...lons), Math.max(...lons), Math.min(...lats), Math.max(...lats)]
  const k = Math.cos(((y0 + y1) / 2) * Math.PI / 180)          // corrige la déformation en longitude
  const echelle = Math.min((ZONE.l - 20) / ((x1 - x0) * k), (ZONE.h - 20) / (y1 - y0))   // pixels par degré de latitude
  const ox = ZONE.x + (ZONE.l - (x1 - x0) * k * echelle) / 2
  const oy = ZONE.y + (ZONE.h - (y1 - y0) * echelle) / 2
  const proj = ([lon, lat]) => [ox + (lon - x0) * k * echelle, oy + (y1 - lat) * echelle]

  const chemins = contours.map(({ f, c }) => {
    const d = c.map((anneau) => 'M' + anneau.map((p) => proj(p).map((v) => v.toFixed(1)).join(' ')).join('L') + 'Z').join('')
    return `<path d="${d}" fill="${couleur(valeur(f.properties), seuils)}" fill-rule="evenodd" stroke="#ffffff" stroke-width="0.9" stroke-linejoin="round"/>`
  }).join('\n')

  const nb = geojson.features.filter((f) => valeur(f.properties) != null).length
  const bornes = [0, ...seuils, 100]
  const legende = COULEURS.map((c, i) => `
    <rect x="1220" y="${300 + i * 44}" width="34" height="26" fill="${c}" stroke="#d1d5db"/>
    <text x="1270" y="${319 + i * 44}" font-size="20" fill="#1f2937"><tspan font-weight="700">${LIBELLES[i]}</tspan><tspan fill="#6b7280" font-size="17">  ${arrondi(bornes[i])} – ${arrondi(bornes[i + 1])}</tspan></text>`).join('')

  const km = 50, pxKm = echelle / 111.32                       // barre d'échelle de 50 km
  const bx = ZONE.x + 30, by = ZONE.y + ZONE.h - 20
  const sx = ZONE.x + 50, sy = ZONE.y + 105              // flèche du nord (en haut à gauche de la carte)
  const date = new Date().toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })

  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${L}" height="${H}" viewBox="0 0 ${L} ${H}" font-family="${police}">
  <rect width="${L}" height="${H}" fill="#ffffff"/>
  <rect width="${L}" height="14" fill="#1f4d3a"/>
  <text x="40" y="70" font-size="40" font-weight="700" fill="#1f4d3a">${esc(titre)}</text>
  <text x="40" y="108" font-size="22" fill="#4b5563">${esc(region)} · ${nb} communes</text>
  <line x1="40" y1="128" x2="${L - 40}" y2="128" stroke="#e5e7eb" stroke-width="2"/>
  <rect x="${ZONE.x}" y="${ZONE.y}" width="${ZONE.l}" height="${ZONE.h}" fill="#f4f7fa" stroke="#e5e7eb"/>
  ${chemins}
  <rect x="${bx}" y="${by - 8}" width="${(km * pxKm).toFixed(1)}" height="8" fill="#1f2937"/>
  <rect x="${bx}" y="${by - 8}" width="${(km * pxKm / 2).toFixed(1)}" height="8" fill="#ffffff" stroke="#1f2937"/>
  <text x="${bx}" y="${by - 16}" font-size="15" fill="#1f2937">0</text>
  <text x="${(bx + km * pxKm).toFixed(1)}" y="${by - 16}" font-size="15" fill="#1f2937" text-anchor="end">${km} km</text>
  <text x="1220" y="255" font-size="24" font-weight="700" fill="#1f4d3a">Légende</text>
  <text x="1220" y="285" font-size="18" fill="#374151">${esc(titre)}</text>
  ${legende}
  ${sansDonnee ? `<rect x="1220" y="${300 + 5 * 44}" width="34" height="26" fill="${SANS_DONNEE}" stroke="#d1d5db"/>
  <text x="1270" y="${319 + 5 * 44}" font-size="20" fill="#1f2937">${esc(sansDonnee)}</text>` : ''}
  <text x="1220" y="${300 + (sansDonnee ? 6 : 5) * 44 + 22}" font-size="16" fill="#6b7280">${esc(note)}</text>
  <polygon points="${sx},${sy - 50} ${sx - 16},${sy} ${sx},${sy - 12} ${sx + 16},${sy}" fill="#1f2937"/>
  <text x="${sx}" y="${sy - 60}" font-size="20" font-weight="700" fill="#1f2937" text-anchor="middle">N</text>
  <line x1="40" y1="${H - 62}" x2="${L - 40}" y2="${H - 62}" stroke="#e5e7eb" stroke-width="2"/>
  <text x="40" y="${H - 34}" font-size="16" fill="#6b7280">${esc(source)}</text>
  <text x="${L - 40}" y="${H - 34}" font-size="16" fill="#6b7280" text-anchor="end">Réalisé le ${date}</text>
</svg>`
  return svg
}

function telecharger(blob, nom) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = nom
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}

// format : 'png' (image 3200 px de large) ou 'svg' (vectoriel, modifiable dans Illustrator / Inkscape / QGIS).
export async function exporterCarte({ format = 'png', ...options }) {
  const svg = construireSVG(options)
  const nom = 'carte_' + options.titre.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '')
  if (format === 'svg') return telecharger(new Blob([svg], { type: 'image/svg+xml' }), `${nom}.svg`)
  const img = new Image()
  const url = URL.createObjectURL(new Blob([svg], { type: 'image/svg+xml' }))
  await new Promise((ok, ko) => { img.onload = ok; img.onerror = () => ko(new Error("Export impossible.")); img.src = url })
  const canvas = document.createElement('canvas')
  canvas.width = L * 2; canvas.height = H * 2
  const ctx = canvas.getContext('2d')
  ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, canvas.width, canvas.height)
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
  URL.revokeObjectURL(url)
  await new Promise((ok) => canvas.toBlob((b) => { telecharger(b, `${nom}.png`); ok() }, 'image/png'))
}