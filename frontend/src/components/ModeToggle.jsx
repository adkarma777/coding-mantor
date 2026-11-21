export default function ModeToggle({ mode, onChange }) {
  return (
    <div className="mb-4">
      <p className="text-[10px] font-medium text-muted-foreground uppercase tracking-widest mb-2 px-2">Mode</p>
      <div className="flex rounded-xl overflow-hidden bg-muted">
        <button
          onClick={() => onChange('socratic')}
          className={`flex-1 py-2 text-xs font-medium transition-all ${mode === 'socratic' ? 'text-white rounded-xl' : 'text-muted-foreground hover:text-foreground'}`}
          style={mode === 'socratic' ? { background: 'linear-gradient(135deg,#8ab4f8,#c084fc)' } : {}}
        >
          🧠 Mentor
        </button>
        <button
          onClick={() => onChange('explain')}
          className={`flex-1 py-2 text-xs font-medium transition-all ${mode === 'explain' ? 'text-white rounded-xl' : 'text-muted-foreground hover:text-foreground'}`}
          style={mode === 'explain' ? { background: 'linear-gradient(135deg,#fbbf24,#f59e0b)' } : {}}
        >
          💬 Explain
        </button>
      </div>
      {mode === 'explain' && (
        <p className="text-[10px] text-amber-400/80 mt-1.5 px-1">Direct explanations — concepts and code allowed</p>
      )}
      {mode === 'socratic' && (
        <p className="text-[10px] text-blue-400/80 mt-1.5 px-1">Guides you to the answer — no spoilers</p>
      )}
    </div>
  )
}
