import { useEffect, useRef, useState } from 'react'

import { ChatSidebar } from '@/components/chat-sidebar'
import { ChatView } from '@/components/chat-view'
import { ThemeToggle } from '@/components/theme-toggle'
import { TracePanel } from '@/components/trace-panel'
import { SidebarInset, SidebarProvider, SidebarTrigger } from '@/components/ui/sidebar'
import { TooltipProvider } from '@/components/ui/tooltip'
import { createChat, deleteChat, getChat, listChats, rateMessage, renameChat, stopChat, streamMessage } from '@/lib/api'
import type { Chat, Message } from '@/lib/api'
import { applyEvent, newLive } from '@/lib/steps'
import type { LiveState } from '@/lib/steps'

export default function App() {
  const [chats, setChats] = useState<Chat[]>([])
  const [activeId, setActiveId] = useState<string | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  // Answers being produced, one per chat: switching chats must not mix them up, and each keeps running in the background.
  const [runs, setRuns] = useState<Record<string, LiveState>>({})
  const [inspected, setInspected] = useState<Message | null>(null) // answer whose trace is open in the right panel
  // Event callbacks outlive the render that created them, so they read the displayed chat from a ref.
  const activeRef = useRef<string | null>(null)

  const live = activeId ? (runs[activeId] ?? null) : null
  const busy = live !== null

  // On first display: load the list of chats.
  useEffect(() => {
    listChats().then(setChats)
  }, [])

  function select(id: string | null) {
    activeRef.current = id
    setActiveId(id)
    setInspected(null)
  }

  async function open(id: string) {
    select(id)
    const chat = await getChat(id)
    if (activeRef.current === id) setMessages(chat.messages) // ignore a slow answer for a chat we already left
  }

  function newChat() {
    select(null)
    setMessages([])
  }

  async function remove(id: string) {
    await deleteChat(id)
    setChats(await listChats())
    if (id === activeId) newChat()
  }

  async function rename(id: string, title: string) {
    const updated = await renameChat(id, title)
    setChats((current) => current.map((c) => (c.id === id ? updated : c)))
  }

  async function rate(messageId: number, rating: 'good' | 'bad' | null, comment = '') {
    if (!activeId) return
    const updated = await rateMessage(activeId, messageId, rating, comment)
    setMessages((current) => current.map((m) => (m.id === messageId ? { ...m, rating: updated.rating, comment: updated.comment } : m)))
  }

  const endRun = (id: string) =>
    setRuns((current) => {
      const { [id]: _finished, ...others } = current
      return others
    })

  // "/good" or "/bad optional comment" rates the last answer instead of asking a question.
  function rateByCommand(text: string): boolean {
    const match = text.trim().match(/^\/(good|bad)\b\s*(.*)$/is)
    if (!match) return false
    const target = [...messages].reverse().find((m) => m.role === 'assistant' && m.id > 0 && m.payload && !m.payload.stopped)
    if (target) rate(target.id, match[1].toLowerCase() as 'good' | 'bad', match[2].trim())
    else setMessages((current) => [...current, { id: -Date.now(), role: 'assistant', text: 'No answer to rate yet.', payload: null }])
    return true
  }

  async function send(text: string) {
    if (rateByCommand(text)) return
    let id = activeId
    try {
      // A chat only exists once its first message is sent.
      if (!id) {
        const created = await createChat()
        id = created.id
        setChats((current) => [created, ...current]) // visible in the sidebar right away, so it can be reopened while it works
      }
      select(id)
      setMessages((current) => [...current, { id: -Date.now(), role: 'user', text, payload: null }])
      setRuns((current) => ({ ...current, [id!]: newLive() }))
      let titled = false
      await streamMessage(id, text, (event) => {
        if (event.type === 'step' && !titled) {
          titled = true // the server has stored the message and its provisional title by now
          listChats().then(setChats)
        }
        if (event.type === 'done') {
          // Only draw the answer if its chat is still the one on screen; otherwise it is loaded from the server when reopened.
          if (activeRef.current === id) {
            setMessages((current) => (current.some((m) => m.id === event.message.id) ? current : [...current, event.message]))
          }
          endRun(id!) // the title may still be on its way, but the next question can be sent
        } else if (event.type === 'title') {
          setChats((current) => current.map((c) => (c.id === id ? { ...c, title: event.title } : c)))
        } else if (event.type === 'error') {
          throw new Error(event.error)
        } else {
          setRuns((current) => (id! in current ? { ...current, [id!]: applyEvent(current[id!], event) } : current))
        }
      })
    } catch (error) {
      if (id && activeRef.current === id) {
        setMessages((current) => [...current, { id: -Date.now(), role: 'assistant', text: `Error: ${error}`, payload: null }])
      }
    } finally {
      if (id) endRun(id)
      setChats(await listChats())
    }
  }

  const stop = () => {
    if (activeId) stopChat(activeId)
  }

  return (
    <TooltipProvider>
      <SidebarProvider>
        <ChatSidebar chats={chats} activeId={activeId} runningIds={Object.keys(runs)} onSelect={open} onNew={newChat} onDelete={remove} onRename={rename} />
        <SidebarInset className="h-svh min-w-0 flex-row overflow-hidden">
          <div className="flex min-w-0 flex-1 flex-col">
            <header className="flex h-12 shrink-0 items-center gap-2 px-3">
              <SidebarTrigger />
              <span className="text-sm font-medium">{chats.find((c) => c.id === activeId)?.title ?? 'New chat'}</span>
              <div className="ml-auto">
                <ThemeToggle />
              </div>
            </header>
            <div className="min-h-0 flex-1">
              <ChatView messages={messages} live={live} busy={busy} onSend={send} onStop={stop} onRate={rate} onInspect={setInspected} />
            </div>
          </div>
          {inspected?.payload?.trace && <TracePanel trace={inspected.payload.trace} parts={inspected.payload.parts} onClose={() => setInspected(null)} />}
        </SidebarInset>
      </SidebarProvider>
    </TooltipProvider>
  )
}
