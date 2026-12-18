export type Role = 'user' | 'assistant'

/** One turn as the server receives it: the client sends the whole history on every request. */
export interface ChatMessage {
  role: Role
  content: string
}

export type QuestionType = 'rank' | 'compare' | 'stat' | 'explain' | 'out_of_scope'

/** Mirrors the server's AgentAnswer (server/src/app/models.py). */
export interface AgentAnswer {
  answer: string
  question_type: QuestionType
  hubs_referenced: string[]
  tools_used: string[]
  assumptions: string[]
  caveats: string[]
}

/** Mirrors ChatResponse: reply = structured.answer. */
export interface ChatResponse {
  reply: string
  structured: AgentAnswer
}

/** Mirrors HealthResponse: which client is answering and what data is loaded. */
export interface Health {
  mode: 'real' | 'mock'
  model: string | null
  nri_version: string
  hubs: number
}

/** Sends the whole conversation to the server and returns the reply with its structured answer. */
export async function sendChat(messages: ChatMessage[]): Promise<ChatResponse> {
  const response = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ messages }),
  })
  if (!response.ok) {
    throw new Error(await readErrorDetail(response))
  }
  return (await response.json()) as ChatResponse
}

export async function getHealth(): Promise<Health> {
  const response = await fetch('/api/health')
  if (!response.ok) {
    throw new Error(await readErrorDetail(response))
  }
  return (await response.json()) as Health
}

/** Server errors are {"detail": "..."}; fall back to the status line otherwise. */
async function readErrorDetail(response: Response): Promise<string> {
  try {
    const body = await response.json()
    return body.detail ?? `Request failed (${response.status})`
  } catch {
    return `Request failed (${response.status} ${response.statusText})`
  }
}
