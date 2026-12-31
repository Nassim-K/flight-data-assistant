import { ChevronRightIcon, CopyIcon, DatabaseIcon, LayersIcon, ShieldCheckIcon, SparklesIcon, WrenchIcon, XIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { CodeBlock, CodeBlockContent, CodeBlockCopyButton } from '@/components/ui/code-block'
import type { Part, Span, TraceTree } from '@/lib/api'

const ICONS = { stage: LayersIcon, llm: SparklesIcon, sql: DatabaseIcon, db: DatabaseIcon, check: ShieldCheckIcon, tool: WrenchIcon }

const duration = (seconds: number) => (seconds < 0.1 ? `${Math.round(seconds * 1000)} ms` : `${seconds.toFixed(1)} s`)
const pretty = (value: unknown) => (typeof value === 'string' ? value : JSON.stringify(value, null, 2))
const isEmpty = (value: unknown) => value == null || (typeof value === 'object' && Object.keys(value).length === 0)

type ChatMessage = { role: string; content: string }
const isMessages = (value: unknown): value is ChatMessage[] =>
  Array.isArray(value) && value.length > 0 && value.every((m) => m && typeof m === 'object' && 'role' in m && 'content' in m)

function Code({ children }: { children: string }) {
  return (
    <div className="group/code relative">
      <CodeBlock size="sm">
        <CodeBlockContent wrap className="max-h-64">
          {children}
        </CodeBlockContent>
      </CodeBlock>
      <div className="absolute top-1 right-1 opacity-0 transition-opacity group-hover/code:opacity-100">
        <CodeBlockCopyButton value={children} />
      </div>
    </div>
  )
}

const isPrimitive = (v: unknown) => v === null || ['string', 'number', 'boolean'].includes(typeof v)
const isPrimitiveList = (v: unknown): v is unknown[] => Array.isArray(v) && v.every(isPrimitive)
const isFlat = (value: unknown): value is Record<string, unknown> =>
  !!value && typeof value === 'object' && !Array.isArray(value) && Object.values(value).every((v) => isPrimitive(v) || isPrimitiveList(v))
const show = (v: unknown) => (Array.isArray(v) ? (v.length ? v.join(', ') : '(none)') : String(v))

// Small objects read better as "key  value" lines than as a JSON block.
function Facts({ value }: { value: Record<string, unknown> }) {
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-sm">
      {Object.entries(value).map(([key, v]) => (
        <div key={key} className="contents">
          <dt className="text-muted-foreground">{key}</dt>
          <dd className="min-w-0 break-words">{show(v)}</dd>
        </div>
      ))}
    </dl>
  )
}

function Value({ value }: { value: unknown }) {
  if (isPrimitiveList(value)) return <p className="text-sm">{show(value)}</p>
  return isFlat(value) ? <Facts value={value} /> : <Code>{pretty(value)}</Code>
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <p className="text-xs font-medium text-muted-foreground">{title}</p>
      {children}
    </div>
  )
}

// A model call: the conversation that was sent (each message foldable) and the reply.
function Prompt({ messages }: { messages: ChatMessage[] }) {
  return (
    <div className="flex flex-col gap-1.5">
      {messages.map((m, i) => (
        <details key={i} open={i === messages.length - 1} className="rounded-md border">
          <summary className="cursor-pointer select-none px-2 py-1 text-xs">
            <Badge variant="outline">{m.role}</Badge> <span className="text-muted-foreground">{m.content.slice(0, 70).replace(/\s+/g, ' ')}…</span>
          </summary>
          <div className="border-t p-1.5">
            <Code>{m.content}</Code>
          </div>
        </details>
      ))}
    </div>
  )
}

function Details({ span }: { span: Span }) {
  const tokens = span.meta.tokens as { prompt: number; completion: number } | undefined
  // The pipeline part number is noise on every stage; show it only when the message was split.
  const chips = Object.entries(span.meta).filter(([key, value]) => key !== 'tokens' && !isEmpty(value) && typeof value !== 'object' && !(key === 'part' && value === 1))
  const otherMeta = Object.entries(span.meta).filter(([key, value]) => key !== 'tokens' && typeof value === 'object' && !isEmpty(value))
  return (
    <div className="flex flex-col gap-3 py-2">
      {(chips.length > 0 || tokens) && (
        <div className="flex flex-wrap gap-1.5">
          {chips.map(([key, value]) => (
            <Badge key={key} variant="secondary">
              {key}: {String(value).slice(0, 80)}
            </Badge>
          ))}
          {tokens && <Badge variant="secondary">tokens: {tokens.prompt} in · {tokens.completion} out</Badge>}
        </div>
      )}
      {span.error && <p className="text-sm text-destructive">{span.error}</p>}
      {otherMeta.map(([key, value]) => (
        <Section key={key} title={key}>
          <Code>{pretty(value)}</Code>
        </Section>
      ))}
      {!isEmpty(span.input) && (
        <Section title={span.kind === 'llm' ? 'Prompt' : 'Input'}>
          {isMessages(span.input) ? <Prompt messages={span.input} /> : <Value value={span.input} />}
        </Section>
      )}
      {!isEmpty(span.output) && (
        <Section title={span.kind === 'llm' ? 'Response' : 'Output'}>
          <Value value={span.output} />
        </Section>
      )}
    </div>
  )
}

