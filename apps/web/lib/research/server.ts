import { cookies } from "next/headers"
import { redirect } from "next/navigation"
import { apiBase } from "@/lib/auth/api"
import type {
  BillingCatalog,
  BillingPlan,
  ChatRecord,
  ChatSummary,
  InvestigationLive,
  InvestigationSummary,
  ResearchPool,
  WorkspaceAccount,
  WorkspaceMember,
} from "@/lib/research/types"

/** Which pool the shell is spending. Absent or unknown falls back to the personal pool. */
export const WORKSPACE_COOKIE = "eurepraxis_workspace"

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
  pools: ResearchPool[]
  active: ResearchPool | null
  investigations: InvestigationSummary[]
  chats: ChatSummary[]
  offline: boolean
}> {
  if (!(await sessionToken())) redirect("/sign-in")

  const selected = (await cookies()).get(WORKSPACE_COOKIE)?.value
  const [accountResponse, listResponse, chatResponse, workspaceResponse] = await Promise.all([
    researchFetch("/auth/account"),
    researchFetch("/research"),
    researchFetch("/research/chats"),
    researchFetch("/workspaces"),
  ])
  if (!accountResponse) {
    return {
      account: null,
      pools: [],
      active: null,
      investigations: [],
      chats: [],
      offline: true,
    }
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

  // A failed workspace list leaves the personal account pool on screen.
  // Omitting workspace_id on start still charges that personal pool.
  let pools: ResearchPool[] = []
  if (workspaceResponse?.ok) {
    const body: unknown = await workspaceResponse.json().catch(() => null)
    pools = poolsFrom(body)
  }
  const active = workspaceResponse?.ok ? pickPool(pools, selected) : null
  return { account, pools, active, investigations, chats, offline: !accountResponse.ok }
}

export function pickPool(pools: ResearchPool[], selected: string | undefined): ResearchPool | null {
  if (pools.length === 0) return null
  const chosen = selected ? pools.find((pool) => pool.id === selected) : undefined
  return chosen ?? pools.find((pool) => pool.personal) ?? pools[0] ?? null
}

export async function readMembers(
  workspaceId: string,
): Promise<
  { kind: "ok"; members: WorkspaceMember[] } | { kind: "missing" } | { kind: "offline" }
> {
  const response = await researchFetch(`/workspaces/${encodeURIComponent(workspaceId)}/members`)
  if (!response) return { kind: "offline" }
  if (response.status === 401) redirect("/sign-in")
  if (response.status === 404) return { kind: "missing" }
  if (!response.ok) return { kind: "offline" }
  try {
    const body: unknown = await response.json()
    return { kind: "ok", members: membersFrom(body) }
  } catch {
    return { kind: "offline" }
  }
}

export async function readCatalog(): Promise<BillingCatalog | null> {
  const response = await researchFetch("/billing/plans")
  if (!response?.ok) return null
  try {
    return catalogFrom(await response.json())
  } catch {
    return null
  }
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

function poolsFrom(body: unknown): ResearchPool[] {
  if (typeof body !== "object" || body === null || !("workspaces" in body)) return []
  const rows = (body as { workspaces: unknown }).workspaces
  if (!Array.isArray(rows)) return []
  return rows.filter(isPool)
}

function isPool(value: unknown): value is ResearchPool {
  if (typeof value !== "object" || value === null) return false
  const row = value as Partial<ResearchPool>
  return (
    typeof row.id === "string" &&
    typeof row.name === "string" &&
    typeof row.plan === "string" &&
    typeof row.token_allowance === "number" &&
    typeof row.tokens_used === "number" &&
    typeof row.tokens_remaining === "number" &&
    typeof row.personal === "boolean" &&
    (row.role === "owner" || row.role === "member" || row.role === null)
  )
}

function membersFrom(body: unknown): WorkspaceMember[] {
  if (typeof body !== "object" || body === null || !("members" in body)) return []
  const rows = (body as { members: unknown }).members
  if (!Array.isArray(rows)) return []
  return rows.filter(isMember)
}

function isMember(value: unknown): value is WorkspaceMember {
  if (typeof value !== "object" || value === null) return false
  const row = value as Partial<WorkspaceMember>
  return (
    typeof row.account_id === "string" &&
    typeof row.name === "string" &&
    typeof row.email === "string" &&
    typeof row.role === "string"
  )
}

function catalogFrom(body: unknown): BillingCatalog | null {
  if (typeof body !== "object" || body === null) return null
  const row = body as Partial<BillingCatalog>
  if (typeof row.configured !== "boolean" || typeof row.environment !== "string") return null
  if (!Array.isArray(row.plans)) return null
  return {
    configured: row.configured,
    environment: row.environment,
    plans: row.plans.filter(isPlan),
  }
}

function isPlan(value: unknown): value is BillingPlan {
  if (typeof value !== "object" || value === null) return false
  const row = value as Partial<BillingPlan>
  return (
    typeof row.name === "string" &&
    typeof row.tokens === "number" &&
    typeof row.purchasable === "boolean"
  )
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
