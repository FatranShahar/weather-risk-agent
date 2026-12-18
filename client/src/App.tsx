import { useEffect, useRef, useState, type FormEvent } from 'react'
import { getHealth, sendChat, type AgentAnswer, type ChatMessage, type Health } from './api'
import './App.css'

const EXAMPLES = [
  'Which hubs in the Midwest are most exposed to winter disruption?',
  'Compare Miami and Houston in terms of hurricane and flood exposure.',
  'What percentage of days in Denver last year had snowfall?',
  "Why is the Dallas hub's weather disruption risk high?",
]

const QUESTION_LABEL: Record<AgentAnswer['question_type'], string> = {
  rank: 'Ranking',
  compare: 'Comparison',
  stat: 'Weather statistic',
  explain: 'Explanation',
  out_of_scope: 'Out of scope',
}

/** A chat turn in the UI; assistant turns also keep the structured answer for the details block. */
interface UiMessage extends ChatMessage {
  structured?: AgentAnswer
}

function App() {
  const [messages, setMessages] = useState<UiMessage[]>([])
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [health, setHealth] = useState<Health | null>(null)
  const [healthError, setHealthError] = useState<string | null>(null)
  const bottomRef = useRef<HTMLLIElement>(null)

  useEffect(() => {
    getHealth()
      .then(setHealth)
      .catch((err: unknown) => setHealthError(err instanceof Error ? err.message : 'Server unreachable'))
  }, [])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isLoading])

  async function ask(text: string) {
    const question = text.trim()
    if (!question || isLoading) return

    const conversation: UiMessage[] = [...messages, { role: 'user', content: question }]
    setMessages(conversation)
    setInput('')
    setError(null)
    setIsLoading(true)

    try {
      // the server is stateless: send the full history (role + content only) so follow-ups work
      const history: ChatMessage[] = conversation.map(({ role, content }) => ({ role, content }))
      const response = await sendChat(history)
      setMessages([...conversation, { role: 'assistant', content: response.reply, structured: response.structured }])
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong')
    } finally {
      setIsLoading(false)
    }
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    void ask(input)
  }

  function newChat() {
    setMessages([])
    setInput('')
    setError(null)
  }

  return (
    <main className="chat">
      <header className="header">
        <div>
          <h1>Weather Risk Intelligence Agent</h1>
          <p className="subtitle">Which distribution hubs are most exposed to weather disruption, and why.</p>
        </div>
        <div className="header-side">
          <ModeBadge health={health} error={healthError} />
          <button type="button" className="secondary" onClick={newChat} disabled={isLoading || messages.length === 0}>
            New chat
          </button>
        </div>
      </header>

      <ul className="messages">
        {messages.length === 0 && (
          <li className="empty">
            <p>Try one of these, or ask a follow-up after an answer:</p>
            <div className="examples">
              {EXAMPLES.map((q) => (
                <button key={q} type="button" className="example" onClick={() => void ask(q)} disabled={isLoading}>
                  {q}
                </button>
              ))}
            </div>
          </li>
        )}
        {messages.map((message, index) => (
          <li key={index} className={`message ${message.role}`}>
            <div className="text">{message.content}</div>
            {message.structured && <Details answer={message.structured} />}
          </li>
        ))}
        {isLoading && <li className="message assistant loading">Thinking…</li>}
        <li ref={bottomRef} aria-hidden="true" />
      </ul>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      <form onSubmit={handleSubmit} className="composer">
        <input
          value={input}
          onChange={(event) => setInput(event.target.value)}
          placeholder="Ask about hub exposure, comparisons or weather statistics"
          disabled={isLoading}
          autoFocus
        />
        <button type="submit" disabled={isLoading || !input.trim()}>
          Send
        </button>
      </form>
    </main>
  )
}

function ModeBadge({ health, error }: { health: Health | null; error: string | null }) {
  if (error) return <span className="mode mode-error" title={error}>Server unreachable</span>
  if (!health) return <span className="mode">Connecting…</span>
  const label = health.mode === 'real' ? `Live · ${health.model}` : 'Mock client (no API key)'
  return (
    <span className={`mode mode-${health.mode}`} title={`FEMA NRI ${health.nri_version} · ${health.hubs} hubs`}>
      {label}
    </span>
  )
}

function Details({ answer }: { answer: AgentAnswer }) {
  return (
    <div className="details">
      <div className="meta">
        <span className={`badge badge-${answer.question_type}`}>{QUESTION_LABEL[answer.question_type]}</span>
        {answer.hubs_referenced.map((hub) => (
          <span key={hub} className="chip">
            {hub}
          </span>
        ))}
        {answer.tools_used.length > 0 && (
          <span className="tools" title="Tools the agent called">
            tools: {answer.tools_used.join(', ')}
          </span>
        )}
      </div>
      {answer.assumptions.length > 0 && (
        <div className="notes assumptions">
          <span className="notes-title">Assumptions</span>
          <ul>
            {answer.assumptions.map((a, i) => (
              <li key={i}>{a}</li>
            ))}
          </ul>
        </div>
      )}
      {answer.caveats.length > 0 && (
        <div className="notes caveats">
          <span className="notes-title">Caveats</span>
          <ul>
            {answer.caveats.map((c, i) => (
              <li key={i}>{c}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

export default App
