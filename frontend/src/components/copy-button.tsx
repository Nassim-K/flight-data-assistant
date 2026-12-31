import { CheckIcon, CopyIcon } from 'lucide-react'
import { useState } from 'react'

import { Button } from '@/components/ui/button'

// Copies `text` to the clipboard and shows a check for a moment.
export function CopyButton({ text, label = 'Copy', small = false }: { text: string; label?: string; small?: boolean }) {
  const [done, setDone] = useState(false)
  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setDone(true)
      setTimeout(() => setDone(false), 1500)
    } catch {
      // clipboard blocked: nothing to do
    }
  }
  return (
    <Button variant="ghost" size={small ? 'icon-xs' : 'icon-sm'} className="text-muted-foreground" onClick={copy}>
      {done ? <CheckIcon /> : <CopyIcon />}
      <span className="sr-only">{label}</span>
    </Button>
  )
}
