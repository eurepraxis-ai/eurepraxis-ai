"use server"

import { cookies, headers } from "next/headers"
import { revalidatePath } from "next/cache"
import { redirect } from "next/navigation"
import { researchFetch, WORKSPACE_COOKIE } from "@/lib/research/server"

export type FormState = {
  error?: string
  field?: string
}

export type InviteState = FormState & {
  inviteToken?: string
  expiresInDays?: number
}

export type CheckoutState = {
  error?: string
}

export type PortalState = {
  error?: string
}

function cookieOptions() {
  return {
    httpOnly: true,
    sameSite: "lax" as const,
    secure: process.env.NODE_ENV === "production",
    path: "/",
  }
}

function failure(body: unknown, fallback: string): FormState {
  if (typeof body !== "object" || body === null || !("detail" in body)) {
    return { error: fallback }
  }
  const detail = (body as { detail: unknown }).detail
  if (typeof detail === "string" && detail) return { error: detail }
  if (typeof detail === "object" && detail !== null && "errors" in detail) {
    const errors = (detail as { errors: unknown }).errors
    if (typeof errors === "object" && errors !== null) {
      for (const [field, message] of Object.entries(errors)) {
        if (typeof message === "string" && message) return { error: message, field }
      }
    }
  }
  return { error: fallback }
}

function idOf(body: unknown): string {
  if (typeof body !== "object" || body === null || !("id" in body)) return ""
  const id = (body as { id: unknown }).id
  return typeof id === "string" ? id : ""
}

async function remember(id: string) {
  const jar = await cookies()
  jar.set(WORKSPACE_COOKIE, id, cookieOptions())
}

function listedIds(body: unknown): string[] {
  if (typeof body !== "object" || body === null || !("workspaces" in body)) return []
  const rows = (body as { workspaces: unknown }).workspaces
  if (!Array.isArray(rows)) return []
  return rows.flatMap((row) => {
    if (typeof row !== "object" || row === null || !("id" in row)) return []
    const id = (row as { id: unknown }).id
    return typeof id === "string" ? [id] : []
  })
}

/** Stay on the page. An id this person does not belong to is ignored. */
export async function selectWorkspace(formData: FormData): Promise<void> {
  const id = String(formData.get("workspace_id") ?? "").trim()
  const response = await researchFetch("/workspaces")
  if (response?.status === 401) redirect("/sign-in")
  if (response?.ok && id) {
    const body: unknown = await response.json().catch(() => null)
    if (listedIds(body).includes(id)) await remember(id)
  }
  revalidatePath("/home", "layout")
}

export async function openWorkspace(_state: FormState, formData: FormData): Promise<FormState> {
  const name = String(formData.get("name") ?? "").trim()
  if (!name) return { error: "Name the workspace.", field: "name" }
  if (name.length > 80) return { error: "Use a shorter name.", field: "name" }

  const response = await researchFetch("/workspaces", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ name }),
  })
  if (!response) return { error: "The research service is not running." }
  if (response.status === 401) redirect("/sign-in")
  const body: unknown = await response.json().catch(() => null)
  if (response.status !== 201) return failure(body, "The workspace was not opened.")
  const id = idOf(body)
  if (!id) return { error: "The workspace opened, but its id was missing." }
  await remember(id)
  revalidatePath("/home", "layout")
  redirect("/home/settings")
}

export async function inviteMember(_state: InviteState, formData: FormData): Promise<InviteState> {
  const workspaceId = String(formData.get("workspace_id") ?? "").trim()
  const email = String(formData.get("email") ?? "").trim()
  if (!workspaceId) return { error: "Choose a workspace first." }
  if (!email) return { error: "Enter an email address.", field: "email" }

  const response = await researchFetch(
    `/workspaces/${encodeURIComponent(workspaceId)}/invites`,
    {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ email }),
    },
  )
  if (!response) return { error: "The research service is not running." }
  if (response.status === 401) redirect("/sign-in")
  const body: unknown = await response.json().catch(() => null)
  if (response.status !== 201) return failure(body, "The invitation was not created.")
  if (typeof body !== "object" || body === null) {
    return { error: "The invitation was created, but the token was missing." }
  }
  const token = "invite_token" in body && typeof body.invite_token === "string" ? body.invite_token : ""
  const days =
    "expires_in_days" in body && typeof body.expires_in_days === "number" ? body.expires_in_days : 14
  if (!token) return { error: "The invitation was created, but the token was missing." }
  return { inviteToken: token, expiresInDays: days }
}

