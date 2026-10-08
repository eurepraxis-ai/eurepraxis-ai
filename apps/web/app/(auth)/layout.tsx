import type { ReactNode } from "react"
import { SiteHeader } from "@/components/site/site-header"

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <SiteHeader />
      <main
        id="content"
        className="flex flex-1 items-center justify-center bg-paper px-5 py-12"
      >
        {children}
      </main>
    </>
  )
}
