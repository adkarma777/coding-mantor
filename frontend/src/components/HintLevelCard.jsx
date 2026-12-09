import { ChevronUp } from 'lucide-react'

export const MAX_HINT_LEVEL = 3

const HINT_STYLES = {
  1: { bg: 'bg-green-900/40', border: 'border-green-700/50', text: 'text-green-400', label: 'Direction only' },
  2: { bg: 'bg-yellow-900/40', border: 'border-yellow-700/50', text: 'text-yellow-400', label: 'Approach / pseudocode' },
  3: { bg: 'bg-red-900/40', border: 'border-red-700/50', text: 'text-red-400', label: 'Partial code scaffold' },
}

// `busy`: a reply is in flight. Escalating then would race it: the reply's
// final chunk carries the level it was generated at and would overwrite the badge.
export default function HintLevelCard({ hintLevel, onEscalate, busy = false }) {
  const style = HINT_STYLES[hintLevel] || HINT_STYLES[1]
  return (
    <div className={`mt-3 px-3 py-2.5 rounded-xl border ${style.bg} ${style.border}`}>
      <div className="flex items-center justify-between mb-1">
        <p className="text-xs text-muted-foreground">Hint level</p>
        <span className={`text-xs font-medium ${style.text}`}>{hintLevel} / {MAX_HINT_LEVEL}</span>
      </div>
      <p className={`text-xs ${style.text} mb-2`}>{style.label}</p>
      {hintLevel < MAX_HINT_LEVEL ? (
        <button
          onClick={onEscalate}
          disabled={busy}
          title={busy ? 'Wait for the mentor to finish replying' : undefined}
          className="w-full flex items-center justify-center gap-1.5 text-xs py-1.5 rounded-lg border border-border text-muted-foreground hover:text-foreground hover:bg-accent transition-all disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:bg-transparent disabled:hover:text-muted-foreground"
        >
          <ChevronUp size={12} />
          {busy ? 'Mentor is replying…' : "I'm really stuck — give more"}
        </button>
      ) : (
        <p className="text-xs text-muted-foreground text-center">Max hints unlocked</p>
      )}
    </div>
  )
}
