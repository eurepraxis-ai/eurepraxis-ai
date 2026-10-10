import type { Metadata } from "next"
import { JoinForm } from "@/components/workspace/join-form"

export const dynamic = "force-dynamic"

export const metadata: Metadata = {
  title: "Join a workspace",
  description: "Accept an invitation to a shared Eurepraxis workspace.",
}

function one(value: string | string[] | undefined): string {
  const token = Array.isArray(value) ? value[0] : value
  return typeof token === "string" ? token : ""
}

export default async function JoinPage({
  searchParams,
}: {
  searchParams: Promise<{ token?: string | string[] }>
}) {
  const token = one((await searchParams).token)
  return (
    <div className="min-h-0 flex-1 overflow-y-auto px-6 py-8">
      <div className="mx-auto w-full max-w-2xl">
        <h1 className="text-balance text-[1.75rem] leading-tight font-semibold tracking-tight">
          Join a workspace
        </h1>
        <p className="mt-2 max-w-[48ch] text-[15px] leading-6 text-pretty text-quiet">
          Paste the invitation from the workspace owner. It has to match the email on this account.
        </p>
        <JoinForm initialToken={token} />
      </div>
    </div>
  )
}
