"use client"

import { useEffect, useState, useSyncExternalStore, type ReactNode } from "react"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { useFormStatus } from "react-dom"
import { LogOut, PanelLeft, PanelLeftClose, Plus } from "lucide-react"
import { cn } from "cn"
import { Mark } from "@/components/site/mark"
import { ResearchPoolProvider } from "@/components/workspace/research-pool"
import { signOut } from "@/lib/auth/actions"
import { formatTokens, statusWord } from "@/lib/research/copy"
import { selectWorkspace } from "@/lib/research/workspace-actions"
import type {
  ChatSummary,
  InvestigationSummary,
  ResearchPool,
  WorkspaceAccount,
} from "@/lib/research/types"

const linkClass =
  "rounded-xl focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"

const SIDEBAR_KEY = "eurepraxis-sidebar"

function sidebarCollapsed(): boolean {
  return window.localStorage.getItem(SIDEBAR_KEY) === "closed"
}

function subscribeSidebar(onChange: () => void) {
  window.addEventListener(SIDEBAR_KEY, onChange)
  return () => window.removeEventListener(SIDEBAR_KEY, onChange)
}

function sidebarOpenOnServer() {
  return false
}

function writeSidebar(collapsed: boolean) {
  window.localStorage.setItem(SIDEBAR_KEY, collapsed ? "closed" : "open")
  window.dispatchEvent(new Event(SIDEBAR_KEY))
}

export function Shell({
  account,
  pools,
  active,
  investigations,
  chats,
  offline,
  children,
}: {
  account: WorkspaceAccount | null
  pools: ResearchPool[]
  active: ResearchPool | null
  investigations: InvestigationSummary[]
  chats: ChatSummary[]
  offline: boolean
  children: ReactNode
}) {
  const pathname = usePathname()
  const [open, setOpen] = useState(false)
  const collapsed = useSyncExternalStore(subscribeSidebar, sidebarCollapsed, sidebarOpenOnServer)
  const [menuPath, setMenuPath] = useState(pathname)
  if (menuPath !== pathname) {
    setMenuPath(pathname)
    setOpen(false)
  }
  const onHome = pathname === "/home"

  useEffect(() => {
    if (!open) return
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false)
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [open])

  return (
    <ResearchPoolProvider pool={active}>
    <div className="flex h-dvh overflow-hidden bg-paper text-ink">
      <aside
        id="workspace-rail"
        className={cn(
          "sticky top-0 hidden h-dvh shrink-0 flex-col border-r border-hairline transition-[width] duration-200 motion-reduce:transition-none md:flex",
          collapsed ? "w-16" : "w-[248px]",
        )}
      >
        <SidebarHead
          onHome={onHome}
          collapsed={collapsed}
          onToggle={() => writeSidebar(!collapsed)}
        />
        <div className={cn("min-h-0 flex-1 overflow-y-auto pb-3", collapsed ? "px-2" : "px-3")}>
          <ChatList chats={chats} pathname={pathname} compact={collapsed} />
          <InvestigationList investigations={investigations} pathname={pathname} compact={collapsed} />
        </div>
        <AccountFoot account={account} pools={pools} active={active} collapsed={collapsed} />
      </aside>

      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between gap-3 border-b border-hairline px-4 py-3 md:hidden">
          <Link href="/home" className={cn("flex items-center gap-2", linkClass)}>
            <Mark className="size-7 rounded-[8px] text-[12px]" />
            <span className="text-[15px] font-semibold tracking-tight">Eurepraxis</span>
          </Link>
          <div className="flex items-center gap-2">
            <form action={signOut}>
              <button
                type="submit"
                className={cn("inline-flex h-11 items-center px-3 text-[13px] text-quiet hover:text-ink", linkClass)}
              >
                Sign out
              </button>
            </form>
            <button
              type="button"
              className={cn(
                "inline-flex h-11 items-center rounded-full px-3 text-[13px] text-quiet hover:bg-surface hover:text-ink",
                linkClass,
              )}
              aria-expanded={open}
              aria-controls="workspace-menu"
              onClick={() => setOpen((value) => !value)}
            >
              Menu
            </button>
          </div>
        </header>
        {open ? (
          <div id="workspace-menu" className="max-h-[70dvh] overflow-y-auto border-b border-hairline px-3 py-3 md:hidden">
            <Link
              href="/home"
              aria-current={onHome ? "page" : undefined}
              className={cn(
                "mb-2 flex items-center gap-2 px-3 py-2 text-[14px]",
                linkClass,
                onHome
                  ? "bg-surface font-medium"
                  : "text-quiet hover:bg-surface/80 hover:text-ink",
              )}
            >
              <Plus aria-hidden strokeWidth={2} className="size-4" />
              New investigation
            </Link>
            <ChatList chats={chats} pathname={pathname} />
            <InvestigationList investigations={investigations} pathname={pathname} />
            <div className="mt-3 px-3">
              <WorkspaceSwitch pools={pools} activeId={active?.id} fieldId="workspace-switch-menu" />
              <PoolLink account={account} active={active} />
            </div>
          </div>
        ) : null}
        {offline ? (
          <p role="status" className="border-b border-hairline px-4 py-2 text-center text-[13px] text-quiet">
            The research service is not running.
          </p>
        ) : null}
        <main id="content" className="flex min-h-0 flex-1 flex-col overflow-hidden">
          {children}
        </main>
      </div>
    </div>
    </ResearchPoolProvider>
  )
}

