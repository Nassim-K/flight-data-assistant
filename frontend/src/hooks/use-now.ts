import { useEffect, useState } from 'react'

/** The current time, refreshed every `intervalMs` while `active`: lets a counter tick without any server event. */
export function useNow(active: boolean, intervalMs = 100) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!active) return
    const timer = setInterval(() => setNow(Date.now()), intervalMs)
    return () => clearInterval(timer)
  }, [active, intervalMs])
  return now
}
