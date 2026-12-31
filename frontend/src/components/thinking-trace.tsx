import { CheckIcon, LoaderCircleIcon } from 'lucide-react'
import { useEffect, useState } from 'react'

import {
  Trace,
  TraceCollapsible,
  TraceCollapsibleContent,
  TraceCollapsibleTrigger,
  TraceIcon,
  TraceLine,
  TraceTitle,
} from '@/components/ui/trace'
import { useNow } from '@/hooks/use-now'
import { stepLabel, totalTokens } from '@/lib/steps'
import type { StepView } from '@/lib/steps'

// "Thinking…" while the pipeline works (the clock and the token count move live), then a folded summary line that opens to the list of stages.
export function ThinkingTrace({ steps, running, startedAt }: { steps: StepView[]; running: boolean; startedAt?: number }) {
  const [open, setOpen] = useState(running)
  const now = useNow(running)
  useEffect(() => {
    if (!running) setOpen(false) // fold when the answer is complete
  }, [running])

  // A running stage shows its elapsed time; tokens are counted live (~ = estimate until the call ends).
  const secondsOf = (s: StepView) => (s.running && s.startedAt ? (now - s.startedAt) / 1000 : s.seconds)
  const tokensOf = (s: StepView) => (s.tokens ? totalTokens(s.tokens) : 0) + (s.running ? (s.live ?? 0) : 0)

  const total = running && startedAt ? (now - startedAt) / 1000 : steps.reduce((sum, s) => sum + (s.seconds ?? 0), 0)
  const allTokens = steps.reduce((sum, s) => sum + tokensOf(s), 0)
  const tokenText = allTokens ? ` · ${running ? '~' : ''}${allTokens.toLocaleString('en')} tokens` : ''
  const summary = running ? `Thinking… ${total.toFixed(1)} s${tokenText}` : `Thought for ${total.toFixed(1)} s · ${steps.length} steps${tokenText}`

  return (
    <Trace>
      <TraceCollapsible open={open} onOpenChange={setOpen}>
        <TraceCollapsibleTrigger>
          <TraceLine status={running ? 'running' : undefined}>
            <TraceIcon>{running ? <LoaderCircleIcon className="animate-spin" /> : <CheckIcon />}</TraceIcon>
            <TraceTitle>{summary}</TraceTitle>
          </TraceLine>
        </TraceCollapsibleTrigger>
        <TraceCollapsibleContent keepMounted>
          <Trace>
            {steps.map((s, i) => (
              <TraceLine key={i} status={s.running ? 'running' : undefined}>
                <TraceIcon>{s.running ? <LoaderCircleIcon className="animate-spin" /> : <CheckIcon />}</TraceIcon>
                <TraceTitle>
                  {stepLabel(s.name)}
                  {s.part > 1 ? ` (question ${s.part})` : ''}
                </TraceTitle>
                {secondsOf(s) !== undefined && (
                  <span className="text-xs tabular-nums">
                    {secondsOf(s)!.toFixed(1)} s
                    {tokensOf(s) > 0 && (
                      <span title={s.tokens ? `${s.tokens.prompt} in · ${s.tokens.completion} out` : 'streamed so far'}>
                        {' '}
                        · {s.running ? '~' : ''}
                        {tokensOf(s).toLocaleString('en')} tokens
                      </span>
                    )}
                    {s.detail ? ` · ${s.detail}` : ''}
                  </span>
                )}
              </TraceLine>
            ))}
          </Trace>
        </TraceCollapsibleContent>
      </TraceCollapsible>
    </Trace>
  )
}
