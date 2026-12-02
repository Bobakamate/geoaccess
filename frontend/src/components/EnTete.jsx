// En-tête commun à chaque page : un titre, une phrase qui dit quoi faire ici, et les actions à droite.
export default function EnTete({ titre, aide, children }) {
  return (
    <div className="entete-page">
      <div>
        <h1>{titre}</h1>
        <p>{aide}</p>
      </div>
      {children && <div className="entete-actions">{children}</div>}
    </div>
  )
}

// Bouton qui ouvre directement le sélecteur de fichier et importe le fichier choisi.
export function BoutonImport({ libelle, accept, onFichier, occupe, principal = false }) {
  return (
    <label className={`bouton ${principal ? 'principal' : ''} ${occupe ? 'desactive' : ''}`}>
      {libelle}
      <input type="file" accept={accept} hidden disabled={occupe}
        onChange={(e) => { const f = e.target.files[0]; e.target.value = ''; if (f) onFichier(f) }} />
    </label>
  )
}

// Message en haut de page (succès ou erreur), qu'on peut fermer.
export function Message({ message, onFermer }) {
  if (!message) return null
  return (
    <div className={`message ${message.type}`}>
      <span>{message.texte}</span>
      <button className="fermer" onClick={onFermer} title="Fermer">×</button>
    </div>
  )
}
