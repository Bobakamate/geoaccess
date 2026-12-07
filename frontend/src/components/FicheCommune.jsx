import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { COULEUR_CLASSE } from './Legende.jsx'

const nombre = (x, d = 0) => (x == null ? '–' : Number(x).toLocaleString('fr-FR', { maximumFractionDigits: d }))

// Panneau de droite : tout ce qu'il faut savoir sur une commune dans le résultat choisi.
// criteres : [{ code, libelle }] des critères du résultat ; medianes : note médiane de chaque critère.
export default function FicheCommune({ scenarioId, code, criteres, medianes, onFermer }) {
  const [fiche, setFiche] = useState(null)
  const [erreur, setErreur] = useState(null)

  useEffect(() => {
    setFiche(null)
    api.fiche(scenarioId, code).then(setFiche).catch((e) => setErreur(e.message))
  }, [scenarioId, code])

  if (erreur) return <div className="message erreur">{erreur}</div>
  if (!fiche) return <div className="fiche">Chargement…</div>

  const scores = fiche.scores_dimensions || {}
  const critiques = new Set(fiche.dimensions_critiques || [])
  // Du plus mauvais au meilleur : ce qui enclave le plus la commune vient en premier.
  const lignes = criteres.filter((c) => c.code in scores).sort((a, b) => scores[b.code] - scores[a.code])

  return (
    <div className="fiche">
      <div className="entete-rapport">
        <b>GeoAccess</b> · Rapport de commune · {new Date().toLocaleDateString('fr-FR')}
      </div>
      <div className="fiche-entete">
        <div>
          <h2>{fiche.nom_fr}</h2>
          <div className="discret">{fiche.nom_ar} · {fiche.province} · {nombre(fiche.population)} hab.</div>
        </div>
        <div className="actions-fiche">
          {fiche.score != null && (
            <button className="bouton petit-bouton" onClick={() => window.print()}>Rapport PDF</button>
          )}
          {onFermer && <button className="fermer" onClick={onFermer} aria-label="Fermer">×</button>}
        </div>
      </div>

      {fiche.score == null ? (
        <p className="discret">Commune urbaine ou absente de cette matrice : pas d'indice calculé.</p>
      ) : (
        <>
          <div className="bloc-score">
            <div><div className="discret">Indice</div><div className="grand">{nombre(fiche.score, 1)}</div></div>
            <div><div className="discret">Rang</div><div className="grand">{fiche.rang}<small>/{fiche.nb_communes}</small></div></div>
            <div><div className="discret">Classe</div><span className="classe" style={{ background: COULEUR_CLASSE[fiche.classe],
              color: ['fort', 'très fort'].includes(fiche.classe) ? '#fff' : '#3b2a00' }}>{fiche.classe}</span></div>
          </div>

          <section className="bloc-carte bloc-criteres">
            <h3>Note par critère</h3>
            <p className="aide">
              Plus le score est proche de 0, plus la situation de la commune est favorable. À l'inverse, un score proche de 100 indique une situation plus défavorable. Le trait noir représente la valeur médiane des communes. La mention “Critique” désigne les 25 % de communes les plus défavorisées pour ce critère.
            </p>
            {lignes.map((c) => {
              const val = scores[c.code]
              const med = medianes?.[c.code]
              return (
                <div key={c.code} className="barre-ligne critere">
                  <span>{c.libelle}{critiques.has(c.code) && <b className="critique"> critique</b>}</span>
                  <div className="barre repere">
                    <div style={{ width: `${val}%` }} className={critiques.has(c.code) ? 'rouge' : ''} />
                    {med != null && <i className="mediane" style={{ left: `${med}%` }} title={`médiane : ${nombre(med)}`} />}
                  </div>
                  <span className="valeur">{nombre(val)}</span>
                </div>
              )
            })}
          </section>

          <section className="bloc-carte bloc-actions">
            <h3>Actions proposées</h3>
            {fiche.propositions.length === 0
              ? <p className="discret">Aucun critère critique : la commune n'est dans les 25 % les plus enclavées pour aucun critère.</p>
              : <ol className="propositions">{fiche.propositions.map((p) => (
                  <li key={p.dimension}><b>{p.libelle}</b> : {p.action}
                    <div className="discret petit-texte">parce que : {p.criteres.join(', ').toLowerCase()}</div></li>))}</ol>}
          </section>
        </>
      )}

      <details>
        <summary>Valeurs brutes des critères ({fiche.valeurs.length})</summary>
        <table className="petit">
          <tbody>
            {fiche.valeurs.map((v) => (
              <tr key={v.code}><td>{v.libelle}</td><td className="num">{nombre(v.valeur, 2)} {v.unite}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  )
}
