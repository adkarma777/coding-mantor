import { useState } from 'react'
import { Play, ExternalLink, Eye, EyeOff } from 'lucide-react'

export default function VideoCards({ videos }) {
  const [revealed, setRevealed] = useState(false)

  if (!videos || videos.length === 0) return null

  if (!revealed) {
    return (
      <div className="mt-4">
        <button
          onClick={() => setRevealed(true)}
          className="w-full flex items-center justify-center gap-2 py-2 rounded-xl text-xs
            text-muted-foreground hover:text-foreground bg-muted hover:bg-accent
            border border-border transition-all"
        >
          <Eye size={12} /> Show Solution Videos
        </button>
        <p className="text-[10px] text-yellow-600/80 dark:text-yellow-500/70 text-center mt-1.5">
          Spoiler warning: try solving it first!
        </p>
      </div>
    )
  }

  return (
    <div className="mt-4">
      <div className="flex items-center justify-between mb-2">
        <p className="text-[10px] text-muted-foreground flex items-center gap-1 uppercase tracking-widest">
          <Play size={10} className="text-red-400" /> Video solutions
        </p>
        <button
          onClick={() => setRevealed(false)}
          className="text-[10px] text-muted-foreground hover:text-foreground flex items-center gap-1 transition-colors"
        >
          <EyeOff size={10} /> Hide
        </button>
      </div>
      <div className="space-y-2">
        {videos.map((v, i) => (
          <a key={i} href={v.url} target="_blank" rel="noreferrer"
            className="flex items-center gap-3 rounded-xl p-2.5 transition-all group bg-muted hover:bg-accent"
          >
            <img src={v.thumbnail} alt={v.title}
              className="w-20 h-12 object-cover rounded-lg flex-shrink-0" />
            <div className="flex-1 min-w-0">
              <p className="text-[11px] text-foreground line-clamp-2 leading-tight">{v.title}</p>
              <p className="text-[10px] text-blue-500 dark:text-blue-400/70 mt-0.5">{v.channel}</p>
            </div>
            <ExternalLink size={11} className="text-muted-foreground group-hover:text-foreground flex-shrink-0" />
          </a>
        ))}
      </div>
    </div>
  )
}
