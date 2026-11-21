export default function SessionList({ sessions, currentSessionId, onSelect, hasMore, onLoadMore }) {
  return (
    <div className="mt-4">
      <p className="text-[10px] font-medium text-muted-foreground uppercase tracking-widest mb-2 px-2">Recent</p>
      <div className="space-y-0.5">
        {sessions.map(s => {
          const isActive = currentSessionId === s.session_key
          return (
            <button
              key={s.session_key}
              onClick={() => onSelect(s.session_key)}
              title={s.contest ? `${s.title} — ${s.contest}` : s.title}
              className={`nav-item w-full text-left px-3 py-2.5 text-xs truncate transition-all ${isActive ? 'active' : 'text-muted-foreground'}`}
            >
              {s.title || 'Empty session'}
            </button>
          )
        })}
        {hasMore && (
          <button
            onClick={onLoadMore}
            className="w-full text-left px-3 py-2 text-[11px] text-muted-foreground hover:text-foreground"
          >
            Load more…
          </button>
        )}
      </div>
    </div>
  )
}
