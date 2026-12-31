import { FeedbackBar } from '@/components/feedback-bar'
import { Markdown } from '@/components/markdown'
import { ResultView } from '@/components/result-view'
import { ThinkingTrace } from '@/components/thinking-trace'
import { Skeleton } from '@/components/ui/skeleton'
import type { Message } from '@/lib/api'
import { fromStored } from '@/lib/steps'
import type { LiveState } from '@/lib/steps'

// Placeholder shapes shown while something is still being produced.
const TextSkeleton = () => (
  <div className="flex flex-col gap-2">
    <Skeleton className="h-4 w-4/5" />
    <Skeleton className="h-4 w-3/5" />
    <Skeleton className="h-4 w-2/5" />
  </div>
)

export function LiveAssistantMessage({ live }: { live: LiveState }) {
  return (
    <div className="flex w-full flex-col gap-3">
      <ThinkingTrace steps={live.steps} running startedAt={live.startedAt} />
      {live.text ? <Markdown>{live.text}</Markdown> : <TextSkeleton />}
      {live.format === 'chart' && <Skeleton className="h-48 w-full rounded-xl" />}
      {live.format === 'table' && <Skeleton className="h-32 w-full rounded-xl" />}
    </div>
  )
}

type RateFn = (messageId: number, rating: 'good' | 'bad' | null, comment?: string) => void

export function StoredAssistantMessage({ message, onRate, onInspect }: { message: Message; onRate: RateFn; onInspect: (message: Message) => void }) {
  const payload = message.payload
  return (
    <div className="flex w-full flex-col gap-3">
      {payload && payload.steps.length > 0 && <ThinkingTrace steps={fromStored(payload.steps)} running={false} />}
      {message.text && <Markdown>{message.text}</Markdown>}
      {payload?.stopped && <p className="text-sm text-muted-foreground">■ Stopped</p>}
      {payload?.parts.map((part, i) => <ResultView key={i} part={part} showSql={!payload.trace} />)}
      {message.id > 0 && payload && (
        <FeedbackBar message={message} onRate={onRate} rateable={!payload.stopped} onInspect={payload.trace ? () => onInspect(message) : undefined} />
      )}
    </div>
  )
}
