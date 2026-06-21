import { useState, useRef, useEffect } from 'react'
import { Toaster, toast } from 'react-hot-toast'
import { Send, Search, Trash2, Bot, Loader2 } from 'lucide-react'
import MessageBubble from './components/MessageBubble'
import ContestCard from './components/ContestCard'
import { sendMessage, sendMessageStream, lookupContest, clearSession, setAuthToken, getSession, listSessions } from './api/client'
import { SignedIn, SignedOut, SignInButton, UserButton } from '@clerk/clerk-react'
import { useAuthContext } from './auth/AuthProvider'

const WELCOME = {
  role: 'assistant',
  content: `Hey! I am your AI coding assistant.\n\nTell me which contest you just finished and which problem got you — I will give you the full solution and explain it.\n\nTry: **"LC 435 Q3"**`
}

export default function App() {
  const [messages, setMessages] = useState([WELCOME])
  const [input, setInput] = useState('')
  const [contestInput, setContestInput] = useState('')
  const [contestData, setContestData] = useState(null)
  const [selectedProblem, setSelectedProblem] = useState(null)
  const [loading, setLoading] = useState(false)
  const [contestLoading, setContestLoading] = useState(false)
  const [currentSessionId, setCurrentSessionId] = useState('session_' + Math.random().toString(36).slice(2, 9))
  const [sessionsList, setSessionsList] = useState([])
  const bottomRef = useRef(null)
  
  const { isSignedIn, getToken, isLoaded } = useAuthContext()

  const loadSessions = async () => {
    try {
      const data = await listSessions()
      setSessionsList(data)
    } catch (e) {
      console.error('Failed to load sessions', e)
    }
  }

  useEffect(() => {
    if (isSignedIn) {
      getToken().then(token => {
        setAuthToken(token)
        loadSessions()
      })
    } else {
      setAuthToken(null)
      setSessionsList([])
    }
  }, [isSignedIn, getToken])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  const handleContestLookup = async () => {
    if (!contestInput.trim()) return
    setContestLoading(true)
    
    if (isSignedIn) {
      const token = await getToken()
      setAuthToken(token)
    }

    try {
      const data = await lookupContest(contestInput)
      setContestData(data)
      toast.success('Loaded: ' + data.contest)
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Contest not found')
    } finally {
      setContestLoading(false)
    }
  }

  const handleSend = async () => {
    const text = input.trim()
    if (!text || loading) return
    
    // Refresh token before sending
    if (isSignedIn) {
      const token = await getToken()
      setAuthToken(token)
    }

    const userMsg = { role: 'user', content: text }
    setMessages(prev => [...prev, userMsg])
    setInput('')
    setLoading(true)

    let isFirstChunk = true

    try {
      await sendMessageStream({
        session_id: currentSessionId,
        message: text,
        contest_input: contestInput || undefined,
        problem_number: selectedProblem?.number || undefined,
      }, (chunkData) => {
        if (isFirstChunk) {
          setLoading(false)
          isFirstChunk = false
          setMessages(prev => [...prev, { 
            role: 'assistant', 
            content: chunkData.chunk || '', 
            model: chunkData.model 
          }])
        } else {
          setMessages(prev => {
            const newMsgs = [...prev]
            const last = newMsgs[newMsgs.length - 1]
            newMsgs[newMsgs.length - 1] = {
              ...last,
              content: last.content + (chunkData.chunk || ''),
              model: chunkData.model || last.model,
              videos: chunkData.videos || last.videos
            }
            return newMsgs
          })
        }
      })
      loadSessions() // Refresh sidebar
    } catch (e) {
      setLoading(false)
      toast.error('Failed to get response. Is the backend running?')
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: 'Backend not reachable. Run uvicorn main:app --reload in /backend.',
      }])
    } finally {
      setLoading(false)
    }
  }

  const handleClear = async () => {
    await clearSession(currentSessionId).catch(() => {})
    const newSession = 'session_' + Math.random().toString(36).slice(2, 9)
    setCurrentSessionId(newSession)
    setMessages([WELCOME])
    setContestData(null)
    setSelectedProblem(null)
    setContestInput('')
    loadSessions()
    toast('Session cleared')
  }

  const handleSelectSession = async (sessionKey) => {
    setCurrentSessionId(sessionKey)
    setLoading(true)
    try {
      const data = await getSession(sessionKey)
      setMessages(data.conversation?.length ? data.conversation : [WELCOME])
      setContestData(data.contest_data || null)
      setSelectedProblem(null)
      setContestInput(data.contest_data?.contest || '')
    } catch (e) {
      toast.error('Failed to load session')
    } finally {
      setLoading(false)
    }
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  return (
    <div className="flex h-screen bg-gray-950 text-gray-100 overflow-hidden">

      <SignedOut>
        <div className="flex h-screen w-full items-center justify-center bg-gray-950">
          <div className="text-center space-y-6 max-w-md w-full bg-gray-900 p-8 rounded-2xl border border-gray-800 shadow-2xl">
            <div className="mx-auto w-16 h-16 bg-indigo-900/50 rounded-full flex items-center justify-center mb-4">
              <Bot size={32} className="text-indigo-400" />
            </div>
            <h1 className="text-3xl font-bold text-gray-100">Coding Mentor Bot</h1>
            <p className="text-gray-400">Sign in to sync your sessions and get personalized Socratic help with your competitive programming problems.</p>
            {isLoaded ? (
              <SignInButton mode="modal">
                <button className="w-full py-3 px-4 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl font-medium transition-colors shadow-lg shadow-indigo-900/20">
                  Sign In to Continue
                </button>
              </SignInButton>
            ) : (
              <div className="flex justify-center p-4">
                <Loader2 className="animate-spin text-indigo-500" />
              </div>
            )}
          </div>
        </div>
      </SignedOut>

      <SignedIn>
        <div className="flex h-screen bg-gray-950 text-gray-100 overflow-hidden w-full">
          <aside className="w-72 border-r border-gray-800 flex flex-col bg-gray-900 flex-shrink-0">
            <div className="p-4 border-b border-gray-800">
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center gap-2">
                  <Bot size={20} className="text-indigo-400" />
                  <span className="font-semibold text-gray-100">Coding Mentor</span>
                </div>
                <UserButton afterSignOutUrl="/" appearance={{ elements: { userButtonAvatarBox: "w-8 h-8 rounded-full border border-gray-700" } }} />
              </div>
          <p className="text-xs text-gray-500 mb-2 uppercase tracking-wide">Contest</p>
          <div className="flex gap-2 mb-3">
            <input
              value={contestInput}
              onChange={e => setContestInput(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && handleContestLookup()}
              placeholder="LC 435 or CF 950"
              className="flex-1 bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm placeholder-gray-500 focus:outline-none focus:border-indigo-500 transition-colors"
            />
            <button onClick={handleContestLookup} disabled={contestLoading}
              className="p-2 bg-indigo-600 hover:bg-indigo-700 rounded-lg transition-colors disabled:opacity-50">
              {contestLoading ? <Loader2 size={14} className="animate-spin" /> : <Search size={14} />}
            </button>
          </div>
            <ContestCard data={contestData} selectedProblem={selectedProblem}
              onSelectProblem={p => {
                setSelectedProblem(p)
                toast.success('Focusing on Q' + p.number + ': ' + p.title)
              }} />
            
            <div className="flex-1 overflow-y-auto mt-6 pt-4 border-t border-gray-800 scrollbar-hide">
              <p className="text-xs text-gray-500 mb-2 uppercase tracking-wide">Recent Sessions</p>
              <div className="space-y-1">
                {sessionsList.map(s => {
                  const title = s.messages?.length > 1 ? s.messages[1].content.slice(0, 30) + '...' : 'Empty Session'
                  const isActive = currentSessionId === s.session_key
                  return (
                    <button 
                      key={s.session_key}
                      onClick={() => handleSelectSession(s.session_key)}
                      className={`w-full text-left px-3 py-2 text-sm rounded-lg truncate transition-colors ${isActive ? 'bg-indigo-900/50 text-indigo-300' : 'text-gray-400 hover:bg-gray-800 hover:text-gray-200'}`}
                    >
                      {title}
                    </button>
                  )
                })}
              </div>
            </div>
          </div>
          <div className="p-4 mt-auto border-t border-gray-800 bg-gray-900">
          {selectedProblem && (
            <div className="mb-3 px-3 py-2 bg-indigo-900/40 border border-indigo-700/50 rounded-lg">
              <p className="text-xs text-indigo-400">Focused on:</p>
              <p className="text-sm text-gray-200 truncate">Q{selectedProblem.number}: {selectedProblem.title}</p>
            </div>
          )}
          <button onClick={handleClear}
            className="flex items-center gap-2 text-sm text-gray-500 hover:text-gray-300 transition-colors">
            <Trash2 size={14} /> Clear session
          </button>
        </div>
      </aside>

      <main className="flex-1 flex flex-col overflow-hidden">
        <div className="flex-1 overflow-y-auto px-6 py-6 space-y-5 scrollbar-hide">
          {messages.map((msg, i) => (
            <MessageBubble key={i} msg={msg} />
          ))}
          {loading && (
            <div className="flex gap-3">
              <div className="w-8 h-8 rounded-full bg-gray-700 flex items-center justify-center flex-shrink-0">
                <Bot size={14} className="text-indigo-400" />
              </div>
              <div className="bg-gray-800 border border-gray-700 rounded-2xl rounded-tl-sm px-4 py-3">
                <div className="flex gap-1 items-center h-4">
                  {[0,1,2].map(i => (
                    <div key={i} className="w-1.5 h-1.5 bg-indigo-400 rounded-full animate-bounce"
                      style={{ animationDelay: i * 150 + 'ms' }} />
                  ))}
                </div>
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>
        <div className="border-t border-gray-800 p-4 bg-gray-900">
          <div className="flex gap-3 items-end">
            <textarea
              value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Tell me what you tried, where you got stuck..."
              rows={1}
              className="flex-1 bg-gray-800 border border-gray-700 rounded-xl px-4 py-3 text-sm placeholder-gray-500 focus:outline-none focus:border-indigo-500 resize-none transition-colors leading-relaxed"
              style={{ minHeight: '44px', maxHeight: '120px' }}
              onInput={e => {
                e.target.style.height = 'auto'
                e.target.style.height = Math.min(e.target.scrollHeight, 120) + 'px'
              }}
            />
            <button onClick={handleSend} disabled={!input.trim() || loading}
              className="p-3 bg-indigo-600 hover:bg-indigo-700 rounded-xl transition-colors disabled:opacity-40 disabled:cursor-not-allowed flex-shrink-0">
              <Send size={16} />
            </button>
          </div>
          <p className="text-xs text-gray-600 mt-2 text-center">Enter to send · Shift+Enter for newline</p>
        </div>
      </main>
    </div>
    </SignedIn>
    </div>
  )
}
