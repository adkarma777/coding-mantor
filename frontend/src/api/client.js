import axios from 'axios'

const api = axios.create({ baseURL: 'http://localhost:8000' })

export const setAuthToken = (token) => {
  if (token) {
    api.defaults.headers.common['Authorization'] = `Bearer ${token}`
  } else {
    delete api.defaults.headers.common['Authorization']
  }
}

export const lookupContest = (input) =>
  api.post('/api/contest/lookup', { input }).then(r => r.data)

export const sendMessage = (payload) =>
  api.post('/api/chat', payload).then(r => r.data)

export const sendMessageStream = (payload, onChunk) => {
  const token = api.defaults.headers.common['Authorization']
  return fetch('http://localhost:8000/api/chat/stream', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { 'Authorization': token } : {})
    },
    body: JSON.stringify(payload)
  }).then(response => {
    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''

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
          } catch (e) {
            console.error('Failed to parse SSE:', line)
          }
        }
      }
      read()
    })
    read()
  })
}

export const getSession = (session_id) =>
  api.get(`/api/session/${session_id}`).then(r => r.data)

export const clearSession = (session_id) =>
  api.delete(`/api/session/${session_id}`).then(r => r.data)

export const listSessions = () =>
  api.get('/api/sessions').then(r => r.data)