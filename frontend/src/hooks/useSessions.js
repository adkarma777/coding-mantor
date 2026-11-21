import { useCallback, useState } from 'react'
import { listSessions } from '../api/client'

/** Paginated "Recent sessions" list. */
export function useSessions() {
  const [sessions, setSessions] = useState([])
  const [cursor, setCursor] = useState(null)

  const reload = useCallback(async () => {
    try {
      const data = await listSessions()
      setSessions(data.sessions || [])
      setCursor(data.next_cursor || null)
    } catch (e) {
      console.error('Failed to load sessions', e)
    }
  }, [])

  const loadMore = useCallback(async () => {
    if (!cursor) return
    try {
      const data = await listSessions(cursor)
      setSessions(prev => [...prev, ...(data.sessions || [])])
      setCursor(data.next_cursor || null)
    } catch (e) {
      console.error('Failed to load more sessions', e)
    }
  }, [cursor])

  const clear = useCallback(() => {
    setSessions([])
    setCursor(null)
  }, [])

  return { sessions, hasMore: Boolean(cursor), reload, loadMore, clear }
}
