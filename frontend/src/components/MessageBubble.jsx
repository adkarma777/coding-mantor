import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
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
            remarkPlugins={[remarkGfm]}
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
              p: ({ children }) => <p className="mb-2 last:mb-0">{children}</p>,
              ul: ({ children }) => <ul className="list-disc pl-5 mb-2 space-y-1">{children}</ul>,
              ol: ({ children }) => <ol className="list-decimal pl-5 mb-2 space-y-1">{children}</ol>,
              li: ({ children }) => <li className="leading-relaxed">{children}</li>,
              h1: ({ children }) => <h1 className="text-base font-semibold mt-2 mb-1">{children}</h1>,
              h2: ({ children }) => <h2 className="text-sm font-semibold mt-2 mb-1">{children}</h2>,
              h3: ({ children }) => <h3 className="text-sm font-semibold mt-2 mb-1">{children}</h3>,
              a: ({ children, href }) => (
                <a href={href} target="_blank" rel="noopener noreferrer"
                  className="text-indigo-400 hover:text-indigo-300 underline">{children}</a>
              ),
              blockquote: ({ children }) => (
                <blockquote className="border-l-2 border-gray-600 pl-3 my-2 text-gray-300 italic">
                  {children}
                </blockquote>
              ),
              table: ({ children }) => (
                <div className="overflow-x-auto my-2">
                  <table className="min-w-full text-xs border border-gray-700 rounded">{children}</table>
                </div>
              ),
              th: ({ children }) => <th className="border border-gray-700 px-2 py-1 bg-gray-800 text-left">{children}</th>,
              td: ({ children }) => <td className="border border-gray-700 px-2 py-1">{children}</td>,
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
