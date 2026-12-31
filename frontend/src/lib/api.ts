// Types mirror what the Python API returns (src/flights/web/api.py) and thin functions to call it.

export type Chat = { id: string; title: string; created_at: string; updated_at: string }

export type Tokens = { prompt: number; completion: number }

// One executed stage of the pipeline, as stored with the answer (see tracing.Trace).
export type StoredStep = {
  step: string
  part: number
  seconds: number
  attempts?: number
  entities?: string[]
  rows?: number
  format?: string
  tokens?: Tokens
}

// One node of the trace tree (src/flights/tracing.py, Span.to_dict).
export type Span = {
  id: number
  name: string
  kind: 'stage' | 'llm' | 'sql' | 'db' | 'check' | 'tool'
  start: number
  seconds: number
  input: unknown
  output: unknown
  meta: Record<string, unknown>
  error: string | null
  children: Span[]
}

export type TraceTree = { id: string; seconds: number; spans: Span[] }

export type Part = {
  asked: string
  question: string
  sql: string
  entities: string[]
  error: string | null
  format: 'text' | 'table' | 'chart' | null
  columns: string[]
  rows: unknown[][]
  truncated: boolean
  chart_spec: Record<string, unknown> | null
  chart_error: string | null
  seconds: number
}

export type Message = {
  id: number
  role: 'user' | 'assistant'
  text: string
  payload: { parts: Part[]; steps: StoredStep[]; trace?: TraceTree; stopped?: boolean } | null
  rating?: 'good' | 'bad' | null
  comment?: string | null
}

export type ChatWithMessages = Chat & { messages: Message[] }

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`)
  return response.status === 204 ? (undefined as T) : response.json()
}

export const listChats = () => call<Chat[]>('/chats')
export const createChat = () => call<Chat>('/chats', { method: 'POST' })
export const getChat = (id: string) => call<ChatWithMessages>(`/chats/${id}`)
export const deleteChat = (id: string) => call<void>(`/chats/${id}`, { method: 'DELETE' })
export const renameChat = (id: string, title: string) =>
  call<Chat>(`/chats/${id}`, { method: 'PATCH', body: JSON.stringify({ title }) })
export const rateMessage = (chatId: string, messageId: number, rating: 'good' | 'bad' | null, comment = '') =>
  call<Message>(`/chats/${chatId}/messages/${messageId}/feedback`, { method: 'PUT', body: JSON.stringify({ rating, comment }) })
export const stopChat = (id: string) => call<{ stopped: boolean }>(`/chats/${id}/stop`, { method: 'POST' })
export const sendMessage = (id: string, text: string) =>
  call<Message>(`/chats/${id}/messages`, { method: 'POST', body: JSON.stringify({ text }) })

// Events sent by POST /chats/{id}/messages/stream (server-sent events).
export type StreamEvent =
  | { type: 'step'; name: string; part: number; status: 'start' | 'end'; info?: { format?: string }; tokens?: Tokens | null }
  | { type: 'live'; name: string; part: number; prompt: number; completion: number }
  | { type: 'tokens'; name: string; part: number; tokens: Tokens }
  | { type: 'delta'; text: string }
  | { type: 'done'; message: Message }
  | { type: 'title'; title: string }
  | { type: 'error'; error: string }

/** Send a message and call `onEvent` for every event as it arrives. */
export async function streamMessage(id: string, text: string, onEvent: (event: StreamEvent) => void) {
  const response = await fetch(`/api/chats/${id}/messages/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  })
  if (!response.ok || !response.body) throw new Error(`${response.status} ${response.statusText}`)
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += value
    const blocks = buffer.split('\n\n') // events are separated by a blank line
    buffer = blocks.pop() ?? ''
    for (const block of blocks) {
      const line = block.split('\n').find((l) => l.startsWith('data: '))
      if (line) onEvent(JSON.parse(line.slice(6)))
    }
  }
}