function SidebarHead({
  onHome,
  collapsed,
  onToggle,
}: {
  onHome: boolean
  collapsed: boolean
  onToggle: () => void
}) {
  const toggle = (
    <button
      type="button"
      className={cn("grid size-11 shrink-0 place-items-center text-quiet hover:text-ink", linkClass)}
      aria-expanded={!collapsed}
      aria-controls="workspace-rail"
      aria-label={collapsed ? "Show the sidebar" : "Hide the sidebar"}
      onClick={onToggle}
    >
      {collapsed ? (
        <PanelLeft aria-hidden strokeWidth={2} className="size-4" />
      ) : (
        <PanelLeftClose aria-hidden strokeWidth={2} className="size-4" />
      )}
    </button>
  )
  if (collapsed) {
    return (
      <div className="flex flex-col items-center px-2 pt-3 pb-2">
        {toggle}
        <Link href="/home" aria-label="Eurepraxis home" className={cn("grid size-11 place-items-center", linkClass)}>
          <Mark className="size-7 rounded-[8px] text-[12px]" />
        </Link>
        <Link
          href="/home"
          aria-current={onHome ? "page" : undefined}
          aria-label="New investigation"
          className={cn(
            "grid size-11 place-items-center",
            linkClass,
            onHome ? "bg-surface text-ink" : "text-quiet hover:bg-surface/80 hover:text-ink",
          )}
        >
          <Plus aria-hidden strokeWidth={2} className="size-4" />
        </Link>
      </div>
    )
  }
  return (
    <div className="px-3 pt-4 pb-2">
      <div className="flex items-center justify-between gap-1 pr-1">
        <Link href="/home" className={cn("flex min-w-0 items-center gap-2.5 px-2 py-1", linkClass)}>
          <Mark />
          <span className="truncate text-[15px] font-semibold tracking-tight">Eurepraxis</span>
        </Link>
        {toggle}
      </div>
      <Link
        href="/home"
        aria-current={onHome ? "page" : undefined}
        className={cn(
          "mt-3 flex items-center gap-2 px-3 py-2 text-[14px]",
          linkClass,
          onHome
            ? "bg-surface font-medium shadow-[0_1px_2px_rgba(20,20,20,0.04)]"
            : "text-quiet hover:bg-surface/80 hover:text-ink",
        )}
      >
        <Plus aria-hidden strokeWidth={2} className="size-4" />
        New investigation
      </Link>
    </div>
  )
}

