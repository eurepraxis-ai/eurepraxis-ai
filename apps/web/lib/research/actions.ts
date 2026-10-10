"use server"

import { redirect } from "next/navigation"
import { researchFetch } from "@/lib/research/server"

export type StartState = {
  error?: string
  field?: "seed" | "limit"
  /**
   * The pool could not cover the run. Kept apart from the message because the
   * only useful response is to buy a plan, and an error with nowhere to go
   * leaves someone stuck on the one screen that cannot help them.
   */
  needsPlan?: boolean
}

function detail(body: unknown, fallback: string): string {
  if (typeof body === "object" && body !== null && "detail" in body) {
    const value = body.detail
    if (typeof value === "string" && value) return value
  }
  return fallback
}

export async function startResearch(
  _state: StartState,
  formData: FormData,
): Promise<StartState> {
  const seed = String(formData.get("seed") ?? "").trim()
  const limit = Number(String(formData.get("limit") ?? ""))
  if (!seed) return { error: "Enter a question.", field: "seed" }
  if (!Number.isInteger(limit) || limit < 1 || limit > 100) {
    return { error: "Choose between 1 and 100 papers.", field: "limit" }
  }

  const workspaceId = String(formData.get("workspace_id") ?? "").trim()
  const response = await researchFetch("/research", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(workspaceId ? { seed, limit, workspace_id: workspaceId } : { seed, limit }),
  })
  if (!response) return { error: "The research service is not running." }
  if (response.status === 401) redirect("/sign-in")

  const body: unknown = await response.json().catch(() => null)
  if (response.status === 202) {
    const researchId =
      typeof body === "object" &&
      body !== null &&
      "research_id" in body &&
      typeof body.research_id === "string"
        ? body.research_id
        : ""
    if (researchId) {
      const chatId = String(formData.get("chat_id") ?? "").trim()
      if (chatId) {
        await researchFetch(`/research/chats/${encodeURIComponent(chatId)}/research`, {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ research_id: researchId }),
        })
      }
      redirect(`/home/${researchId}`)
    }
    return { error: "The investigation started, but its id was missing." }
  }

  return {
    error: detail(body, "The investigation did not start."),
    field: response.status === 422 ? "seed" : undefined,
    needsPlan: response.status === 402,
  }
}
