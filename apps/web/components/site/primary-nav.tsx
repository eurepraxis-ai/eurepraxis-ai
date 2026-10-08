"use client"

import { useState } from "react"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { Menu, X } from "lucide-react"
import { site } from "@/lib/content/site"
import { PillLink, textLinkClass } from "@/components/site/pill-link"
import { cn } from "cn"
import { ThemeToggle } from "@/components/site/theme-toggle"

function NavLinks({
  onNavigate,
  signedIn,
}: {
  onNavigate?: () => void
  signedIn: boolean
}) {
  const pathname = usePathname()
  const links = signedIn ? site.nav.filter((item) => item.href !== "/sign-in") : site.nav
  const cta = signedIn ? { href: "/home", label: "Workspace" } : site.cta

  return (
    <>
      {links.map((item) => {
        const current = item.href === pathname
        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={current ? "page" : undefined}
            className={textLinkClass(current)}
            onClick={onNavigate}
          >
            {item.label}
          </Link>
        )
      })}
      <PillLink href={cta.href}>{cta.label}</PillLink>
    </>
  )
}

export function PrimaryNav({
  className,
  signedIn = false,
}: {
  className?: string
  signedIn?: boolean
}) {
  return (
    <nav className={className} aria-label="Primary">
      <NavLinks signedIn={signedIn} />
      <ThemeToggle />
    </nav>
  )
}

export function MobileNav({
  panelClassName,
  signedIn = false,
}: {
  panelClassName: string
  signedIn?: boolean
}) {
  const [open, setOpen] = useState(false)

  return (
    <div className="flex items-center gap-1 md:hidden">
      <ThemeToggle />
      <button
        type="button"
        className="grid size-11 place-items-center rounded-full text-ink transition-transform duration-150 hover:bg-ink/5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink active:scale-[0.96]"
        aria-expanded={open}
        aria-controls="mobile-nav"
        onClick={() => setOpen((value) => !value)}
      >
        {open ? (
          <X strokeWidth={2} aria-hidden />
        ) : (
          <Menu strokeWidth={2} aria-hidden />
        )}
        <span className="sr-only">{open ? "Close menu" : "Open menu"}</span>
      </button>
      {open ? (
        <nav
          id="mobile-nav"
          aria-label="Primary"
          className={cn(
            "absolute inset-x-0 top-[calc(100%+0.5rem)] z-40 rounded-[22px] px-5 py-4",
            panelClassName,
          )}
        >
          <div className="flex flex-col items-start gap-4">
            <NavLinks signedIn={signedIn} onNavigate={() => setOpen(false)} />
          </div>
        </nav>
      ) : null}
    </div>
  )
}
