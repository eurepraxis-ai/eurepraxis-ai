import type { Metadata } from "next"
import { Composer } from "@/components/workspace/composer"

export const metadata: Metadata = {
  title: "Workspace",
  description: "Start an investigation and follow its stages.",
}

export default function WorkspaceHomePage() {
  return <Composer />
}
