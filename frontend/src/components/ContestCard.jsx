import { Trophy, ExternalLink, Tag } from 'lucide-react'

const diffColor = {
  Easy: 'text-green-400',
  Medium: 'text-yellow-400',
  Hard: 'text-red-400',
}

export default function ContestCard({ data, onSelectProblem, selectedProblem }) {
  if (!data) return null
  return (
    <div className="bg-gray-900 border border-gray-700 rounded-xl p-4 mb-3">
      <div className="flex items-center gap-2 mb-3">
        <Trophy size={16} className="text-yellow-400" />
        <span className="font-semibold text-sm text-gray-200">{data.contest}</span>
        <span className="ml-auto text-xs text-gray-500 bg-gray-800 px-2 py-0.5 rounded-full">
          {data.platform}
        </span>
      </div>
      <div className="space-y-1.5">
        {data.problems.map((p) => (
          <button
            key={p.number}
            onClick={() => onSelectProblem(p)}
            className={`w-full text-left flex items-center gap-2 px-3 py-2 rounded-lg text-sm transition-colors
              ${selectedProblem?.number === p.number
                ? 'bg-indigo-600/30 border border-indigo-500/50'
                : 'hover:bg-gray-800 border border-transparent'}`}
          >
            <span className="text-gray-400 font-mono text-xs w-6">Q{p.number}</span>
            <span className="flex-1 text-gray-200 truncate">{p.title}</span>
            {p.difficulty && (
              <span className={`text-xs font-medium ${diffColor[p.difficulty] || 'text-gray-400'}`}>
                {p.difficulty}
              </span>
            )}
            {p.url && (
              <a href={p.url} target="_blank" rel="noreferrer"
                onClick={e => e.stopPropagation()}
                className="text-gray-500 hover:text-gray-300">
                <ExternalLink size={12} />
              </a>
            )}
          </button>
        ))}
      </div>
    </div>
  )
}
