import { ArrowUpIcon, SquareIcon } from 'lucide-react'
import { useState } from 'react'

import { CopyButton } from '@/components/copy-button'
import { Bubble, BubbleContent } from '@/components/ui/bubble'
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupTextarea } from '@/components/ui/input-group'
import { Message, MessageContent } from '@/components/ui/message'
import {
  MessageScroller,
  MessageScrollerButton,
  MessageScrollerContent,
  MessageScrollerItem,
  MessageScrollerProvider,
  MessageScrollerViewport,
} from '@/components/ui/message-scroller'
import { LiveAssistantMessage, StoredAssistantMessage } from '@/components/assistant-message'
import type { Message as ChatMessage } from '@/lib/api'
import type { LiveState } from '@/lib/steps'

type Props = {
  messages: ChatMessage[]
  live: LiveState | null
  busy: boolean
  onSend: (text: string) => void
  onStop: () => void
  onRate: (messageId: number, rating: 'good' | 'bad' | null, comment?: string) => void
  onInspect: (message: ChatMessage) => void
}

export function ChatView({ messages, live, busy, onSend, onStop, onRate, onInspect }: Props) {
  const [draft, setDraft] = useState('')

  function submit() {
    const text = draft.trim()
    if (!text || busy) return
    setDraft('')
    onSend(text)
  }

  // The scrolling area spans the whole panel (the wheel works anywhere in it); only its content and the input are centred.
  return (
    <div className="flex h-full w-full flex-col gap-4 pb-4">
      <MessageScrollerProvider autoScroll>
        <MessageScroller>
          <MessageScrollerViewport>
            <MessageScrollerContent className="mx-auto w-full max-w-3xl px-4 py-6">
              {messages.length === 0 && !live && (
                <p className="m-auto text-muted-foreground">Ask anything about US flights, January 2025.</p>
              )}
              {messages.map((m, i) => (
                // The user's message is the scroll anchor: a new question settles near the top while the reply streams below it.
                <MessageScrollerItem key={m.id} messageId={String(m.id)} scrollAnchor={m.role === 'user' && i === messages.length - 1}>
                  {m.role === 'user' ? (
                    <Message align="end" className="group/user">
                      <MessageContent>
                        <Bubble align="end" variant="muted">
                          <BubbleContent className="whitespace-pre-wrap">{m.text}</BubbleContent>
                        </Bubble>
                        <div className="flex justify-end opacity-0 transition-opacity group-hover/user:opacity-100 focus-within:opacity-100">
                          <CopyButton small text={m.text} label="Copy question" />
                        </div>
                      </MessageContent>
                    </Message>
                  ) : (
                    <StoredAssistantMessage message={m} onRate={onRate} onInspect={onInspect} />
                  )}
                </MessageScrollerItem>
              ))}
              {live && (
                <MessageScrollerItem messageId="live">
                  <LiveAssistantMessage live={live} />
                </MessageScrollerItem>
              )}
            </MessageScrollerContent>
          </MessageScrollerViewport>
          <MessageScrollerButton />
        </MessageScroller>
      </MessageScrollerProvider>

      <div className="mx-auto w-full max-w-3xl px-4">
        <InputGroup className="rounded-2xl">
          <InputGroupTextarea
            value={draft}
            placeholder="Ask about flights…"
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                submit()
              }
            }}
          />
          <InputGroupAddon align="block-end">
            {busy ? (
              <InputGroupButton className="ml-auto rounded-full" variant="default" size="icon-sm" onClick={onStop}>
                <SquareIcon className="fill-current" />
                <span className="sr-only">Stop</span>
              </InputGroupButton>
            ) : (
              <InputGroupButton className="ml-auto rounded-full" variant="default" size="icon-sm" disabled={!draft.trim()} onClick={submit}>
                <ArrowUpIcon />
                <span className="sr-only">Send</span>
              </InputGroupButton>
            )}
          </InputGroupAddon>
        </InputGroup>
      </div>
    </div>
  )
}
