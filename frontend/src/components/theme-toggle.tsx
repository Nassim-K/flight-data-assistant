import { MoonIcon, SunIcon } from 'lucide-react'
import { useState } from 'react'

import { Button } from '@/components/ui/button'

// The "dark" class on <html> switches every shadcn colour variable (see the .dark block in index.css).
export function ThemeToggle() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains('dark'))

  function toggle() {
    const next = !dark
    document.documentElement.classList.toggle('dark', next)
    try {
      localStorage.setItem('theme', next ? 'dark' : 'light')
    } catch {
      // private mode: the choice just is not remembered
    }
    setDark(next)
  }

  return (
    <Button variant="ghost" size="icon" onClick={toggle}>
      {dark ? <SunIcon /> : <MoonIcon />}
      <span className="sr-only">Switch to {dark ? 'light' : 'dark'} theme</span>
    </Button>
  )
}
