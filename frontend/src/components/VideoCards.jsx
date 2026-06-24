import { Play, ExternalLink } from 'lucide-react'

export default function VideoCards({ videos }) {
  if (!videos || videos.length === 0) return null
  return (
    <div className="mt-4">
      <p className="text-[10px] text-gray-600 mb-2 flex items-center gap-1 uppercase tracking-widest">
        <Play size={10} className="text-red-400" /> Video solutions
      </p>
      <div className="space-y-2">
        {videos.map((v, i) => (
          <a key={i} href={v.url} target="_blank" rel="noreferrer"
            className="flex items-center gap-3 rounded-xl p-2.5 transition-all group"
            style={{ background: 'rgba(255,255,255,0.04)' }}
            onMouseEnter={e => e.currentTarget.style.background = 'rgba(255,255,255,0.07)'}
            onMouseLeave={e => e.currentTarget.style.background = 'rgba(255,255,255,0.04)'}
          >
            <img src={v.thumbnail} alt={v.title}
              className="w-20 h-12 object-cover rounded-lg flex-shrink-0" />
            <div className="flex-1 min-w-0">
              <p className="text-[11px] text-gray-300 line-clamp-2 leading-tight">{v.title}</p>
              <p className="text-[10px] text-blue-400/70 mt-0.5">{v.channel}</p>
            </div>
            <ExternalLink size={11} className="text-gray-600 group-hover:text-gray-400 flex-shrink-0" />
          </a>
        ))}
      </div>
    </div>
  )
}