function ChatList({
  chats,
  pathname,
  compact = false,
}: {
  chats: ChatSummary[]
  pathname: string
  compact?: boolean
}) {
  if (chats.length === 0) return null
  return (
    <nav aria-label="Chats" className={compact ? "mb-2" : "mb-4"}>
      <p className={cn("px-3 pb-1 text-[11px] font-medium tracking-[0.12em] text-quiet uppercase", compact && "sr-only")}>
        Chats
      </p>
      <ul className="space-y-0.5">
        {chats.map((chat) => {
          const href = `/home/chat/${chat.chat_id}`
          const current = pathname === href
          const label = (chat.title?.trim() || chat.preview).trim() || "New chat"
          const detail = chat.research_id ? "Investigation started" : null
          return (
            <li key={chat.chat_id}>
              {compact ? (
                <Link
                  href={href}
                  aria-current={current ? "page" : undefined}
                  aria-label={detail ? `${label}. ${detail}` : label}
                  title={label}
                  className={cn(
                    "grid size-11 place-items-center text-[13px] font-medium",
                    linkClass,
                    current ? "bg-surface" : "hover:bg-surface/80",
                  )}
                >
                  {label.charAt(0).toUpperCase()}
                </Link>
              ) : (
                <Link
                  href={href}
                  aria-current={current ? "page" : undefined}
                  title={label}
                  className={cn(
                    "block px-3 py-2",
                    linkClass,
                    current
                      ? "bg-surface shadow-[0_1px_2px_rgba(20,20,20,0.04)]"
                      : "hover:bg-surface/80",
                  )}
                >
                  <span className="block truncate text-[13px] font-medium">{label}</span>
                  {detail ? (
                    <span className="mt-0.5 block truncate text-[12px] leading-5 text-quiet">
                      {detail}
                    </span>
                  ) : null}
                </Link>
              )}
            </li>
          )
        })}
      </ul>
    </nav>
  )
}

