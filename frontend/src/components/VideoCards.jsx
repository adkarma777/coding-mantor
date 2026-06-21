import { Play, ExternalLink } from 'lucide-react'

export default function VideoCards({ videos }) {
  if (!videos || videos.length === 0) return null
  return (
    <div className="mt-3">
      <p className="text-xs text-gray-500 mb-2 flex items-center gap-1">
        <Play size={12} className="text-red-500" /> Curated video solutions
      </p>
      <div className="space-y-2">
        {videos.map((v, i) => (
          <a key={i} href={v.url} target="_blank" rel="noreferrer"
            className="flex items-center gap-3 bg-gray-800 hover:bg-gray-750 border border-gray-700 rounded-lg p-2 transition-colors group">
            <img src={v.thumbnail} alt={v.title}
              className="w-20 h-12 object-cover rounded flex-shrink-0 bg-gray-700" />
            <div className="flex-1 min-w-0">
              <p className="text-xs text-gray-200 line-clamp-2 leading-tight">{v.title}</p>
              <p className="text-xs text-indigo-400 mt-0.5">{v.channel}</p>
            </div>
            <ExternalLink size={12} className="text-gray-500 group-hover:text-gray-300 flex-shrink-0" />
          </a>
        ))}
      </div>
    </div>
  )
}
