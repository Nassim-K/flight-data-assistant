import { ListTreeIcon, ThumbsDownIcon, ThumbsUpIcon } from 'lucide-react'
import { useState } from 'react'

import { CopyButton } from '@/components/copy-button'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import type { Message } from '@/lib/api'

type Props = {
  message: Message
  onRate: (messageId: number, rating: 'good' | 'bad' | null, comment?: string) => void
  onInspect?: () => void // opens the trace panel
  rateable?: boolean // false for an answer the user stopped
}

// Thumbs under an answer. A thumbs down opens a short optional comment, the most useful part of a /bad.
export function FeedbackBar({ message, onRate, onInspect, rateable = true }: Props) {
  const [asking, setAsking] = useState(false)
  const [comment, setComment] = useState('')

  function toggle(rating: 'good' | 'bad') {
    if (message.rating === rating) {
      setAsking(false)
      onRate(message.id, null)
    } else if (rating === 'bad') {
      setAsking(true)
      onRate(message.id, 'bad')
    } else {
      setAsking(false)
      onRate(message.id, 'good')
    }
  }

  function sendComment() {
    onRate(message.id, 'bad', comment.trim())
    setAsking(false)
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex gap-1">
        {message.text && <CopyButton text={message.text} label="Copy answer" />}
        {rateable && (
          <>
            <Button variant="ghost" size="icon-sm" aria-pressed={message.rating === 'good'} onClick={() => toggle('good')}>
              <ThumbsUpIcon className={message.rating === 'good' ? 'fill-current' : ''} />
              <span className="sr-only">Good answer</span>
            </Button>
            <Button variant="ghost" size="icon-sm" aria-pressed={message.rating === 'bad'} onClick={() => toggle('bad')}>
              <ThumbsDownIcon className={message.rating === 'bad' ? 'fill-current' : ''} />
              <span className="sr-only">Bad answer</span>
            </Button>
          </>
        )}
        {onInspect && (
          <Button variant="ghost" size="sm" className="gap-1.5 text-muted-foreground" onClick={onInspect}>
            <ListTreeIcon /> Trace
          </Button>
        )}
      </div>
      {asking && (
        <form
          className="flex max-w-md gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            sendComment()
          }}
        >
          <Input autoFocus value={comment} onChange={(e) => setComment(e.target.value)} placeholder="What went wrong? (optional)" />
          <Button type="submit" size="sm">
            Send
          </Button>
        </form>
      )}
      {!asking && message.rating === 'bad' && message.comment && <p className="text-xs text-muted-foreground">Your comment: {message.comment}</p>}
    </div>
  )
}
