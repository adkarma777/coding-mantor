import { useState, useEffect } from 'react'
import { ExternalLink, Play, BookOpen, Loader2,
         ChevronDown, ChevronUp, Lightbulb } from 'lucide-react'
import { fetchResources } from '../api/client'

function VideoCard({ video }) {
  return (
    <a href={video.url} target="_blank" rel="noreferrer"
       className="flex gap-2.5 group hover:bg-white/5
                  rounded-xl p-2 transition-all">
      <img src={video.thumbnail} alt={video.title}
           className="w-20 h-12 object-cover rounded-lg
                      flex-shrink-0 bg-white/5" />
      <div className="flex-1 min-w-0">
        <p className="text-[11px] text-gray-300 line-clamp-2
                      leading-tight group-hover:text-white transition-colors">
          {video.title}
        </p>
        <p className="text-[10px] mt-1"
           style={{color: 'rgba(138,180,248,0.7)'}}>
          {video.channel}
        </p>
      </div>
    </a>
  )
}

function getProblemUrl(problem, contestData) {
  const platform = contestData?.platform?.toLowerCase()
  if (platform === 'codeforces') {
    const contestId = contestData?.contest_id
    return contestId
      ? `https://codeforces.com/contest/${contestId}/problem/${problem.number}`
      : problem.url || ''
  }
  return `https://leetcode.com/problems/${problem.slug || ''}/`
}

function getEditorialUrl(problem, contestData) {
  const platform = contestData?.platform?.toLowerCase()
  if (platform === 'codeforces') {
    return problem.editorial_url || ''
  }
  return `https://leetcode.com/problems/${problem.slug || ''}/editorial/`
}

export default function ResourcesPanel({ problem, contestData }) {
  const [resources, setResources] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [solutionOpen, setSolutionOpen] = useState(true)
  const [conceptOpen, setConceptOpen] = useState(false)

  useEffect(() => {
    if (!problem || !contestData) return
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setResources(null)
    setError(null)
    setLoading(true)

    const platform = contestData.platform?.toLowerCase() === 'leetcode'
      ? 'leetcode' : 'codeforces'

    const contestIdMatch = contestData.contest?.match(/\d+/)
    const contestId = contestIdMatch ? contestIdMatch[0] : '0'

    fetchResources({
      platform,
      contest_id: contestId,
      problem_number: String(problem.number),
      problem_title: problem.title,
      problem_slug: problem.slug || problem.title.toLowerCase().replace(/\s+/g, '-'),
      contest_name: contestData.contest || '',
      tags: problem.tags || [],
    })
      .then(data => setResources(data))
      .catch(() => setError('Could not load resources'))
      .finally(() => setLoading(false))
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [problem?.number, contestData?.contest])

  if (!problem) return null

  return (
    <div className="mt-3 border-t border-white/5 pt-3">

      <p className="text-[10px] font-medium text-gray-600 uppercase
                    tracking-widest mb-3">Resources</p>

      <div className="flex gap-2 mb-3">
        <a href={getProblemUrl(problem, contestData)}
           target="_blank" rel="noreferrer"
           className="flex-1 flex items-center justify-center gap-1.5
                      py-2 rounded-xl text-[11px] text-gray-400
                      hover:text-gray-200 transition-colors"
           style={{background:'rgba(255,255,255,0.05)'}}>
          <ExternalLink size={11} />
          Problem
        </a>
        {getEditorialUrl(problem, contestData) && (
          <a href={getEditorialUrl(problem, contestData)}
             target="_blank" rel="noreferrer"
             className="flex-1 flex items-center justify-center gap-1.5
                        py-2 rounded-xl text-[11px] text-gray-400
                        hover:text-gray-200 transition-colors"
             style={{background:'rgba(255,255,255,0.05)'}}>
            <BookOpen size={11} />
            Editorial
          </a>
        )}
      </div>

      {loading && (
        <div className="flex items-center justify-center py-6 gap-2">
          <Loader2 size={14} className="animate-spin text-gray-600" />
          <span className="text-[11px] text-gray-600">Finding videos...</span>
        </div>
      )}

      {error && (
        <p className="text-[11px] text-gray-600 text-center py-3">
          {error}
        </p>
      )}

      {resources && !loading && (
        <div className="space-y-2">

          {resources.solution_videos?.length > 0 && (
            <div className="rounded-xl overflow-hidden"
                 style={{background:'rgba(255,255,255,0.03)'}}>
              <button
                onClick={() => setSolutionOpen(o => !o)}
                className="w-full flex items-center justify-between
                           px-3 py-2.5 text-[11px] font-medium text-gray-400
                           hover:text-gray-200 transition-colors">
                <span className="flex items-center gap-1.5">
                  <Play size={11} style={{color:'rgba(138,180,248,0.8)'}} />
                  Solution walkthroughs
                </span>
                {solutionOpen
                  ? <ChevronUp size={11} />
                  : <ChevronDown size={11} />}
              </button>
              {solutionOpen && (
                <div className="px-2 pb-2 space-y-1">
                  {resources.solution_videos.map((v, i) => (
                    <VideoCard key={i} video={v} />
                  ))}
                </div>
              )}
            </div>
          )}

          {resources.concept_videos?.length > 0 && (
            <div className="rounded-xl overflow-hidden"
                 style={{background:'rgba(255,255,255,0.03)'}}>
              <button
                onClick={() => setConceptOpen(o => !o)}
                className="w-full flex items-center justify-between
                           px-3 py-2.5 text-[11px] font-medium text-gray-400
                           hover:text-gray-200 transition-colors">
                <span className="flex items-center gap-1.5">
                  <Lightbulb size={11} style={{color:'rgba(192,132,252,0.8)'}} />
                  Concept explainers
                </span>
                {conceptOpen
                  ? <ChevronUp size={11} />
                  : <ChevronDown size={11} />}
              </button>
              {conceptOpen && (
                <div className="px-2 pb-2 space-y-1">
                  {resources.concept_videos.map((v, i) => (
                    <VideoCard key={i} video={v} />
                  ))}
                </div>
              )}
            </div>
          )}

          {resources.solution_videos?.length === 0 &&
           resources.concept_videos?.length === 0 && (
            <p className="text-[11px] text-gray-600 text-center py-3">
              No curated videos found for this problem yet.
            </p>
          )}

        </div>
      )}
    </div>
  )
}
