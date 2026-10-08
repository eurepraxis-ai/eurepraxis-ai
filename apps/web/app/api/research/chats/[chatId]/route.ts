import { researchFetch } from "@/lib/research/server"

export const dynamic = "force-dynamic"

async function proxy(upstream: Response | null) {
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

export async function GET(_request: Request, context: { params: Promise<{ chatId: string }> }) {
  const { chatId } = await context.params
  return proxy(await researchFetch(`/research/chats/${encodeURIComponent(chatId)}`))
}

export async function POST(request: Request, context: { params: Promise<{ chatId: string }> }) {
  const { chatId } = await context.params
  return proxy(
    await researchFetch(`/research/chats/${encodeURIComponent(chatId)}`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: await request.text(),
    }),
  )
}
