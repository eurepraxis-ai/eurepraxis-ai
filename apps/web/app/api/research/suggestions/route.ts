import { researchFetch } from "@/lib/research/server"

export const dynamic = "force-dynamic"

export async function GET() {
  const upstream = await researchFetch("/research/suggestions", { method: "GET" })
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