export async function removeMember(_state: FormState, formData: FormData): Promise<FormState> {
  const workspaceId = String(formData.get("workspace_id") ?? "").trim()
  const accountId = String(formData.get("account_id") ?? "").trim()
  if (!workspaceId || !accountId) return { error: "That member could not be removed." }

  const response = await researchFetch(
    `/workspaces/${encodeURIComponent(workspaceId)}/members/${encodeURIComponent(accountId)}`,
    { method: "DELETE" },
  )
  if (!response) return { error: "The research service is not running." }
  if (response.status === 401) redirect("/sign-in")
  if (response.status === 204) {
    revalidatePath("/home/settings")
    return {}
  }
  const body: unknown = await response.json().catch(() => null)
  return failure(body, "That member could not be removed.")
}

export async function acceptInvite(_state: FormState, formData: FormData): Promise<FormState> {
  const token = String(formData.get("token") ?? "").trim()
  if (!token) return { error: "Enter an invitation.", field: "token" }

  const response = await researchFetch("/workspaces/invites/accept", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ token }),
  })
  if (!response) return { error: "The research service is not running." }
  if (response.status === 401) redirect("/sign-in")
  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) return failure(body, "That invitation was not accepted.")
  const id = idOf(body)
  if (!id) return { error: "The invitation was accepted, but the workspace id was missing." }
  await remember(id)
  revalidatePath("/home", "layout")
  redirect("/home/settings")
}

/**
 * Where to send someone back to.
 *
 * `bought=1` says only that they came back from checkout, never that payment
 * succeeded — the webhook decides that. The portal gets the bare page, because
 * coming back from changing a card is not a purchase.
 */
function returnTo(headerStore: Headers, query = ""): string | null {
  const base = returnUrl(headerStore)
  if (!base) return null
  return query ? `${base}?${query}` : base
}

function returnUrl(headerStore: Headers): string | null {
  const host = (headerStore.get("x-forwarded-host") ?? headerStore.get("host") ?? "")
    .split(",")[0]
    ?.trim()
  if (!host || host.length > 255 || /[\s/@\\]/.test(host)) return null
  const forwarded = (headerStore.get("x-forwarded-proto") ?? "").split(",")[0]?.trim()
  const local = host.startsWith("localhost") || host.startsWith("127.0.0.1")
  const proto =
    forwarded === "http" || forwarded === "https" ? forwarded : local ? "http" : "https"
  return `${proto}://${host}/home/settings`
}

export async function beginCheckout(
  _state: CheckoutState,
  formData: FormData,
): Promise<CheckoutState> {
  const plan = String(formData.get("plan") ?? "").trim()
  const workspaceId = String(formData.get("workspace_id") ?? "").trim()
  if (!plan || !workspaceId) return { error: "Choose a plan for this workspace." }

  const built = returnTo(await headers(), "bought=1")
  const payload: { plan: string; workspace_id: string; return_url?: string } = {
    plan,
    workspace_id: workspaceId,
  }
  if (built) payload.return_url = built

  const response = await researchFetch("/billing/checkout", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload),
  })
  if (!response) return { error: "The research service is not running." }
  if (response.status === 401) redirect("/sign-in")
  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) return failure(body, "Checkout did not start.")

  const url =
    typeof body === "object" &&
    body !== null &&
    "checkout_url" in body &&
    typeof body.checkout_url === "string"
      ? body.checkout_url
      : ""
  let target: URL
  try {
    target = new URL(url)
  } catch {
    return { error: "Checkout did not return a payment page." }
  }
  if (target.protocol !== "https:" && target.protocol !== "http:") {
    return { error: "Checkout did not return a payment page." }
  }
  redirect(target.toString())
}

/**
 * Hand the owner over to Dodo's customer portal.
 *
 * Changing a card, downloading an invoice and cancelling all happen there
 * rather than here. Rebuilding them would mean touching card details, and
 * reading a cancellation out of our own UI would still leave Dodo as the
 * system of record — so the honest integration is a signed link, minted per
 * click and never stored.
 */
export async function openPortal(
  _state: PortalState,
  formData: FormData,
): Promise<PortalState> {
  const workspaceId = String(formData.get("workspace_id") ?? "").trim()
  if (!workspaceId) return { error: "Choose a workspace." }

  const built = returnTo(await headers())
  const payload: { workspace_id: string; return_url?: string } = { workspace_id: workspaceId }
  if (built) payload.return_url = built

  const response = await researchFetch("/billing/portal", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload),
  })
  if (!response) return { error: "The research service is not running." }
  if (response.status === 401) redirect("/sign-in")
  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) return failure(body, "The billing portal did not open.")

  const url =
    typeof body === "object" &&
    body !== null &&
    "portal_url" in body &&
    typeof body.portal_url === "string"
      ? body.portal_url
      : ""
  let target: URL
  try {
    target = new URL(url)
  } catch {
    return { error: "The billing portal did not return a link." }
  }
  if (target.protocol !== "https:" && target.protocol !== "http:") {
    return { error: "The billing portal did not return a link." }
  }
  redirect(target.toString())
}
