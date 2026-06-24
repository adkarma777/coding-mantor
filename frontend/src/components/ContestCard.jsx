import { Trophy, ExternalLink } from 'lucide-react'

const diffColor = {
  Easy: 'text-green-400',
  Medium: 'text-yellow-400',
  Hard: 'text-red-400',
}

export default function ContestCard({ data, onSelectProblem, selectedProblem }) {
  if (!data) return null
  return (
    <div className="rounded-2xl p-4 mb-3 mt-2" style={{ background: 'rgba(255,255,255,0.04)' }}>
      <div className="flex items-center gap-2 mb-3">
        <Trophy size={15} className="text-yellow-500/80" />
        <span className="font-medium text-xs text-gray-300">{data.contest}</span>
        <span className="ml-auto text-[10px] text-gray-600 px-2 py-0.5 rounded-full" style={{ background: 'rgba(255,255,255,0.05)' }}>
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
                ? 'border-blue-400/20'
                : 'border-transparent hover:bg-white/4'}`}
            style={selectedProblem?.number === p.number
              ? { background: 'rgba(138,180,248,0.1)' }
              : {}}
          >
            <span className="text-gray-600 font-mono text-[10px] w-5">Q{p.number}</span>
            <span className="flex-1 text-gray-300 truncate">{p.title}</span>
            {p.difficulty && (
              <span className={`text-[10px] font-medium ${diffColor[p.difficulty] || 'text-gray-400'}`}>
                {p.difficulty}
              </span>
            )}
            {p.url && (
              <a href={p.url} target="_blank" rel="noreferrer"
                onClick={e => e.stopPropagation()}
                className="text-gray-600 hover:text-gray-300">
                <ExternalLink size={11} />
              </a>
            )}
          </button>
        ))}
      </div>
    </div>
  )
}
