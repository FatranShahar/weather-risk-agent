import { useState, type FormEvent } from 'react'
import { sendChat, type ChatMessage } from './api'
import './App.css'

function App() {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const text = input.trim()
    if (!text || isLoading) return

    const conversation: ChatMessage[] = [...messages, { role: 'user', content: text }]
    setMessages(conversation)
    setInput('')
    setError(null)
    setIsLoading(true)

    try {
      const reply = await sendChat(conversation)
      setMessages([...conversation, { role: 'assistant', content: reply }])
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong')
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <main className="chat">
      <h1>Chat</h1>

      <ul className="messages">
        {messages.length === 0 && <li className="hint">Try: "Which branches are in Tel Aviv?"</li>}
        {messages.map((message, index) => (
          <li key={index} className={`message ${message.role}`}>
            {message.content}
          </li>
        ))}
        {isLoading && <li className="message assistant loading">Thinking…</li>}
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
          placeholder="Type a message"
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

export default App
