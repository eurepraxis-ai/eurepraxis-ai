import { cookies } from "next/headers"
import { redirect } from "next/navigation"
import { apiBase } from "@/lib/auth/api"
import type {
  ChatRecord,
  ChatSummary,
  InvestigationLive,
  InvestigationSummary,
  WorkspaceAccount,
} from "@/lib/research/types"

export async function sessionToken(): Promise<string | undefined> {
  const jar = await cookies()
  return jar.get("eurepraxis_session")?.value
}

export async function researchFetch(path: string, init?: RequestInit): Promise<Response | null> {
  const token = await sessionToken()
  if (!token) return null
  const headers = new Headers(init?.headers)
  headers.set("authorization", `Bearer ${token}`)
  if (!headers.has("accept")) headers.set("accept", "application/json")
  try {
    return await fetch(`${apiBase()}${path}`, { ...init, headers, cache: "no-store" })
  } catch {
    return null
  }
}

export async function requireWorkspace(): Promise<{
  account: WorkspaceAccount | null
  investigations: InvestigationSummary[]
  chats: ChatSummary[]
  offline: boolean
}> {
  if (!(await sessionToken())) redirect("/sign-in")

  const [accountResponse, listResponse, chatResponse] = await Promise.all([
    researchFetch("/auth/account"),
    researchFetch("/research"),
    researchFetch("/research/chats"),
  ])
  if (!accountResponse) {
    return { account: null, investigations: [], chats: [], offline: true }
  }
  if (accountResponse.status === 401) redirect("/sign-in")

  const account = accountResponse.ok
    ? ((await accountResponse.json()) as WorkspaceAccount)
    : null
  let investigations: InvestigationSummary[] = []
  if (listResponse?.ok) {
    const body = (await listResponse.json()) as { investigations?: InvestigationSummary[] }
    investigations = body.investigations ?? []
  }
  let chats: ChatSummary[] = []
  if (chatResponse?.ok) {
    const body = (await chatResponse.json()) as { chats?: unknown }
    if (Array.isArray(body.chats)) chats = body.chats.filter(isChatSummary)
  }
  return { account, investigations, chats, offline: !accountResponse.ok }
}

export async function readChat(chatId: string): Promise<
  | { kind: "ok"; chat: ChatRecord }
  | { kind: "missing" }
  | { kind: "offline" }
> {
  const response = await researchFetch(`/research/chats/${encodeURIComponent(chatId)}`)
  if (!response) return { kind: "offline" }
  if (response.status === 401) redirect("/sign-in")
  if (response.status === 404) return { kind: "missing" }
  if (!response.ok) return { kind: "offline" }
  try {
    const body: unknown = await response.json()
    if (!isChatRecord(body)) return { kind: "offline" }
    return { kind: "ok", chat: body }
  } catch {
    return { kind: "offline" }
  }
}

function isChatSummary(value: unknown): value is ChatSummary {
  if (typeof value !== "object" || value === null) return false
  const row = value as Partial<ChatSummary>
  return typeof row.chat_id === "string" && typeof row.preview === "string"
}

function isChatRecord(value: unknown): value is ChatRecord {
  if (typeof value !== "object" || value === null) return false
  const row = value as Partial<ChatRecord>
  return (
    typeof row.chat_id === "string" &&
    Array.isArray(row.messages) &&
    typeof row.ready === "boolean" &&
    (row.source === "model" || row.source === "script")
  )
}

export async function readLive(researchId: string): Promise<
  | { kind: "ok"; live: InvestigationLive }
  | { kind: "missing" }
  | { kind: "offline" }
> {
  const response = await researchFetch(`/research/${encodeURIComponent(researchId)}/live`)
  if (!response) return { kind: "offline" }
  if (response.status === 401) redirect("/sign-in")
  if (response.status === 404) return { kind: "missing" }
  if (!response.ok) return { kind: "offline" }
  try {
    return { kind: "ok", live: (await response.json()) as InvestigationLive }
  } catch {
    return { kind: "offline" }
  }
}
