import { useEffect, useState } from 'react'
import { API_URL } from '../api/client'

/** Curated YouTube videos for the focused problem. */
export function useProblemVideos(selectedProblem, contestData, isSignedIn, getToken) {
  const [videos, setVideos] = useState([])
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!selectedProblem || !contestData) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setVideos([])
      return
    }
    let cancelled = false
    const fetchVideos = async () => {
      setLoading(true)
      try {
        const token = isSignedIn ? await getToken() : null
        const params = new URLSearchParams({
          title: selectedProblem.title,
          contest: contestData.contest || '',
        })
        const resp = await fetch(`${API_URL}/api/videos?${params}`, {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
        })
        if (resp.ok && !cancelled) {
          const data = await resp.json()
          setVideos(data.videos || [])
        }
      } catch (e) {
        console.error('Video fetch failed', e)
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    fetchVideos()
    return () => { cancelled = true }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedProblem?.number, contestData?.contest])

  return { videos, loading }
}
