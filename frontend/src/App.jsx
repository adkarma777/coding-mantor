import { useState, useRef, useEffect } from 'react'
import { Toaster, toast } from 'react-hot-toast'
import { Search, Trash2, Bot, Loader2, Menu, X, Settings } from 'lucide-react'
import { SignedIn, SignedOut, UserButton } from '@clerk/clerk-react'
import MessageBubble from './components/MessageBubble'
import SettingsPanel from './components/SettingsPanel'
import ContestCard from './components/ContestCard'
import DailyCard from './components/DailyCard'
import SignedOutLanding from './components/SignedOutLanding'
import ModeToggle from './components/ModeToggle'
import ProblemResources from './components/ProblemResources'
import HintLevelCard, { MAX_HINT_LEVEL } from './components/HintLevelCard'
import SessionList from './components/SessionList'
import TypingIndicator from './components/TypingIndicator'
import ChatInput from './components/ChatInput'
import { sendMessageStream, lookupContest, clearSession, setAuthToken, setTokenProvider, getSession, escalateHintLevel, resetHintLevel } from './api/client'
import { useAuthContext } from './auth/AuthProvider'
import { useSessions } from './hooks/useSessions'
import { useProblemVideos } from './hooks/useProblemVideos'
import { useSidebarResize } from './hooks/useSidebarResize'

// 122 random bits: collision-free across users (session keys are globally unique).
const newSessionId = () => crypto.randomUUID()

const WELCOME = {
  role: 'assistant',
  content: `Hey! I'm your Socratic coding mentor — not a solution machine.\n\nTell me which contest you just finished and which problem got you. I'll ask you questions until *you* figure it out yourself.\n\nTry: **"LC 435 Q3"**`
}

