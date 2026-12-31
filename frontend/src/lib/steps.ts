import type { StoredStep, StreamEvent, Tokens } from '@/lib/api'

// What the "thinking" block shows for one stage. Built either from live events or from the steps stored with an answer.
export type StepView = { name: string; part: number; running: boolean; seconds?: number; detail?: string; startedAt?: number; tokens?: Tokens; live?: number }

const LABELS: Record<string, string> = {
  plan: 'Reading your question',
  memory: 'Using the conversation so far',
  sql: 'Writing and running the SQL',
  format: 'Choosing how to show the result',
  chart: 'Drawing the chart',
  summary: 'Writing the answer',
  combine: 'Combining the answers',
}

export const stepLabel = (name: string) => LABELS[name] ?? name

export const totalTokens = (t: Tokens) => t.prompt + t.completion

export function fromStored(steps: StoredStep[]): StepView[] {
  return steps.map((s) => ({
    name: s.step,
    part: s.part,
    running: false,
    seconds: s.seconds,
    detail: s.attempts && s.attempts > 1 ? `${s.attempts} attempts` : undefined,
    tokens: s.tokens,
  }))
}

// What the page knows while the answer is being produced.
export type LiveState = { steps: StepView[]; text: string; format: string | null; startedAt: number; pieces: number }

// `pieces` counts the streamed chunks of the answer: about one token each, shown while the real count is not yet known.
export const newLive = (): LiveState => ({ steps: [], text: '', format: null, startedAt: Date.now(), pieces: 0 })

export function applyEvent(live: LiveState, event: StreamEvent): LiveState {
  if (event.type === 'delta') return { ...live, text: live.text + event.text, pieces: live.pieces + 1 }
  if (event.type === 'live') {
    const steps = live.steps.map((s) => (s.name === event.name && s.part === event.part && s.running ? { ...s, live: event.prompt + event.completion } : s))
    return { ...live, steps }
  }
  if (event.type === 'tokens') {
    const steps = live.steps.map((s) => (s.name === event.name && s.part === event.part && s.running ? { ...s, tokens: event.tokens, live: undefined } : s))
    return { ...live, steps }
  }
  if (event.type !== 'step') return live
  if (event.status === 'start') {
    return { ...live, steps: [...live.steps, { name: event.name, part: event.part, running: true, startedAt: Date.now() }] }
  }
  const steps = live.steps.map((s) => (s.name === event.name && s.part === event.part && s.running ? { ...s, running: false, seconds: (Date.now() - (s.startedAt ?? Date.now())) / 1000, tokens: event.tokens ?? undefined } : s))
  return { ...live, steps, format: event.name === 'format' ? (event.info?.format ?? live.format) : live.format }
}
