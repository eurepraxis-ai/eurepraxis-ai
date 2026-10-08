import { researchFetch } from "@/lib/research/server"

export const dynamic = "force-dynamic"

export async function GET(
  _request: Request,
  context: { params: Promise<{ researchId: string }> },
) {
  const { researchId } = await context.params
  const upstream = await researchFetch(`/research/${encodeURIComponent(researchId)}/snapshot`, {
    headers: { accept: "application/gzip" },
  })
  if (!upstream) {
    return Response.json({ detail: "The research service is not running." }, { status: 502 })
  }
  const type = upstream.headers.get("content-type") ?? ""
  if (!upstream.ok || type.includes("json")) {
    return new Response(await upstream.text(), {
      status: upstream.status,
      headers: {
        "content-type": type || "application/json",
        "cache-control": "no-store",
      },
    })
  }
  const headers = new Headers({
    "content-type": type || "application/gzip",
    "cache-control": "no-store",
  })
  const disposition = upstream.headers.get("content-disposition")
  if (disposition) headers.set("content-disposition", disposition)
  return new Response(await upstream.arrayBuffer(), {
    status: upstream.status,
    headers,
  })
}
