import { LoaderCircleIcon, PencilIcon, PlusIcon, Trash2Icon } from 'lucide-react'
import { useState } from 'react'

import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuAction,
  SidebarMenuButton,
  SidebarMenuItem,
} from '@/components/ui/sidebar'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import type { Chat } from '@/lib/api'

type Props = {
  chats: Chat[]
  activeId: string | null
  runningIds: string[] // chats that are producing an answer
  onSelect: (id: string) => void
  onNew: () => void
  onDelete: (id: string) => void
  onRename: (id: string, title: string) => void
}

export function ChatSidebar({ chats, activeId, runningIds, onSelect, onNew, onDelete, onRename }: Props) {
  const [editing, setEditing] = useState<string | null>(null)

  function finish(chat: Chat, title: string) {
    setEditing(null)
    if (title.trim() && title.trim() !== chat.title) onRename(chat.id, title.trim())
  }

  return (
    <Sidebar>
      <SidebarHeader>
        <Button variant="outline" className="w-full justify-start gap-2" onClick={onNew}>
          <PlusIcon /> New chat
        </Button>
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupLabel>Chats</SidebarGroupLabel>
          <SidebarMenu>
            {chats.map((chat) => (
              <SidebarMenuItem key={chat.id}>
                {editing === chat.id ? (
                  <Input
                    autoFocus
                    defaultValue={chat.title}
                    className="h-8"
                    onFocus={(e) => e.target.select()} // typing replaces the old title
                    onBlur={(e) => finish(chat, e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') finish(chat, e.currentTarget.value)
                      if (e.key === 'Escape') setEditing(null)
                    }}
                  />
                ) : (
                  <>
                    <SidebarMenuButton isActive={chat.id === activeId} onClick={() => onSelect(chat.id)} onDoubleClick={() => setEditing(chat.id)}>
                      <span className="truncate">{chat.title}</span>
                      {runningIds.includes(chat.id) && <LoaderCircleIcon className="ml-auto size-3.5 shrink-0 animate-spin text-muted-foreground" />}
                    </SidebarMenuButton>
                    <SidebarMenuAction showOnHover className="right-8" onClick={() => setEditing(chat.id)}>
                      <PencilIcon />
                      <span className="sr-only">Rename chat</span>
                    </SidebarMenuAction>
                    <SidebarMenuAction showOnHover onClick={() => onDelete(chat.id)}>
                      <Trash2Icon />
                      <span className="sr-only">Delete chat</span>
                    </SidebarMenuAction>
                  </>
                )}
              </SidebarMenuItem>
            ))}
          </SidebarMenu>
        </SidebarGroup>
      </SidebarContent>
    </Sidebar>
  )
}
