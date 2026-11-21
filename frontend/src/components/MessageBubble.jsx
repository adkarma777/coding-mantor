import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
// PrismLight + explicit languages: the full Prism build bundles ~300 grammars
// (most of the old 1.1 MB bundle). Unregistered languages render unhighlighted.
import { PrismLight as SyntaxHighlighter } from 'react-syntax-highlighter'
import { oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism'
import python from 'react-syntax-highlighter/dist/esm/languages/prism/python'
import cpp from 'react-syntax-highlighter/dist/esm/languages/prism/cpp'
import c from 'react-syntax-highlighter/dist/esm/languages/prism/c'
import java from 'react-syntax-highlighter/dist/esm/languages/prism/java'
import javascript from 'react-syntax-highlighter/dist/esm/languages/prism/javascript'
import typescript from 'react-syntax-highlighter/dist/esm/languages/prism/typescript'
import go from 'react-syntax-highlighter/dist/esm/languages/prism/go'
import rust from 'react-syntax-highlighter/dist/esm/languages/prism/rust'
import kotlin from 'react-syntax-highlighter/dist/esm/languages/prism/kotlin'
import csharp from 'react-syntax-highlighter/dist/esm/languages/prism/csharp'
import bash from 'react-syntax-highlighter/dist/esm/languages/prism/bash'
import json from 'react-syntax-highlighter/dist/esm/languages/prism/json'

const LANGUAGES = {
  python, py: python, cpp, 'c++': cpp, c, java, javascript, js: javascript,
  typescript, ts: typescript, go, rust, rs: rust, kotlin, kt: kotlin,
  csharp, cs: csharp, bash, sh: bash, shell: bash, json,
}
Object.entries(LANGUAGES).forEach(([name, grammar]) => SyntaxHighlighter.registerLanguage(name, grammar))
import VideoCards from './VideoCards'
import { Bot } from 'lucide-react'

export default function MessageBubble({ msg }) {
  const isUser = msg.role === 'user'

  if (isUser) {
    return (
      <div className="flex justify-end msg-appear">
        <div className="user-msg px-5 py-3 text-sm text-foreground leading-relaxed max-w-[75%]">
          {msg.content}
        </div>
      </div>
    )
  }

  return (
    <div className="flex gap-4 items-start msg-appear">
      <div
        className="w-8 h-8 rounded-full flex-shrink-0 mt-0.5 flex items-center justify-center"
        style={{ background: 'linear-gradient(135deg,#8ab4f8,#c084fc)' }}
      >
        <Bot size={14} className="text-white" />
      </div>
      <div className="flex-1 pt-1 min-w-0">
        <div className="text-sm leading-relaxed text-foreground prose prose-sm dark:prose-invert max-w-none" style={{ background: 'none', border: 'none' }}>
          <ReactMarkdown
            remarkPlugins={[remarkGfm]}
            components={{
              code({ inline, className, children, ...props }) {
                const match = /language-(\w+)/.exec(className || '')
                return !inline && match ? (
                  <SyntaxHighlighter style={oneDark} language={match[1]}
                    PreTag="div" className="rounded-lg text-xs my-2" {...props}>
                    {String(children).replace(/\n$/, '')}
                  </SyntaxHighlighter>
                ) : (
                  <code className="bg-muted px-1.5 py-0.5 rounded text-xs font-mono text-blue-600 dark:text-blue-300" {...props}>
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
                  className="text-blue-500 hover:text-blue-400 underline">{children}</a>
              ),
              blockquote: ({ children }) => (
                <blockquote className="border-l-2 border-border pl-3 my-2 text-muted-foreground italic">
                  {children}
                </blockquote>
              ),
              table: ({ children }) => (
                <div className="overflow-x-auto my-2">
                  <table className="min-w-full text-xs border border-border rounded">{children}</table>
                </div>
              ),
              th: ({ children }) => <th className="border border-border px-2 py-1 bg-muted text-left">{children}</th>,
              td: ({ children }) => <td className="border border-border px-2 py-1">{children}</td>,
            }}>
            {msg.content}
          </ReactMarkdown>
          {msg._streaming && (
            <span
              className="inline-block w-0.5 h-4 bg-indigo-400 ml-0.5 align-middle"
              style={{ animation: 'cursorBlink 1s step-end infinite' }}
            />
          )}
        </div>
        {msg.videos && <VideoCards videos={msg.videos} />}
        {msg.model && msg.model !== 'system' && (
          <span className="text-[10px] text-muted-foreground mt-2 block">{msg.model}</span>
        )}
      </div>
    </div>
  )
}
