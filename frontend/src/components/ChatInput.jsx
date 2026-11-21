import { Send } from 'lucide-react'

export const MAX_MESSAGE_CHARS = 8000 // matches backend schemas.MAX_MESSAGE_CHARS

export default function ChatInput({ value, onChange, onSend, disabled, mode, textareaRef }) {
  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      onSend()
    }
  }
  const tooLong = value.length > MAX_MESSAGE_CHARS

  return (
    <div className="pb-6 pt-2 px-6">
      <div className="max-w-3xl mx-auto">
        <div className="input-pill flex gap-3 items-end px-5 py-3.5">
          <textarea
            ref={textareaRef}
            value={value}
            onChange={e => onChange(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={mode === 'explain'
              ? 'Ask me to explain any concept...'
              : 'Tell me what you tried, where you got stuck...'}
            rows={1}
            maxLength={MAX_MESSAGE_CHARS}
            className="flex-1 bg-transparent text-sm placeholder:text-muted-foreground focus:outline-none resize-none leading-relaxed text-foreground"
            style={{ minHeight: '24px', maxHeight: '120px' }}
            onInput={e => {
              e.target.style.height = 'auto'
              e.target.style.height = Math.min(e.target.scrollHeight, 120) + 'px'
            }}
          />
          <button
            onClick={onSend}
            disabled={!value.trim() || disabled || tooLong}
            className="flex-shrink-0 w-9 h-9 rounded-full flex items-center justify-center transition-all disabled:opacity-30"
            style={{ background: 'linear-gradient(135deg,#8ab4f8,#c084fc)' }}
            aria-label="Send message"
          >
            <Send size={15} className="text-white" />
          </button>
        </div>
        <p className="text-[10px] text-muted-foreground text-center mt-2 tracking-wide">
          Enter to send · Shift+Enter for newline
        </p>
      </div>
    </div>
  )
}
