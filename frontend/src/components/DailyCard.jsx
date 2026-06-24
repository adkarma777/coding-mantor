import { useState, useEffect } from 'react'
import { Loader2, ExternalLink, Flame } from 'lucide-react'
import { fetchDailyQuestion } from '../api/client'

const diffColor = {
  Easy:   { color: '#4ade80', bg: 'rgba(74,222,128,0.08)',  border: 'rgba(74,222,128,0.2)'  },
  Medium: { color: '#facc15', bg: 'rgba(250,204,21,0.08)',  border: 'rgba(250,204,21,0.2)'  },
  Hard:   { color: '#f87171', bg: 'rgba(248,113,113,0.08)', border: 'rgba(248,113,113,0.2)' },
}

export default function DailyCard({ onLoadProblem, authReady }) {
  const [daily, setDaily] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (!authReady) return
    fetchDailyQuestion()
      .then(data => setDaily(data))
      .catch(() => setError('Could not load daily problem'))
      .finally(() => setLoading(false))
  }, [authReady])

  if (loading) return (
    <div className="flex items-center gap-2 py-3 px-1">
      <Loader2 size={12} className="animate-spin text-gray-600" />
      <span className="text-[11px] text-gray-600">Loading daily...</span>
    </div>
  )

  if (error) return (
    <p className="text-[11px] text-gray-600 py-2 px-1">{error}</p>
  )

  if (!daily) return null

  const diff = diffColor[daily.problem.difficulty] || diffColor.Medium

  return (
    <div className="rounded-2xl p-3 mb-1"
         style={{ background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.07)' }}>

      <div className="flex items-center justify-between mb-2.5">
        <div className="flex items-center gap-1.5">
          <Flame size={12} className="text-orange-400" />
          <span className="text-[10px] font-medium text-gray-500 uppercase tracking-widest">
            Today
          </span>
        </div>
        <span className="text-[10px] text-gray-600">{daily.date}</span>
      </div>

      <div className="mb-3">
        <p className="text-xs font-medium text-gray-200 leading-snug mb-1.5">
          {daily.problem.title}
        </p>
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-[10px] font-medium px-2 py-0.5 rounded-full"
                style={{ color: diff.color, background: diff.bg, border: `1px solid ${diff.border}` }}>
            {daily.problem.difficulty}
          </span>
          {daily.problem.tags.slice(0, 2).map(tag => (
            <span key={tag}
                  className="text-[10px] text-gray-600 px-2 py-0.5 rounded-full"
                  style={{ background: 'rgba(255,255,255,0.04)' }}>
              {tag}
            </span>
          ))}
        </div>
      </div>

      <div className="flex gap-2">
        <button
          onClick={() => onLoadProblem(daily)}
          className="flex-1 py-2 rounded-xl text-[11px] font-medium text-white transition-all hover:opacity-90"
          style={{ background: 'linear-gradient(135deg, #8ab4f8, #c084fc)', boxShadow: 'none' }}
          onMouseEnter={e => e.currentTarget.style.boxShadow = '0 4px 16px rgba(138,180,248,0.25)'}
          onMouseLeave={e => e.currentTarget.style.boxShadow = 'none'}
        >
          Start with mentor
        </button>

        <a href={daily.problem.url}
           target="_blank" rel="noreferrer"
           className="p-2 rounded-xl text-gray-500 hover:text-gray-300 transition-colors flex items-center justify-center"
           style={{ background: 'rgba(255,255,255,0.05)' }}>
          <ExternalLink size={13} />
        </a>
      </div>
    </div>
  )
}
