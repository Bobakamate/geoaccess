import { useEffect, useState } from 'react'
import { api } from './api.js'
import Donnees from './pages/Donnees.jsx'
import Indice from './pages/Indice.jsx'
import Resultats from './pages/Resultats.jsx'

// Trois étapes : 1. charger les données et calculer les critères  2. calculer l'indice  3. lire les résultats.
const PAGES = { donnees: '1. Données', indice: '2. Indice', resultats: '3. Résultats' }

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
      <header className="entete">
        <div className="marque">GeoAccess <span>enclavement rural · région TTA</span></div>
        <nav>
          {Object.entries(PAGES).map(([cle, nom]) => (
            <button key={cle} className={page === cle ? 'actif' : ''} onClick={() => setPage(cle)}>{nom}</button>
          ))}
        </nav>
      </header>

      {erreur && <div className="message erreur">{erreur}</div>}

      <main>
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
  )
}
