import { Trophy, ExternalLink } from 'lucide-react'

const diffColor = {
  Easy: 'text-green-500',
  Medium: 'text-yellow-500',
  Hard: 'text-red-500',
}

export default function ContestCard({ data, onSelectProblem, selectedProblem }) {
  if (!data) return null
  return (
    <div className="rounded-2xl p-4 mb-3 mt-2 bg-card border border-border">
      <div className="flex items-center gap-2 mb-3">
        <Trophy size={15} className="text-yellow-500/80" />
        <span className="font-medium text-xs text-foreground">{data.contest}</span>
        <span className="ml-auto text-[10px] text-muted-foreground px-2 py-0.5 rounded-full bg-muted">
          {data.platform}
        </span>
      </div>
      <div className="space-y-1">
        {data.problems.map((p) => (
          <button
            key={p.number}
            onClick={() => onSelectProblem(p)}
            className={`w-full text-left flex items-center gap-2 px-3 py-2.5 text-xs transition-all rounded-xl border
              ${selectedProblem?.number === p.number
                ? 'border-blue-400/30 bg-blue-500/10'
                : 'border-transparent hover:bg-accent'}`}
          >
            <span className="text-muted-foreground font-mono text-[10px] w-5">Q{p.number}</span>
            <span className="flex-1 text-foreground truncate">{p.title}</span>
            {p.difficulty && (
              <span className={`text-[10px] font-medium ${diffColor[p.difficulty] || 'text-muted-foreground'}`}>
                {p.difficulty}
              </span>
            )}
            {p.url && (
              <a href={p.url} target="_blank" rel="noreferrer"
                onClick={e => e.stopPropagation()}
                className="text-muted-foreground hover:text-foreground">
                <ExternalLink size={11} />
              </a>
            )}
          </button>
        ))}
      </div>
    </div>
  )
}
