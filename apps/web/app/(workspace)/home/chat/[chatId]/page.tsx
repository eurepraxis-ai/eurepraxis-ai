import type { Metadata } from "next"
import { notFound } from "next/navigation"
import { Composer } from "@/components/workspace/composer"
import { readChat } from "@/lib/research/server"

export const dynamic = "force-dynamic"

export async function generateMetadata({
  params,
}: {
  params: Promise<{ chatId: string }>
}): Promise<Metadata> {
  const { chatId } = await params
  const result = await readChat(chatId)
  const title =
    result.kind === "ok"
      ? result.chat.title ||
        result.chat.messages.find((message) => message.role === "user")?.content ||
        "Conversation"
      : "Conversation"
  return { title }
}

export default async function ChatPage({ params }: { params: Promise<{ chatId: string }> }) {
  const { chatId } = await params
  const result = await readChat(chatId)
  if (result.kind === "missing") notFound()
  if (result.kind === "offline") {
    return (
      <div className="flex flex-1 items-center justify-center px-6">
        <p className="max-w-md text-center text-[15px] leading-7 text-quiet text-pretty">
          The research service is not running, so this conversation cannot be read.
        </p>
      </div>
    )
  }
  return <Composer key={result.chat.chat_id} initialChat={result.chat} />
}
