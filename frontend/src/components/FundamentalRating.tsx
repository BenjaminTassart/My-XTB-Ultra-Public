import type { FundamentalsData, Rating, RatingPart } from '../contracts.ts'
import React from 'react'
import { pct } from '../format.ts'
import { InfoTip } from './UI.tsx'

const criteria = [
  ['netMargin', 'Rentabilité', 'Marge nette',
    'La marge nette indique la part du chiffre d’affaires qui reste en résultat net. Seules les sociétés avec le même périmètre de résultat sont retenues.'],
  ['revenueGrowth', 'Croissance', 'Variation du chiffre d’affaires',
    'La croissance mesure la variation du chiffre d’affaires par rapport à l’exercice précédent, dans la devise des comptes.'],
  ['liabilitiesRate', 'Endettement', 'Passifs / actif',
    'Ce ratio mesure l’endettement au sens large. Les passifs incluent les emprunts, les dettes fournisseurs et les provisions.'],
  ['operatingRate', 'Trésorerie', 'Flux d’exploitation / chiffre d’affaires',
    'Ce ratio rapporte aux ventes la trésorerie générée par l’activité avant les dépenses d’investissement.'],
]

function Explanation({ rating }: {
  rating: Rating
}) {
  return <InfoTip title="Calcul de la note fondamentale">
    <h3>Rang dans le secteur</h3>
    <p>Chaque critère compare le dernier exercice archivé à au moins {rating.minimum} autres sociétés du même secteur, pour la même année de clôture. Un émetteur compte une seule fois. L’entreprise étudiée et ses autres classes d’actions sont exclues.</p>
    <p>Chaque résultat moins favorable que celui du titre vaut un point, chaque égalité un demi-point. On divise la somme par le nombre de sociétés comparables et on multiplie par 100. Les pourcentages sont comparés à deux décimales.</p>
    <p>Par exemple, une marge supérieure à celle de 7 sociétés et identique à celle de 2 autres sur 10 donne 80/100.</p>
    <h3>Quatre critères de même poids</h3>
    <p>La note globale exige les quatre critères. Elle est la moyenne des quatre notes affichées, arrondie à l’entier le plus proche. Une note proche de zéro situe le titre en bas de son groupe. Un tiret signale une note indisponible.</p>
    <p>Un bon rang peut correspondre à une perte si les autres sociétés perdent davantage. Les mois de clôture, les normes comptables et les activités peuvent varier, en particulier dans la finance. La note décrit les comptes passés et ne prédit pas le rendement du titre.</p>
    <p className="muted">Méthode {rating.version} · La sélection d’une autre société dans le tableau ne change pas la note.</p>
  </InfoTip>
}

function Criterion({ item, part, value, median, minimum }: {
  item: string[], part: RatingPart,
  value: number | null, median: number | null,
  minimum: number
}) {
  const [, label, metric, explanation] = item
  const { score, count, beaten, tied, lower, reason } = part
  return <details>
    <summary>
      <span>{label}</span>
      <strong>{score == null ? '—' : score + '/100'}</strong>
      {score != null && <span className="rating-bar" aria-hidden="true"><i style={{ width: score + '%' }} /></span>}
    </summary>
    <div className="rating-detail">
      <strong>{metric} · {pct(value)}</strong>
      {median != null && <span> Médiane du secteur · {pct(median)}</span>}
      <p>{explanation} {lower ? 'Une valeur plus faible améliore la note.' : 'Une valeur plus élevée améliore la note.'}</p>
      {score != null
        ? <p>Sur {count} sociétés comparables, {beaten || 'aucune'} {beaten === 0 ? 'n’a' : beaten === 1 ? 'a' : 'ont'} un ratio {lower ? 'plus élevé' : 'plus faible'}.
          {tied > 0 && (tied === 1 ? ' Une société est à égalité.' : ' ' + tied + ' sociétés sont à égalité.')}</p>
        : <p>{reason === 'missing' ? 'Les comptes archivés ne permettent pas de calculer ce ratio.' :
          'Nombre de sociétés comparables insuffisant (' + count + ' sur ' + minimum + ' requises).'}</p>}
    </div>
  </details>
}

export default function FundamentalRating({ data }: {
  data: FundamentalsData
}) {
  const { rating, sector, medians, periods: [latest] } = data
  if (!rating) return null
  const { total, coverage, parts } = rating
  return <section className="fund-rating" aria-label="Note fondamentale">
    <div className="rating-heading">
      {total != null
        ? <div className="rating-ring" style={{ '--score': total + '%' } as React.CSSProperties}>
          <strong>{total}<small>/100</small></strong>
        </div>
        : <div className="rating-count"><strong>{coverage}/4</strong><small>critères</small></div>}
      <div>
        <h3>Note fondamentale</h3>
        <small>{sector || 'Secteur inconnu'} · {latest.date.slice(0, 4)}</small>
      </div>
      <Explanation rating={rating} />
    </div>
    <p className="muted">{total == null
      ? 'Note globale indisponible. Les quatre critères sont nécessaires.'
      : 'Chaque critère compte pour 25 % de la note.'}</p>
    {criteria.map(item => <Criterion key={item[0]} item={item} part={parts[item[0]]} minimum={rating.minimum}
      value={latest.ratios[item[0]]} median={medians[item[0]]} />)}
  </section>
}
