import { useState, useEffect } from 'react'
import { Loader2, ExternalLink, Flame } from 'lucide-react'
import { fetchDailyQuestion } from '../api/client'

const diffColor = {
  Easy:   { color: '#16a34a', bg: 'rgba(22,163,74,0.1)',   border: 'rgba(22,163,74,0.3)'   },
  Medium: { color: '#ca8a04', bg: 'rgba(202,138,4,0.1)',   border: 'rgba(202,138,4,0.3)'   },
  Hard:   { color: '#dc2626', bg: 'rgba(220,38,38,0.1)',   border: 'rgba(220,38,38,0.3)'   },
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
      <Loader2 size={12} className="animate-spin text-muted-foreground" />
      <span className="text-[11px] text-muted-foreground">Loading daily...</span>
    </div>
  )

  if (error) return (
    <p className="text-[11px] text-muted-foreground py-2 px-1">{error}</p>
  )

  if (!daily) return null

  const diff = diffColor[daily.problem.difficulty] || diffColor.Medium

  return (
    <div className="rounded-2xl p-3 mb-1 bg-card border border-border">

      <div className="flex items-center justify-between mb-2.5">
        <div className="flex items-center gap-1.5">
          <Flame size={12} className="text-orange-400" />
          <span className="text-[10px] font-medium text-muted-foreground uppercase tracking-widest">
            Today
          </span>
        </div>
        <span className="text-[10px] text-muted-foreground">{daily.date}</span>
      </div>

      <div className="mb-3">
        <p className="text-xs font-medium text-foreground leading-snug mb-1.5">
          {daily.problem.title}
        </p>
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-[10px] font-medium px-2 py-0.5 rounded-full"
                style={{ color: diff.color, background: diff.bg, border: `1px solid ${diff.border}` }}>
            {daily.problem.difficulty}
          </span>
          {daily.problem.tags.slice(0, 2).map(tag => (
            <span key={tag}
                  className="text-[10px] text-muted-foreground px-2 py-0.5 rounded-full bg-muted">
              {tag}
            </span>
          ))}
        </div>
      </div>

      <div className="flex gap-2">
        <button
          onClick={() => onLoadProblem(daily)}
          className="flex-1 py-2 rounded-xl text-[11px] font-medium text-white transition-all hover:opacity-90"
          style={{ background: 'linear-gradient(135deg, #8ab4f8, #c084fc)' }}
        >
          Start with mentor
        </button>

        <a href={daily.problem.url}
           target="_blank" rel="noreferrer"
           className="p-2 rounded-xl text-muted-foreground hover:text-foreground hover:bg-accent transition-colors flex items-center justify-center">
          <ExternalLink size={13} />
        </a>
      </div>
    </div>
  )
}