const SECTION_LABEL = 'text-[10px] font-medium text-muted-foreground uppercase tracking-widest mb-2 px-2'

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
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const bottomRef = useRef(null)
  const textareaRef = useRef(null)

  const { isSignedIn, getToken, isLoaded } = useAuthContext()
  const sessions = useSessions()
  const { videos, loading: videosLoading } = useProblemVideos(selectedProblem, contestData, isSignedIn, getToken)
  const { width: sidebarWidth, startResize } = useSidebarResize()

  // Clerk tokens are short-lived: refresh before each API call.
  const refreshToken = async () => {
    if (isSignedIn) setAuthToken(await getToken())
  }

  useEffect(() => {
    setTokenProvider(isSignedIn ? getToken : null)
    if (isSignedIn) {
      getToken().then(token => {
        setAuthToken(token)
        sessions.reload()
      })
    } else {
      setAuthToken(null)
      sessions.clear()
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isSignedIn, getToken])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  // New problem/contest: hints start over. Lower the server-side level too,
  // otherwise the badge says 1 while the mentor still answers at the old level.
  const startHintsOver = () => {
    if (hintLevel > 1) {
      refreshToken().then(() => resetHintLevel(currentSessionId)).catch(() => {})
    }
    setHintLevel(1)
  }

  const handleContestLookup = async () => {
    if (!contestInput.trim()) return
    setContestLoading(true)
    await refreshToken()
    try {
      const data = await lookupContest(contestInput)
      setContestData(data)
      // New contest: reset focus and hint level
      setSelectedProblem(null)
      startHintsOver()
      toast.success('Loaded: ' + data.contest)
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Contest not found')
    } finally {
      setContestLoading(false)
    }
  }

  const handleEscalateHint = async () => {
    if (loading || streaming) return
    if (hintLevel >= MAX_HINT_LEVEL) {
      toast('Already at max hint level (3)', { icon: '⚠️' })
      return
    }
    try {
      await refreshToken()
      const data = await escalateHintLevel(currentSessionId)
      setHintLevel(data.hint_level)
      toast.success(`Hint level raised to ${data.hint_level}/3`)

      // Show the change in the chat
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: data.hint_level === 2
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

    await refreshToken()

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
        // Set in the settings panel; used for code in explain mode / level-3 scaffolds.
        language: localStorage.getItem('preferredLanguage') || undefined,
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
      sessions.reload()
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
    setCurrentSessionId(newSessionId())
    setMessages([WELCOME])
    setContestData(null)
    setSelectedProblem(null)
    setContestInput('')
    setHintLevel(1)
    sessions.reload()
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
      const focused = data.focused_problem
        ? data.contest_data?.problems?.find(p => String(p.number) === String(data.focused_problem))
        : null
      setSelectedProblem(focused || null)
      setContestInput(data.contest_data?.contest || '')
      setHintLevel(data.hint_level || 1)
    } catch {
      toast.error('Failed to load session')
    } finally {
      setLoading(false)
    }
  }

  const handleLoadDailyProblem = (daily) => {
    // The chat is replaced, so start a fresh server session too (otherwise the
    // mentor would still see the previous conversation). The backend resolves
    // "daily" to today's problem, statement included. Number "1" matches it.
    const problem = { ...daily.problem, number: '1' }
    setCurrentSessionId(newSessionId())
    setContestInput('daily')
    setContestData({ platform: 'LeetCode', contest: 'Daily Challenge', problems: [problem] })
    setSelectedProblem(problem)
    setHintLevel(1)
    setMessages([{
      role: 'assistant',
      content: `Got it — today's daily challenge is **${daily.problem.title}** (${daily.problem.difficulty}).\n\nWhat have you tried so far, or where are you getting stuck?`
    }])
    toast.success("Daily problem loaded — let's go!")
  }

  const handleSelectProblem = (p) => {
    if (String(p.number) !== String(selectedProblem?.number)) startHintsOver()
    setSelectedProblem(p)
    toast.success('Focusing on Q' + p.number + ': ' + p.title)
  }

  const showTyping = (loading || streaming) && !messages.some(m => m.role === 'assistant' && m._streaming)

  return (
    <div className="flex h-screen overflow-hidden bg-background text-foreground">
      <Toaster position="top-right" toastOptions={{
        style: { background: '#1f2937', color: '#f3f4f6', border: '1px solid #374151' }
      }} />

      <SignedOut>
        <SignedOutLanding isLoaded={isLoaded} />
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
              fixed md:relative inset-y-0 left-0 z-40
              sidebar-gemini flex flex-col flex-shrink-0 py-4 overflow-hidden
              transform transition-transform duration-200 ease-out
              ${sidebarOpen ? 'translate-x-0' : '-translate-x-full'} md:translate-x-0
            `}
            style={{ width: sidebarWidth }}
          >
            {/* Header */}
            <div className="px-4 mb-6">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2.5 pl-1 min-w-0">
                  <div
                    className="w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0"
                    style={{ background: 'linear-gradient(135deg, #8ab4f8, #c084fc)' }}
                  >
                    <Bot size={15} className="text-white" />
                  </div>
                  <span className="font-medium text-foreground text-sm truncate">Coding Mentor</span>
                </div>
                <div className="flex items-center gap-2 ml-auto flex-shrink-0">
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
            <div className="flex-1 overflow-y-auto overflow-x-hidden scrollbar-hide px-4">
              <ModeToggle mode={mode} onChange={setMode} />

              <div className="mb-4">
                <p className={SECTION_LABEL}>Daily</p>
                <DailyCard onLoadProblem={handleLoadDailyProblem} authReady={isSignedIn} />
              </div>

              <div className="mb-2">
                <p className={SECTION_LABEL}>Contest</p>
                <div className="flex gap-2">
                  <input
                    value={contestInput}
                    onChange={e => setContestInput(e.target.value)}
                    onKeyDown={e => e.key === 'Enter' && handleContestLookup()}
                    placeholder="LC 435 or CF 950"
                    maxLength={100}
                    className="flex-1 min-w-0 bg-muted rounded-xl px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none border border-transparent focus:border-border transition-all"
                  />
                  <button
                    onClick={handleContestLookup}
                    disabled={contestLoading}
                    className="flex-shrink-0 p-2 rounded-xl transition-all disabled:opacity-40"
                    style={{ background: 'linear-gradient(135deg, #8ab4f8, #c084fc)' }}
                    aria-label="Look up contest"
                  >
                    {contestLoading
                      ? <Loader2 size={14} className="animate-spin text-white" />
                      : <Search size={14} className="text-white" />}
                  </button>
                </div>
              </div>

              <ContestCard data={contestData} selectedProblem={selectedProblem} onSelectProblem={handleSelectProblem} />

              {selectedProblem && (
                <>
                  <ProblemResources problem={selectedProblem} videos={videos} videosLoading={videosLoading} />
                  <HintLevelCard hintLevel={hintLevel} onEscalate={handleEscalateHint} busy={loading || streaming} />
                </>
              )}

              <SessionList
                sessions={sessions.sessions}
                currentSessionId={currentSessionId}
                onSelect={handleSelectSession}
                hasMore={sessions.hasMore}
                onLoadMore={sessions.loadMore}
              />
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
              onMouseDown={startResize}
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

            {/* Message list */}
            <div className="flex-1 overflow-y-auto scrollbar-hide py-8">
              <div className="max-w-3xl mx-auto px-6 space-y-8">
                {messages.map((msg, i) => (
                  <MessageBubble key={msg.id || i} msg={msg} />
                ))}
                {showTyping && <TypingIndicator />}
                <div ref={bottomRef} />
              </div>
            </div>

            <ChatInput
              value={input}
              onChange={setInput}
              onSend={handleSend}
              disabled={loading || streaming}
              mode={mode}
              textareaRef={textareaRef}
            />
          </main>
        </div>
        <SettingsPanel isOpen={settingsOpen} onClose={() => setSettingsOpen(false)} />
      </SignedIn>
    </div>
  )
}