const hasDetails = (span: Span) => span.error || !isEmpty(span.input) || !isEmpty(span.output) || !isEmpty(span.meta)

// One row of the tree: icon, name, a bar placed on the time axis (waterfall) and the duration. It unfolds to its details and children.
function SpanNode({ span, total, depth }: { span: Span; total: number; depth: number }) {
  const Icon = ICONS[span.kind] ?? WrenchIcon
  const foldable = hasDetails(span) || span.children.length > 0
  const left = (span.start / total) * 100
  const width = Math.max((span.seconds / total) * 100, 1)
  return (
    <details open={depth === 0} className="group/node">
      <summary
        className={`flex cursor-pointer list-none items-center gap-2 rounded-md px-1.5 py-1 text-sm hover:bg-muted ${span.error ? 'text-destructive' : ''}`}
      >
        <ChevronRightIcon className={`size-3.5 shrink-0 transition-transform group-open/node:rotate-90 ${foldable ? '' : 'invisible'}`} />
        <Icon className="size-4 shrink-0 text-muted-foreground" />
        <span className="min-w-0 flex-1 truncate">{span.name}</span>
        <span className="relative hidden h-1.5 w-20 shrink-0 rounded-full bg-muted sm:block">
          <span className="absolute h-full rounded-full bg-primary/70" style={{ left: `${left}%`, width: `${Math.min(width, 100 - left)}%` }} />
        </span>
        <span className="w-14 shrink-0 text-right text-xs tabular-nums text-muted-foreground">{duration(span.seconds)}</span>
      </summary>
      <div className="ml-3 border-l pl-3">
        {hasDetails(span) && <Details span={span} />}
        {span.children.map((child) => (
          <SpanNode key={child.id} span={child} total={total} depth={depth + 1} />
        ))}
      </div>
    </details>
  )
}

function countSpans(spans: Span[]): number {
  return spans.reduce((n, s) => n + 1 + countSpans(s.children), 0)
}

export function TracePanel({ trace, parts, onClose }: { trace: TraceTree; parts: Part[]; onClose: () => void }) {
  const total = Math.max(trace.seconds, 0.001)
  return (
    <aside className="fixed inset-0 z-50 flex flex-col bg-background md:static md:z-auto min-w-0 overflow-hidden md:w-[34rem] md:shrink-0 md:border-l">
      <header className="flex h-12 shrink-0 items-center gap-2 border-b px-3">
        <span className="text-sm font-medium">Trace</span>
        <span className="text-xs text-muted-foreground">
          {duration(trace.seconds)} · {countSpans(trace.spans)} steps · {trace.id}
        </span>
        <div className="ml-auto flex gap-1">
          <Button variant="ghost" size="icon-sm" onClick={() => navigator.clipboard.writeText(JSON.stringify(trace, null, 2))}>
            <CopyIcon />
            <span className="sr-only">Copy trace as JSON</span>
          </Button>
          <Button variant="ghost" size="icon-sm" onClick={onClose}>
            <XIcon />
            <span className="sr-only">Close trace</span>
          </Button>
        </div>
      </header>
      <div className="min-h-0 flex-1 overflow-x-hidden overflow-y-auto p-2">
        {parts.filter((p) => p.sql).map((p, i) => (
          <div key={i} className="mb-2 border-b pb-2">
            <div className="mb-1 flex items-center justify-between px-1 text-xs font-medium">
              <span>{parts.length > 1 ? `Final SQL (question ${i + 1})` : 'Final SQL'}</span>
              <span className="font-normal text-muted-foreground">{p.entities?.length ? p.entities.join(', ') : ''}</span>
            </div>
            <Code>{p.sql}</Code>
          </div>
        ))}
        {trace.spans.map((span) => (
          <SpanNode key={span.id} span={span} total={total} depth={0} />
        ))}
      </div>
    </aside>
  )
}
