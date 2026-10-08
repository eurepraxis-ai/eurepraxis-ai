import type { ReactNode } from "react"
import Link from "next/link"
import { ArrowRight } from "lucide-react"
import { cn } from "cn"
import { buttonVariants } from "@/components/ui/button"

export function PillLink({
  href,
  children,
  tone = "ink",
  arrow = true,
  className,
}: {
  href: string
  children: ReactNode
  tone?: "ink" | "paper"
  arrow?: boolean
  className?: string
}) {
  return (
    <Link
      href={href}
      className={cn(
        buttonVariants({
          variant: tone === "ink" ? "pill" : "paper",
          size: "pill",
        }),
        className,
      )}
    >
      {arrow ? (
        <ArrowRight data-icon="inline-start" strokeWidth={2} aria-hidden />
      ) : null}
      {children}
    </Link>
  )
}

export function textLinkClass(current = false) {
  return cn(
    "rounded-sm text-[15px] text-ink transition-colors duration-150 hover:text-quiet focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ink",
    current && "text-quiet",
  )
}
