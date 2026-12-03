import { useState } from 'react'

import { formatLarge, formatNumber } from '../../utils/format'
import { Card } from '../ui'
import SourceNote from './SourceNote'

export default function CompanyProfileCard({ profile }) {
  const [expanded, setExpanded] = useState(false)
  const description = profile.description ?? ''
  const long = description.length > 320

  const facts = [
    ['Sector', profile.sector],
    ['Industry', profile.industry],
    ['Exchange', profile.exchange],
    ['Country', profile.country],
    ['Market cap', profile.market_cap ? `${formatLarge(profile.market_cap)} ${profile.currency ?? ''}` : null],
    ['Employees', profile.employees ? formatNumber(profile.employees, 0) : null],
  ]

  return (
    <Card title="Company profile">
      <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
        {facts.map(([label, value]) => (
          <div key={label}>
            <dt className="text-slate-500">{label}</dt>
            <dd className="font-medium text-slate-800">{value ?? '—'}</dd>
          </div>
        ))}
      </dl>
      {description && (
        <p className="mt-4 text-sm leading-relaxed text-slate-700">
          {long && !expanded ? `${description.slice(0, 320)}…` : description}
          {long && (
            <button type="button" className="ml-1 text-indigo-600 hover:underline" onClick={() => setExpanded(!expanded)}>
              {expanded ? 'Show less' : 'Read more'}
            </button>
          )}
        </p>
      )}
      {profile.website && (
        <a href={profile.website} target="_blank" rel="noreferrer" className="mt-2 inline-block text-sm text-indigo-600 hover:underline">
          {profile.website}
        </a>
      )}
      <div className="mt-3"><SourceNote source={profile.source} /></div>
    </Card>
  )
}
