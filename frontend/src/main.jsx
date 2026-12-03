import React from 'react'
import ReactDOM from 'react-dom/client'
import 'leaflet/dist/leaflet.css'
import '@fontsource-variable/inter'
import '@fontsource-variable/montserrat'
import './style.css'
import './theme.css'   // en dernier : le thème a priorité sur l'ancien style
import App from './App.jsx'

ReactDOM.createRoot(document.getElementById('root')).render(<App />)