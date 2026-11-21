import { useState, useRef, useEffect } from 'react'
import { Toaster, toast } from 'react-hot-toast'
import { Send, Search, Trash2, Bot, Loader2, ChevronUp, Menu, X, BookOpen, ExternalLink, Settings } from 'lucide-react'
import MessageBubble from './components/MessageBubble'
import SettingsPanel from './components/SettingsPanel'
import ContestCard from './components/ContestCard'
import DailyCard from './components/DailyCard'
import VideoCards from './components/VideoCards'
import { sendMessageStream, lookupContest, clearSession, setAuthToken, getSession, listSessions, escalateHintLevel, API_URL } from './api/client'
import { SignedIn, SignedOut, SignInButton, UserButton } from '@clerk/clerk-react'
import { useAuthContext } from './auth/AuthProvider'

// 122 random bits: collision-free across users (session keys are globally unique).
const newSessionId = () => crypto.randomUUID()

// ── FIX 1: Correct welcome message — no more "I will give you the full solution"
const WELCOME = {
  role: 'assistant',
  content: `Hey! I'm your Socratic coding mentor — not a solution machine.\n\nTell me which contest you just finished and which problem got you. I'll ask you questions until *you* figure it out yourself.\n\nTry: **"LC 435 Q3"**`
}

export default function App() {
  const [messages, setMessages] = useState([WELCOME])
  const [input, setInput] = useState('')
  const [contestInput, setContestInput] = useState('')
  const [contestData, setContestData] = useState(null)
  const [selectedProblem, setSelectedProblem] = useState(null)
  const [loading, setLoading] = useState(false)
  const [streaming, setStreaming] = useState(false)
  const [contestLoading, setContestLoading] = useState(false)
  const [hintLevel, setHintLevel] = useState(1)
  const [mode, setMode] = useState('socratic')
  const [currentSessionId, setCurrentSessionId] = useState(newSessionId)
  const [sessionsList, setSessionsList] = useState([])
  const [sessionsCursor, setSessionsCursor] = useState(null)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [sidebarWidth, setSidebarWidth] = useState(208) // 52 * 4px = 208px
  const [sidebarVideos, setSidebarVideos] = useState([])
  const [videosLoading, setVideosLoading] = useState(false)
  const bottomRef = useRef(null)
  const textareaRef = useRef(null)
  const isResizing = useRef(false)

  const handleResizeStart = () => {
    isResizing.current = true
    document.body.style.cursor = 'col-resize'
    document.body.style.userSelect = 'none'

    const onMove = (e) => {
      if (!isResizing.current) return
      const newWidth = Math.min(400, Math.max(160, e.clientX))
      setSidebarWidth(newWidth)
    }
    const onUp = () => {
      isResizing.current = false
      document.body.style.cursor = ''
      document.body.style.userSelect = ''
      window.removeEventListener('mousemove', onMove)
      window.removeEventListener('mouseup', onUp)
    }
    window.addEventListener('mousemove', onMove)
    window.addEventListener('mouseup', onUp)
  }

  const { isSignedIn, getToken, isLoaded } = useAuthContext()

  const loadSessions = async () => {
    try {
      const data = await listSessions()
      setSessionsList(data.sessions || [])
      setSessionsCursor(data.next_cursor || null)
    } catch (e) {
      console.error('Failed to load sessions', e)
    }
  }

  const loadMoreSessions = async () => {
    if (!sessionsCursor) return
    try {
      const data = await listSessions(sessionsCursor)
      setSessionsList(prev => [...prev, ...(data.sessions || [])])
      setSessionsCursor(data.next_cursor || null)
    } catch (e) {
      console.error('Failed to load more sessions', e)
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
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setSessionsList([])
    }
  }, [isSignedIn, getToken])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  useEffect(() => {
    if (!selectedProblem || !contestData) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setSidebarVideos([])
      return
    }
    const fetchVideos = async () => {
      setVideosLoading(true)
      try {
        const token = isSignedIn ? await getToken() : null
        const params = new URLSearchParams({
          title: selectedProblem.title,
          contest: contestData.contest || '',
        })
        const resp = await fetch(`${API_URL}/api/videos?${params}`, {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
        })
        if (resp.ok) {
          const data = await resp.json()
          setSidebarVideos(data.videos || [])
        }
      } catch (e) {
        console.error('Video fetch failed', e)
      } finally {
        setVideosLoading(false)
      }
    }
    fetchVideos()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedProblem?.number, contestData?.contest])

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
      // ── FIX 2: Reset selected problem and hint level when loading a new contest
      setSelectedProblem(null)
      setHintLevel(1)
      toast.success('Loaded: ' + data.contest)
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Contest not found')
    } finally {
      setContestLoading(false)
    }
  }

  // ── FIX 2: Escalate hint level via the dedicated endpoint
  const handleEscalateHint = async () => {
    if (hintLevel >= 3) {
      toast('Already at max hint level (3)', { icon: '⚠️' })
      return
    }
    try {
      if (isSignedIn) {
        const token = await getToken()
        setAuthToken(token)
      }
      const data = await escalateHintLevel(currentSessionId)
      setHintLevel(data.hint_level)
      toast.success(`Hint level raised to ${data.hint_level}/3`)

      // Inject a system message into chat so user sees the change
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: hintLevel === 1
          ? `Okay, I'll give you a bit more. I can now describe the approach — but still no code. What have you tried so far?`
          : `Alright — I'll show you a code scaffold with blanks. You fill in the key parts. What's your first guess for the structure?`,
        model: 'system'
      }])
    } catch (e) {
      const status = e.response?.status
      const detail = e.response?.data?.detail
      if ((status === 409 || status === 404) && typeof detail === 'string') {
        toast(detail, { icon: '🤔', duration: 5000 })
      } else {
        toast.error('Failed to escalate hint level')
      }
    }
  }

  const handleSend = async () => {
    const text = input.trim()
    if (!text || loading || streaming) return

    if (isSignedIn) {
      const token = await getToken()
      setAuthToken(token)
    }

    const userMsg = { role: 'user', content: text }
    setMessages(prev => [...prev, userMsg])
    setInput('')
    if (textareaRef.current) textareaRef.current.style.height = '44px'
    setLoading(true)
    setStreaming(false)

    let isFirstChunk = true

    try {
      await sendMessageStream({
        session_id: currentSessionId,
        message: text,
        contest_input: contestInput || undefined,
        problem_number: selectedProblem?.number || undefined,
        mode: mode,
      }, (chunkData) => {
        if (isFirstChunk) {
          setLoading(false)
          setStreaming(true)
          isFirstChunk = false
          setMessages(prev => [...prev, {
            role: 'assistant',
            content: chunkData.chunk || '',
            model: chunkData.model,
            _streaming: true,
          }])
        } else {
          setMessages(prev => {
            const newMsgs = [...prev]
            const last = newMsgs[newMsgs.length - 1]
            newMsgs[newMsgs.length - 1] = {
              ...last,
              content: last.content + (chunkData.chunk || ''),
              model: chunkData.model || last.model,
              _streaming: !chunkData.done,
            }
            return newMsgs
          })
        }
        if (chunkData.done && chunkData.hint_level) {
          setHintLevel(chunkData.hint_level)
        }
        if (chunkData.done) {
          setStreaming(false)
        }
      })
      loadSessions()
    } catch (err) {
      setLoading(false)
      setStreaming(false)
      if (err?.status === 429) {
        // Rate limited: drop the unsent message and give the text back to the user.
        setMessages(prev => (prev[prev.length - 1] === userMsg ? prev.slice(0, -1) : prev))
        setInput(text)
        const wait = err.retryAfter && err.retryAfter < 3600 ? ` Try again in ${err.retryAfter}s.` : ''
        toast.error(err.message + wait, { duration: 6000 })
      } else if (err?.status === 401) {
        setMessages(prev => (prev[prev.length - 1] === userMsg ? prev.slice(0, -1) : prev))
        setInput(text)
        toast.error('Your session expired — please sign in again.')
      } else if (err?.status) {
        toast.error(err.message)
      } else {
        toast.error('Failed to get response. Is the backend running?')
        setMessages(prev => [...prev, {
          role: 'assistant',
          content: 'Backend not reachable. Run uvicorn main:app --reload in /backend.',
        }])
      }
    } finally {
      setLoading(false)
      setStreaming(false)
    }
  }

  const handleClear = async () => {
    await clearSession(currentSessionId).catch(() => {})
    const newSession = newSessionId()
    setCurrentSessionId(newSession)
    setMessages([WELCOME])
    setContestData(null)
    setSelectedProblem(null)
    setContestInput('')
    setHintLevel(1)
    loadSessions()
    toast('Session cleared')
  }

  const handleSelectSession = async (sessionKey) => {
    setCurrentSessionId(sessionKey)
    setSidebarOpen(false)
    setLoading(true)
    try {
      const data = await getSession(sessionKey)
      setMessages(data.conversation?.length ? data.conversation : [WELCOME])
      setContestData(data.contest_data || null)
      setSelectedProblem(null)
      setContestInput(data.contest_data?.contest || '')
      setHintLevel(data.hint_level || 1)
    } catch {
      toast.error('Failed to load session')
    } finally {
      setLoading(false)
    }
  }

  const handleLoadDailyProblem = (daily) => {
    const fakeContestData = {
      platform: 'LeetCode',
      contest: 'Daily Challenge',
      problems: [daily.problem],
    }

    setContestInput('daily')
    setContestData(fakeContestData)
    setSelectedProblem(daily.problem)
    setHintLevel(1)

    const welcomeMsg = {
      role: 'assistant',
      content: `Got it — today's daily challenge is **${daily.problem.title}** (${daily.problem.difficulty}).\n\nWhat have you tried so far, or where are you getting stuck?`
    }
    setMessages([welcomeMsg])

    toast.success("Daily problem loaded — let's go!")
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  // ── Hint level badge colors
  const hintColors = {
    1: { bg: 'bg-green-900/40', border: 'border-green-700/50', text: 'text-green-400', label: 'Direction only' },
    2: { bg: 'bg-yellow-900/40', border: 'border-yellow-700/50', text: 'text-yellow-400', label: 'Approach / pseudocode' },
    3: { bg: 'bg-red-900/40', border: 'border-red-700/50', text: 'text-red-400', label: 'Partial code scaffold' },
  }
  const hintStyle = hintColors[hintLevel] || hintColors[1]

  return (
    <div className="flex h-screen overflow-hidden bg-background text-foreground">
      <Toaster position="top-right" toastOptions={{
        style: { background: '#1f2937', color: '#f3f4f6', border: '1px solid #374151' }
      }} />

      <SignedOut>
        <div className="flex h-screen w-full items-center justify-center gemini-bg">
          <div className="text-center max-w-lg mx-auto px-6">
            <h1 className="text-5xl font-semibold mb-4 tracking-tight">
              <span className="welcome-gradient">Hello, coder.</span>
            </h1>
            <p className="text-muted-foreground text-lg mb-10">
              Your Socratic mentor for competitive programming.
            </p>
            {isLoaded ? (
              <SignInButton mode="modal">
                <button
                  className="px-8 py-3 rounded-full text-sm font-medium text-white transition-all hover:opacity-90"
                  style={{ background: 'linear-gradient(135deg,#8ab4f8,#c084fc)' }}
                >
                  Get started
                </button>
              </SignInButton>
            ) : (
              <div className="flex justify-center p-4">
                <Loader2 className="animate-spin text-blue-400" />
              </div>
            )}
          </div>
        </div>
      </SignedOut>

      <SignedIn>
        <div className="flex h-screen bg-background text-foreground overflow-hidden w-full">

          {/* Mobile backdrop */}
          {sidebarOpen && (
            <div
              className="fixed inset-0 bg-black/60 z-30 md:hidden"
              onClick={() => setSidebarOpen(false)}
            />
          )}

          {/* Sidebar */}
          <aside
            className={`
              fixed md:static inset-y-0 left-0 z-40
              sidebar-gemini flex flex-col flex-shrink-0 py-4 relative
              transform transition-transform duration-200 ease-out
              ${sidebarOpen ? 'translate-x-0' : '-translate-x-full'} md:translate-x-0
            `}
            style={{ width: sidebarWidth }}
          >
            {/* Header */}
            <div className="px-4 mb-6">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3 px-2">
                  <div
                    className="w-8 h-8 rounded-full flex items-center justify-center"
                    style={{ background: 'linear-gradient(135deg, #8ab4f8, #c084fc)' }}
                  >
                    <Bot size={15} className="text-white" />
                  </div>
                  <span className="font-medium text-foreground text-sm">Coding Mentor</span>
                </div>
                <div className="flex items-center gap-2 ml-auto">
                  <button
                    onClick={() => setSettingsOpen(true)}
                    className="p-2 rounded-lg text-muted-foreground hover:text-foreground hover:bg-accent transition-colors"
                    aria-label="Open settings"
                  >
                    <Settings size={15} />
                  </button>
                  <UserButton afterSignOutUrl="/" appearance={{ elements: { userButtonAvatarBox: "w-8 h-8 rounded-full" } }} />
                  <button
                    onClick={() => setSidebarOpen(false)}
                    className="md:hidden p-1.5 text-muted-foreground hover:text-foreground"
                    aria-label="Close sidebar"
                  >
                    <X size={18} />
                  </button>
                </div>
              </div>
            </div>

            {/* Scrollable content */}
            <div className="flex-1 overflow-y-auto scrollbar-hide px-4">
              {/* Mode toggle */}
              <div className="mb-4">
                <p className="text-[10px] font-medium text-muted-foreground uppercase tracking-widest mb-2 px-2">Mode</p>
                <div className="flex rounded-xl overflow-hidden bg-muted">
                  <button
                    onClick={() => setMode('socratic')}
                    className={`flex-1 py-2 text-xs font-medium transition-all ${mode === 'socratic' ? 'text-white rounded-xl' : 'text-muted-foreground hover:text-foreground'}`}
                    style={mode === 'socratic' ? { background: 'linear-gradient(135deg,#8ab4f8,#c084fc)' } : {}}
                  >
                    🧠 Mentor
                  </button>
                  <button
                    onClick={() => setMode('explain')}
                    className={`flex-1 py-2 text-xs font-medium transition-all ${mode === 'explain' ? 'text-white rounded-xl' : 'text-muted-foreground hover:text-foreground'}`}
                    style={mode === 'explain' ? { background: 'linear-gradient(135deg,#fbbf24,#f59e0b)' } : {}}
                  >
                    💬 Explain
                  </button>
                </div>
                {mode === 'explain' && (
                  <p className="text-[10px] text-amber-400/80 mt-1.5 px-1">Direct explanations — concepts and code allowed</p>
                )}
                {mode === 'socratic' && (
                  <p className="text-[10px] text-blue-400/80 mt-1.5 px-1">Guides you to the answer — no spoilers</p>
                )}
              </div>

              {/* Daily problem */}
              <div className="mb-4">
                <p className="text-[10px] font-medium text-muted-foreground uppercase tracking-widest mb-2 px-2">Daily</p>
                <DailyCard onLoadProblem={handleLoadDailyProblem} authReady={isSignedIn} />
              </div>

              {/* Contest */}
              <div className="mb-2">
                <p className="text-[10px] font-medium text-muted-foreground uppercase tracking-widest mb-2 px-2">Contest</p>
                <div className="flex gap-2">
                  <input
                    value={contestInput}
                    onChange={e => setContestInput(e.target.value)}
                    onKeyDown={e => e.key === 'Enter' && handleContestLookup()}
                    placeholder="LC 435 or CF 950"
                    className="flex-1 bg-muted rounded-xl px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none border border-transparent focus:border-border transition-all"
                  />
                  <button
                    onClick={handleContestLookup}
                    disabled={contestLoading}
                    className="p-2 rounded-xl transition-all disabled:opacity-40"
                    style={{ background: 'linear-gradient(135deg, #8ab4f8, #c084fc)' }}
                  >
                    {contestLoading
                      ? <Loader2 size={14} className="animate-spin text-white" />
                      : <Search size={14} className="text-white" />}
                  </button>
                </div>
              </div>

              <ContestCard data={contestData} selectedProblem={selectedProblem}
                onSelectProblem={p => {
                  setSelectedProblem(p)
                  setHintLevel(1)
                  toast.success('Focusing on Q' + p.number + ': ' + p.title)
                }} />

              {selectedProblem && (
                <div className="mt-4 pt-4 border-t border-border">
                  <p className="text-xs text-muted-foreground mb-2 uppercase tracking-wide">Resources</p>
                  <div className="flex gap-2 flex-wrap">
                    {selectedProblem.url && (
                      <a
                        href={selectedProblem.url}
                        target="_blank"
                        rel="noreferrer"
                        className="flex items-center gap-1.5 text-xs px-3 py-1.5 bg-accent hover:bg-muted border border-border rounded-lg text-foreground transition-colors"
                      >
                        <ExternalLink size={11} /> Problem
                      </a>
                    )}
                    {selectedProblem.editorial_url && (
                      <a
                        href={selectedProblem.editorial_url}
                        target="_blank"
                        rel="noreferrer"
                        className="flex items-center gap-1.5 text-xs px-3 py-1.5 bg-accent hover:bg-muted border border-border rounded-lg text-foreground transition-colors"
                      >
                        <BookOpen size={11} /> Editorial
                      </a>
                    )}
                  </div>
                  {videosLoading ? (
                    <div className="flex items-center gap-2 text-xs text-muted-foreground mt-2">
                      <Loader2 size={12} className="animate-spin" /> Finding videos...
                    </div>
                  ) : sidebarVideos.length > 0 ? (
                    <VideoCards videos={sidebarVideos} />
                  ) : (
                    <p className="text-xs text-muted-foreground mt-2">No curated videos found for this problem yet.</p>
                  )}
                </div>
              )}

              {/* Hint level */}
              {selectedProblem && (
                <div className={`mt-3 px-3 py-2.5 rounded-xl border ${hintStyle.bg} ${hintStyle.border}`}>
                  <div className="flex items-center justify-between mb-1">
                    <p className="text-xs text-muted-foreground">Hint level</p>
                    <span className={`text-xs font-medium ${hintStyle.text}`}>{hintLevel} / 3</span>
                  </div>
                  <p className={`text-xs ${hintStyle.text} mb-2`}>{hintStyle.label}</p>
                  {hintLevel < 3 && (
                    <button
                      onClick={handleEscalateHint}
                      className="w-full flex items-center justify-center gap-1.5 text-xs py-1.5 rounded-lg border border-border text-muted-foreground hover:text-foreground hover:bg-accent transition-all"
                    >
                      <ChevronUp size={12} />
                      I'm really stuck — give more
                    </button>
                  )}
                  {hintLevel === 3 && (
                    <p className="text-xs text-muted-foreground text-center">Max hints unlocked</p>
                  )}
                </div>
              )}

              {/* Recent sessions */}
              <div className="mt-4">
                <p className="text-[10px] font-medium text-muted-foreground uppercase tracking-widest mb-2 px-2">Recent</p>
                <div className="space-y-0.5">
                  {sessionsList.map(s => {
                    const title = s.title || 'Empty session'
                    const isActive = currentSessionId === s.session_key
                    return (
                      <button
                        key={s.session_key}
                        onClick={() => handleSelectSession(s.session_key)}
                        className={`nav-item w-full text-left px-3 py-2.5 text-xs truncate transition-all ${isActive ? 'active' : 'text-muted-foreground'}`}
                      >
                        {title}
                      </button>
                    )
                  })}
                  {sessionsCursor && (
                    <button
                      onClick={loadMoreSessions}
                      className="w-full text-left px-3 py-2 text-[11px] text-muted-foreground hover:text-foreground"
                    >
                      Load more…
                    </button>
                  )}
                </div>
              </div>
            </div>

            {/* Bottom bar */}
            <div className="px-4 mt-auto pt-4">
              {selectedProblem && (
                <div
                  className="px-3 py-2.5 rounded-xl mb-3"
                  style={{ background: 'rgba(138,180,248,0.08)' }}
                >
                  <p className="text-[10px] text-blue-400/70 font-medium mb-0.5">Focused</p>
                  <p className="text-xs text-foreground truncate">Q{selectedProblem.number}: {selectedProblem.title}</p>
                </div>
              )}
              <button
                onClick={handleClear}
                className="nav-item w-full flex items-center gap-2 px-3 py-2 text-xs text-muted-foreground hover:text-foreground"
              >
                <Trash2 size={13} /> Clear session
              </button>
            </div>

            {/* Resize handle */}
            <div
              onMouseDown={handleResizeStart}
              className="absolute top-0 right-0 h-full w-1 cursor-col-resize group"
              style={{ background: 'transparent' }}
            >
              <div className="h-full w-px mx-auto opacity-0 group-hover:opacity-100 transition-opacity"
                   style={{ background: 'rgba(138,180,248,0.3)' }} />
            </div>
          </aside>

          {/* Main chat */}
          <main className="flex-1 flex flex-col overflow-hidden gemini-bg">
            {/* Mobile header */}
            <div className="md:hidden flex items-center gap-3 border-b border-border bg-sidebar px-4 py-3">
              <button
                onClick={() => setSidebarOpen(true)}
                className="p-1.5 text-muted-foreground hover:text-foreground"
                aria-label="Open sidebar"
              >
                <Menu size={20} />
              </button>
              <div className="flex items-center gap-2">
                <Bot size={18} className="text-blue-400" />
                <span className="font-medium text-foreground text-sm">Coding Mentor</span>
              </div>
            </div>

            {/* Message list — centered */}
            <div className="flex-1 overflow-y-auto scrollbar-hide py-8">
              <div className="max-w-3xl mx-auto px-6 space-y-8">
                {messages.map((msg, i) => (
                  <MessageBubble key={i} msg={msg} />
                ))}
                {(loading || streaming) && !messages.some(m => m.role === 'assistant' && m._streaming) && (
                  <div className="flex gap-3 items-end msg-appear">
                    <div
                      className="w-8 h-8 rounded-full flex-shrink-0 flex items-center justify-center"
                      style={{ background: 'linear-gradient(135deg,#8ab4f8,#c084fc)' }}
                    >
                      <Bot size={14} className="text-white" />
                    </div>
                    <div
                      className="flex gap-1.5 items-center px-4 py-3 rounded-2xl"
                      style={{ background: 'rgba(255,255,255,0.06)' }}
                    >
                      {[0, 1, 2].map(j => (
                        <div
                          key={j}
                          className="w-2 h-2 rounded-full"
                          style={{ background: '#8ab4f8', animation: 'typingBounce 1.2s ease-in-out infinite', animationDelay: `${j * 200}ms` }}
                        />
                      ))}
                    </div>
                  </div>
                )}
                <div ref={bottomRef} />
              </div>
            </div>

            {/* Floating pill input — centered */}
            <div className="pb-6 pt-2 px-6">
              <div className="max-w-3xl mx-auto">
                <div className="input-pill flex gap-3 items-end px-5 py-3.5">
                  <textarea
                    ref={textareaRef}
                    value={input}
                    onChange={e => setInput(e.target.value)}
                    onKeyDown={handleKeyDown}
                    placeholder={mode === 'explain'
                      ? "Ask me to explain any concept..."
                      : "Tell me what you tried, where you got stuck..."}
                    rows={1}
                    className="flex-1 bg-transparent text-sm placeholder:text-muted-foreground focus:outline-none resize-none leading-relaxed text-foreground"
                    style={{ minHeight: '24px', maxHeight: '120px' }}
                    onInput={e => {
                      e.target.style.height = 'auto'
                      e.target.style.height = Math.min(e.target.scrollHeight, 120) + 'px'
                    }}
                  />
                  <button
                    onClick={handleSend}
                    disabled={!input.trim() || loading || streaming}
                    className="flex-shrink-0 w-9 h-9 rounded-full flex items-center justify-center transition-all disabled:opacity-30"
                    style={{ background: 'linear-gradient(135deg,#8ab4f8,#c084fc)' }}
                  >
                    <Send size={15} className="text-white" />
                  </button>
                </div>
                <p className="text-[10px] text-muted-foreground text-center mt-2 tracking-wide">
                  Enter to send · Shift+Enter for newline
                </p>
              </div>
            </div>
          </main>
        </div>
        <SettingsPanel isOpen={settingsOpen} onClose={() => setSettingsOpen(false)} />
      </SignedIn>
    </div>
  )
}