function InvestigationList({
  investigations,
  pathname,
  compact = false,
}: {
  investigations: InvestigationSummary[]
  pathname: string
  compact?: boolean
}) {
  return (
    <nav aria-label="Investigations">
      <p className={cn("px-3 pb-1 text-[11px] font-medium tracking-[0.12em] text-quiet uppercase", compact && "sr-only")}>
        Investigations
      </p>
      {investigations.length === 0 ? (
        <p className="px-3 py-2 text-[13px] leading-5 text-quiet">None yet.</p>
      ) : (
        <ul className="space-y-0.5">
          {investigations.map((item) => {
            const href = `/home/${item.research_id}`
            const current = pathname === href
            const settled =
              item.status === "complete" ||
              item.status === "failed" ||
              item.status === "cancelled"
            const detail = settled
              ? statusWord(item.status)
              : `${statusWord(item.status)} · ${item.estimate.label}`
            return (
              <li key={item.research_id}>
                {compact ? (
                  <Link
                    href={href}
                    aria-current={current ? "page" : undefined}
                    aria-label={`${item.seed}. ${detail}`}
                    title={item.seed}
                    className={cn(
                      "grid size-11 place-items-center text-[13px] font-medium",
                      linkClass,
                      current ? "bg-surface" : "hover:bg-surface/80",
                    )}
                  >
                    {item.seed.trim().charAt(0).toUpperCase() || "?"}
                  </Link>
                ) : (
                  <Link
                    href={href}
                    aria-current={current ? "page" : undefined}
                    title={item.seed}
                    className={cn(
                      "block px-3 py-2",
                      linkClass,
                      current
                        ? "bg-surface shadow-[0_1px_2px_rgba(20,20,20,0.04)]"
                        : "hover:bg-surface/80",
                    )}
                  >
                    <span className="block truncate text-[13px] font-medium">{item.seed}</span>
                    <span className="mt-0.5 block truncate text-[12px] leading-5 text-quiet">
                      {detail}
                    </span>
                  </Link>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </nav>
  )
}

function poolLine(active: ResearchPool | null, account: WorkspaceAccount | null): string {
  if (active) {
    return `${active.name} · ${active.plan} · ${formatTokens(active.tokens_remaining)} tokens`
  }
  if (account) return `${account.plan} · ${formatTokens(account.tokens_remaining)} tokens`
  return "Pool unread"
}

function WorkspaceSwitch({
  pools,
  activeId,
  fieldId,
}: {
  pools: ResearchPool[]
  activeId: string | undefined
  fieldId: string
}) {
  if (pools.length < 2 || !activeId) return null
  return (
    <form action={selectWorkspace} className="mb-2">
      <SwitchFields pools={pools} activeId={activeId} fieldId={fieldId} />
    </form>
  )
}

function SwitchFields({
  pools,
  activeId,
  fieldId,
}: {
  pools: ResearchPool[]
  activeId: string
  fieldId: string
}) {
  const { pending } = useFormStatus()
  return (
    <>
      <label htmlFor={fieldId} className="mb-1 block text-[12px] text-quiet">
        Workspace
      </label>
      <select
        id={fieldId}
        name="workspace_id"
        key={activeId}
        defaultValue={activeId}
        disabled={pending}
        aria-busy={pending}
        onChange={(event) => event.currentTarget.form?.requestSubmit()}
        className="h-11 w-full rounded-xl border border-hairline bg-paper px-2 text-[13px] text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
      >
        {pools.map((pool) => (
          <option key={pool.id} value={pool.id}>
            {pool.personal ? `${pool.name} (personal)` : pool.name}
          </option>
        ))}
      </select>
      {pending ? (
        <p role="status" className="sr-only">
          Switching workspace.
        </p>
      ) : null}
    </>
  )
}

function PoolLink({
  account,
  active,
}: {
  account: WorkspaceAccount | null
  active: ResearchPool | null
}) {
  return (
    <Link
      href="/home/settings"
      className={cn(
        "flex min-h-11 min-w-0 items-center text-[12px] leading-5 text-quiet tabular-nums underline decoration-hairline underline-offset-4 hover:text-ink hover:decoration-ink",
        linkClass,
      )}
    >
      <span className="truncate">{poolLine(active, account)}</span>
      <span className="sr-only">. Open workspace settings.</span>
    </Link>
  )
}

function AccountFoot({
  account,
  pools,
  active,
  collapsed,
}: {
  account: WorkspaceAccount | null
  pools: ResearchPool[]
  active: ResearchPool | null
  collapsed: boolean
}) {
  const initial = account?.name.trim().charAt(0).toUpperCase() || "E"
  const settingsName = active ? `Settings for ${active.name}` : "Workspace settings"
  if (collapsed) {
    return (
      <div className="flex flex-col items-center gap-1 border-t border-hairline p-2">
        <Link
          href="/home/settings"
          aria-label={settingsName}
          className={cn("grid size-11 place-items-center", linkClass)}
        >
          <span
            aria-hidden
            className="grid size-8 place-items-center rounded-full bg-contrast text-[12px] font-semibold text-on-contrast"
          >
            {initial}
          </span>
        </Link>
        <form action={signOut}>
          <button
            type="submit"
            aria-label="Sign out"
            className={cn("grid size-11 place-items-center text-quiet hover:text-ink", linkClass)}
          >
            <LogOut aria-hidden strokeWidth={2} className="size-4" />
          </button>
        </form>
      </div>
    )
  }
  return (
    <div className="border-t border-hairline p-3">
      <WorkspaceSwitch pools={pools} activeId={active?.id} fieldId="workspace-switch" />
      <div className="flex items-center gap-2.5 px-1">
        <span
          aria-hidden
          className="grid size-8 shrink-0 place-items-center rounded-full bg-contrast text-[12px] font-semibold text-on-contrast"
        >
          {initial}
        </span>
        <span className="min-w-0">
          <span className="block truncate text-[13px] font-medium">
            {account?.name ?? "Signed in"}
          </span>
          <PoolLink account={account} active={active} />
        </span>
      </div>
      <div className="mt-1 flex items-center">
        <Link
          href="/home/settings"
          className={cn("inline-flex h-11 items-center px-2 text-[13px] text-quiet hover:text-ink", linkClass)}
        >
          Settings
        </Link>
        <form action={signOut}>
          <button
            type="submit"
            className={cn("inline-flex h-11 items-center px-2 text-[13px] text-quiet hover:text-ink", linkClass)}
          >
            Sign out
          </button>
        </form>
      </div>
    </div>
  )
}
