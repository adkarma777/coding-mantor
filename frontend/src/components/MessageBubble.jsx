import ReactMarkdown from 'react-markdown'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism'
import VideoCards from './VideoCards'
import { Bot, User } from 'lucide-react'

export default function MessageBubble({ msg }) {
  const isUser = msg.role === 'user'
  return (
    <div className={`flex gap-3 ${isUser ? 'flex-row-reverse' : 'flex-row'}`}>
      <div className={`w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0 mt-1
        ${isUser ? 'bg-indigo-600' : 'bg-gray-700'}`}>
        {isUser ? <User size={14} /> : <Bot size={14} className="text-indigo-400" />}
      </div>
      <div className={`max-w-[80%] ${isUser ? 'items-end' : 'items-start'} flex flex-col gap-1`}>
        <div className={`rounded-2xl px-4 py-2.5 text-sm leading-relaxed
          ${isUser
            ? 'bg-indigo-600 text-white rounded-tr-sm'
            : 'bg-gray-800 text-gray-100 rounded-tl-sm border border-gray-700'}`}>
          <ReactMarkdown
            components={{
              code({ node, inline, className, children, ...props }) {
                const match = /language-(\w+)/.exec(className || '')
                return !inline && match ? (
                  <SyntaxHighlighter style={oneDark} language={match[1]}
                    PreTag="div" className="rounded-lg text-xs my-2" {...props}>
                    {String(children).replace(/\n$/, '')}
                  </SyntaxHighlighter>
                ) : (
                  <code className="bg-gray-700 px-1 py-0.5 rounded text-xs font-mono" {...props}>
                    {children}
                  </code>
                )
              },
              p: ({ children }) => <p className="mb-1 last:mb-0">{children}</p>
            }}>
            {msg.content}
          </ReactMarkdown>
        </div>
        {msg.videos && <VideoCards videos={msg.videos} />}
        {msg.model && (
          <span className="text-xs text-gray-600 px-1">{msg.model}</span>
        )}
      </div>
    </div>
  )
}
