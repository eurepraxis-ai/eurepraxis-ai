import type { Metadata } from "next"
import { WorkspaceDesk } from "@/components/workspace/workspace-desk"
import { readCatalog, readMembers, requireWorkspace } from "@/lib/research/server"
import { paidPlan } from "@/lib/billing/plans"

export const dynamic = "force-dynamic"

export const metadata: Metadata = {
  title: "Workspace settings",
  description: "The pool, the people, and the plan for this workspace.",
}

function boughtFlag(value: string | string[] | undefined): boolean {
  if (Array.isArray(value)) return value.includes("1")
  return value === "1"
}

export default async function SettingsPage({
  searchParams,
}: {
  searchParams: Promise<{ bought?: string | string[]; plan?: string | string[] }>
}) {
  const query = await searchParams
  const bought = boughtFlag(query.bought)
  // Chosen on the pricing page and carried through sign-up. Validated again
  // here rather than trusted, because it arrived in a URL.
  const chosen = paidPlan(query.plan)
  const { account, active, offline } = await requireWorkspace()
  const membersResult = active ? await readMembers(active.id) : null
  const catalog = active?.role === "owner" ? await readCatalog() : null

  return (
    <WorkspaceDesk
      account={account}
      pool={active}
      members={membersResult?.kind === "ok" ? membersResult.members : []}
      membersUnreadable={membersResult !== null && membersResult.kind !== "ok"}
      catalog={catalog}
      offline={offline}
      bought={bought}
      chosen={chosen}
    />
  )
}
