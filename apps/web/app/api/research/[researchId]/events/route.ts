import { researchFetch } from "@/lib/research/server"

export const dynamic = "force-dynamic"

export async function GET(
  _request: Request,
  context: { params: Promise<{ researchId: string }> },
) {
  const { researchId } = await context.params
  const upstream = await researchFetch(`/research/${encodeURIComponent(researchId)}/events`, {
    headers: { accept: "text/event-stream" },
  })
  if (!upstream) {
    return Response.json({ detail: "The research service is not running." }, { status: 502 })
  }
  if (!upstream.ok || !upstream.body) {
    return new Response(await upstream.text(), {
      status: upstream.status,
      headers: {
        "content-type": upstream.headers.get("content-type") ?? "application/json",
      },
    })
  }
  return new Response(upstream.body, {
    status: 200,
    headers: {
      "content-type": "text/event-stream; charset=utf-8",
      "cache-control": "no-cache, no-transform",
      "x-accel-buffering": "no",
    },
  })
}
