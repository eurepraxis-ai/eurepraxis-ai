import type { Metadata } from "next"
import { notFound } from "next/navigation"
import { InvestigationView } from "@/components/workspace/investigation-view"
import { readLive } from "@/lib/research/server"

export const metadata: Metadata = {
  title: "Investigation",
}

export default async function InvestigationPage({
  params,
}: {
  params: Promise<{ researchId: string }>
}) {
  const { researchId } = await params
  const result = await readLive(researchId)
  if (result.kind === "missing") notFound()
  if (result.kind === "offline") {
    return (
      <div className="flex flex-1 items-center justify-center px-6">
        <p className="max-w-md text-center text-[15px] leading-7 text-quiet text-pretty">
          The research service is not running, so this investigation cannot be read.
        </p>
      </div>
    )
  }
  return <InvestigationView key={result.live.research_id} initial={result.live} />
}
