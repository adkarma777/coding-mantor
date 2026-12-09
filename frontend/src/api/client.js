import axios from 'axios'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

const api = axios.create({ baseURL: API_URL })

export { API_URL }

export const setAuthToken = (token) => {
  if (token) {
    api.defaults.headers.common['Authorization'] = `Bearer ${token}`
  } else {
    delete api.defaults.headers.common['Authorization']
  }
}

// Clerk session tokens live ~60 s, so a header saved before a long streamed
// reply can be expired by the time the next call goes out. With a provider set
// (Clerk's getToken, which caches and refreshes), every request asks for a
// current token instead.
let tokenProvider = null
export const setTokenProvider = (fn) => { tokenProvider = fn }

const currentToken = async () => {
  if (!tokenProvider) return null
  try {
    return await tokenProvider()
  } catch {
    return null
  }
}

api.interceptors.request.use(async (config) => {
  const token = await currentToken()
  if (token) {
    setAuthToken(token)
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

export const lookupContest = (input) =>
  api.post('/api/contest/lookup', { input }).then(r => r.data)

export const sendMessage = (payload) =>
  api.post('/api/chat', payload).then(r => r.data)

export const sendMessageStream = async (payload, onChunk) => {
  const fresh = await currentToken()
  if (fresh) setAuthToken(fresh)
  const token = api.defaults.headers.common['Authorization']
  return fetch(`${API_URL}/api/chat/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { 'Authorization': token } : {})
    },
    body: JSON.stringify(payload)
  }).then(async response => {
    if (!response.ok) {
      let detail = `Request failed (${response.status})`
      try {
        const body = await response.json()
        if (typeof body?.detail === 'string') detail = body.detail
      } catch { /* non-JSON error body */ }
      const err = new Error(detail)
      err.status = response.status
      err.retryAfter = Number(response.headers.get('Retry-After')) || null
      throw err
    }

    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''

    // Resolves only once the whole stream has been consumed.
    const read = () => reader.read().then(({ done, value }) => {
      if (done) return
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n\n')
      buffer = lines.pop() || ''

      for (const line of lines) {
        if (line.startsWith('data: ')) {
          try {
            const data = JSON.parse(line.slice(6))
            onChunk(data)
          } catch {
            console.error('Failed to parse SSE:', line)
          }
        }
      }
      return read()
    })
    return read()
  })
}

export const getSession = (session_id) =>
  api.get(`/api/session/${session_id}`).then(r => r.data)

export const clearSession = (session_id) =>
  api.delete(`/api/session/${session_id}`).then(r => r.data)

// Returns { sessions: [...], next_cursor }. Pass next_cursor back to page.
export const listSessions = (cursor = null) =>
  api.get('/api/sessions', { params: cursor ? { cursor } : {} }).then(r => r.data)

export const escalateHintLevel = (session_id) =>
  api.post(`/api/session/${session_id}/hint-level`, {}).then(r => r.data)

// Lowering is always allowed (raising goes through escalateHintLevel).
export const resetHintLevel = (session_id) =>
  api.post(`/api/session/${session_id}/hint-level`, { level: 1 }).then(r => r.data)

export const fetchResources = (payload) =>
  api.post('/api/resources', payload).then(r => r.data)

export const fetchDailyQuestion = () =>
  api.get('/api/daily').then(r => r.data)