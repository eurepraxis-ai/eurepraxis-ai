import { researchFetch } from "@/lib/research/server"

export const dynamic = "force-dynamic"

export async function POST(
  request: Request,
  context: { params: Promise<{ researchId: string }> },
) {
  const { researchId } = await context.params
  const upstream = await researchFetch(`/research/${encodeURIComponent(researchId)}/ask`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: await request.text(),
  })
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
