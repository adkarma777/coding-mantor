import { BookOpen, ExternalLink, Loader2 } from 'lucide-react'
import VideoCards from './VideoCards'

const LINK_CLASS = 'flex items-center gap-1.5 text-xs px-3 py-1.5 bg-accent hover:bg-muted border border-border rounded-lg text-foreground transition-colors'

export default function ProblemResources({ problem, videos, videosLoading }) {
  return (
    <div className="mt-4 pt-4 border-t border-border">
      <p className="text-xs text-muted-foreground mb-2 uppercase tracking-wide">Resources</p>
      <div className="flex gap-2 flex-wrap">
        {problem.url && (
          <a href={problem.url} target="_blank" rel="noreferrer" className={LINK_CLASS}>
            <ExternalLink size={11} /> Problem
          </a>
        )}
        {problem.editorial_url && (
          <a href={problem.editorial_url} target="_blank" rel="noreferrer" className={LINK_CLASS}>
            <BookOpen size={11} /> Editorial
          </a>
        )}
      </div>
      {videosLoading ? (
        <div className="flex items-center gap-2 text-xs text-muted-foreground mt-2">
          <Loader2 size={12} className="animate-spin" /> Finding videos...
        </div>
      ) : videos.length > 0 ? (
        <VideoCards videos={videos} />
      ) : (
        <p className="text-xs text-muted-foreground mt-2">No curated videos found for this problem yet.</p>
      )}
    </div>
  )
}
