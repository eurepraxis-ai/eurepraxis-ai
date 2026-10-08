import Link from "next/link"
import { cookies } from "next/headers"
import { cn } from "cn"
import { Mark } from "@/components/site/mark"
import { MobileNav, PrimaryNav } from "@/components/site/primary-nav"
import { site } from "@/lib/content/site"

// The frosted bar is built from literal whites, which would read as a bright
// slab on a dark page. The dark variant keeps the same construction — a hairline,
// a translucent fill and a top highlight — at the weights a dark surface needs.
const peel =
  "border border-white/80 bg-white/72 shadow-[inset_0_1px_0_rgba(255,255,255,0.9),0_14px_36px_-18px_rgba(20,20,20,0.55)] backdrop-blur-xl " +
  "dark:border-white/10 dark:bg-surface/70 dark:shadow-[inset_0_1px_0_rgba(255,255,255,0.06),0_14px_36px_-18px_rgba(0,0,0,0.8)]"

export async function SiteHeader() {
  const jar = await cookies()
  const signedIn = Boolean(jar.get("eurepraxis_session")?.value)

  return (
    <header className="sticky top-0 z-40 px-3 pt-3 md:px-5">
      <div className="relative mx-auto max-w-[1120px]">
        <div
          aria-hidden
          className={cn(
            "pointer-events-none absolute inset-x-0 top-0 h-16 rounded-[22px]",
            peel,
          )}
        />
        <div className="relative z-10 flex h-16 items-center justify-between gap-4 px-4 md:px-5">
          <Link
            href="/"
            className="flex items-center gap-2.5 rounded-sm focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ink"
          >
            <Mark />
            <span className="text-[15px] font-semibold tracking-tight text-ink">
              {site.name}
            </span>
          </Link>
          <PrimaryNav className="hidden items-center gap-8 md:flex" signedIn={signedIn} />
          <MobileNav panelClassName={cn("rounded-[22px]", peel)} signedIn={signedIn} />
        </div>
      </div>
    </header>
  )
}
