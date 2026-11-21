import { Bot } from 'lucide-react'

export default function TypingIndicator() {
  return (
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
  )
}
