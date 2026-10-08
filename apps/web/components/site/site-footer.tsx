import Link from "next/link"
import { Mark } from "@/components/site/mark"
import { site } from "@/lib/content/site"

const footerLink =
  "rounded-sm text-mist transition-colors duration-150 hover:text-on-band focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-white"

export function SiteFooter() {
  return (
    <footer className="border-t border-ink-line bg-band text-on-band">
      <div className="mx-auto flex max-w-[1120px] flex-col gap-4 px-5 py-6 sm:flex-row sm:items-center sm:justify-between">
        <Link
          href="/"
          className="flex items-center gap-2.5 rounded-sm focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-white"
        >
          <Mark className="bg-verdigris-mist text-ink" />
          <span className="text-[15px] font-semibold tracking-tight">
            {site.name}
          </span>
        </Link>
        <nav aria-label="Footer" className="flex gap-6 text-sm">
          <Link href="/privacy" className={footerLink}>
            Privacy
          </Link>
          <Link href="/support" className={footerLink}>
            Support
          </Link>
        </nav>
      </div>
    </footer>
  )
}
