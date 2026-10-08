import { researchFetch } from "@/lib/research/server"

export const dynamic = "force-dynamic"

const ACTIONS = new Set(["pause", "cancel", "resume"])

export async function POST(
  _request: Request,
  context: { params: Promise<{ researchId: string; action: string }> },
) {
  const { researchId, action } = await context.params
  if (!ACTIONS.has(action)) {
    return Response.json({ detail: "Unknown action." }, { status: 404 })
  }
  const upstream = await researchFetch(
    `/research/${encodeURIComponent(researchId)}/${action}`,
    { method: "POST" },
  )
  if (!upstream) {
    return Response.json({ detail: "The research service is not running." }, { status: 502 })
  }
  return new Response(await upstream.text(), {
    status: upstream.status,
    headers: {
      "content-type": upstream.headers.get("content-type") ?? "application/json",
      "cache-control": "no-store",
    },
  })
}
