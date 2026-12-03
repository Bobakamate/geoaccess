import { useEffect, useState } from 'react'
import { api } from './api.js'
import Donnees from './pages/Donnees.jsx'
import Indice from './pages/Indice.jsx'
import Resultats from './pages/Resultats.jsx'
import TableauDeBord from './pages/TableauDeBord.jsx'
import Icone from './components/Icones.jsx'

// Menu : tableau de bord (accueil), carte interactive, analyses (calcul de l'indice) et données.
const PAGES = {
  tableau: { nom: 'Tableau de bord', icone: 'accueil' },
  resultats: { nom: 'Carte interactive', icone: 'carte' },
  indice: { nom: 'Analyses', icone: 'analyses' },
  donnees: { nom: 'Données', icone: 'donnees' },
}

export default function App() {
  const [page, setPage] = useState('resultats')
  const [jeux, setJeux] = useState([])
  const [jeuId, setJeuId] = useState(null)          // matrice de travail, partagée par Données et Indice
  const [scenarios, setScenarios] = useState([])
  const [scenarioId, setScenarioId] = useState(null)
  const [dimensions, setDimensions] = useState([])
  const [erreur, setErreur] = useState(null)

  async function chargerJeux(choisir) {
    const liste = await api.jeux()
    setJeux(liste)
    setJeuId((actuel) => choisir ?? (liste.some((j) => j.id === actuel) ? actuel : liste[0]?.id ?? null))
  }

  async function chargerScenarios(choisir) {
    const liste = await api.scenarios()
    setScenarios(liste)
    setScenarioId((actuel) => choisir ?? (liste.some((s) => s.id === actuel) ? actuel
      : (liste.find((s) => s.reference) ?? liste[0])?.id ?? null))
  }

  useEffect(() => {
    Promise.all([chargerJeux(), chargerScenarios(), api.dimensions().then(setDimensions)])
      .catch((e) => setErreur(`Impossible de joindre le backend : ${e.message}`))
  }, [])

    return (
    <div className="app">
      <aside className="barre-laterale">
        <div className="logo-bloc">
          <img src="/logo.svg" alt="" />
          <div className="logo-nom">GeoAccess</div>
        </div>
        <nav className="menu">
          {Object.entries(PAGES).map(([cle, { nom, icone }]) => (
            <button key={cle} className={page === cle ? 'actif' : ''} onClick={() => setPage(cle)}>
              <Icone nom={icone} />
              {nom}
            </button>
          ))}
        </nav>
        <div className="pied-lateral">
          <b>Tanger-Tétouan-Al Hoceïma</b>
          <span>Mesurer l'enclavement pour mieux investir.</span>
        </div>
      </aside>

      <div className="zone-principale">
        {erreur && <div className="message erreur">{erreur}</div>}
        <main>
          {page === 'tableau' && (
            <div className="message">{page === 'tableau' && scenarioId && (
            <TableauDeBord scenarioId={scenarioId} onOuvrirCarte={() => setPage('resultats')} />
          )}</div>
          )}
          {page === 'donnees' && (
            <Donnees jeux={jeux} jeuId={jeuId} setJeuId={setJeuId} chargerJeux={chargerJeux} dimensions={dimensions} />
          )}
          {page === 'indice' && (
            <Indice jeux={jeux} jeuId={jeuId} setJeuId={setJeuId} dimensions={dimensions}
              onCalcule={async (id) => { await chargerScenarios(id); setPage('resultats') }} />
          )}
          {page === 'resultats' && scenarioId && (
            <Resultats scenarios={scenarios} scenarioId={scenarioId} setScenarioId={setScenarioId} dimensions={dimensions} />
          )}
        </main>
      </div>
    </div>
  )
}
