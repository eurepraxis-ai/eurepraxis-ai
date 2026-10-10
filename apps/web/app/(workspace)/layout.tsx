import type { ReactNode } from "react"
import { Shell } from "@/components/workspace/shell"
import { requireWorkspace } from "@/lib/research/server"

export const dynamic = "force-dynamic"

export default async function WorkspaceLayout({ children }: { children: ReactNode }) {
  const workspace = await requireWorkspace()
  return (
    <Shell
      account={workspace.account}
      pools={workspace.pools}
      active={workspace.active}
      investigations={workspace.investigations}
      chats={workspace.chats}
      offline={workspace.offline}
    >
      {children}
    </Shell>
  )
}
