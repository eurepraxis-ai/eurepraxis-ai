import type { ReactNode } from "react"
import { SiteHeader } from "@/components/site/site-header"
import { EvidenceLattice } from "@/components/auth/evidence-lattice"

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <SiteHeader />
      <main
        id="content"
        className="relative flex flex-1 items-center justify-center overflow-hidden bg-paper px-5 py-12"
      >
        <EvidenceLattice />
        {/* Above the backdrop, and its own stacking context so the card's
            shadow is not drawn under the graph. */}
        <div className="relative z-10 flex w-full justify-center">{children}</div>
      </main>
    </>
  )
}
