export type Role = 'user' | 'assistant'

export interface ChatMessage {
  role: Role
  content: string
}

interface ChatResponse {
  reply: string
}

/** Sends the whole conversation to the server and returns the assistant's reply. */
export async function sendChat(messages: ChatMessage[]): Promise<string> {
  const response = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ messages }),
  })

  if (!response.ok) {
    throw new Error(await readErrorDetail(response))
  }

  const data = (await response.json()) as ChatResponse
  return data.reply
}

/** Server errors are ProblemDetails JSON; fall back to the status line otherwise. */
async function readErrorDetail(response: Response): Promise<string> {
  try {
    const problem = await response.json()
    return problem.detail ?? problem.title ?? `Request failed (${response.status})`
  } catch {
    return `Request failed (${response.status} ${response.statusText})`
  }
}
