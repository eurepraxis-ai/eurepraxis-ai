import type { ReactNode } from "react"
import { cn } from "cn"

export function Section({
  id,
  tone,
  padding = "roomy",
  className,
  backdrop,
  children,
}: {
  id?: string
  tone: "white" | "paper" | "ink"
  padding?: "roomy" | "hero" | "close"
  className?: string
  backdrop?: ReactNode
  children: ReactNode
}) {
  return (
    <section
      id={id}
      className={cn(
        id && "scroll-mt-28",
        backdrop && "relative overflow-hidden",
        tone === "white" && "bg-surface text-ink",
        tone === "paper" && "bg-paper text-ink",
        tone === "ink" && "bg-band text-on-band",
        className,
      )}
    >
      {backdrop}
      <div
        className={cn(
          "relative mx-auto w-full max-w-[1120px] px-5",
          backdrop && "z-10",
          padding === "hero" && "pt-10 pb-16 lg:pt-14 lg:pb-20",
          padding === "roomy" && "py-24 md:py-32",
          padding === "close" && "pt-24 pb-16 md:pt-32 md:pb-20",
        )}
      >
        {children}
      </div>
    </section>
  )
}

export function Eyebrow({
  children,
  on = "light",
}: {
  children: ReactNode
  on?: "light" | "ink"
}) {
  return (
    <p
      className={cn(
        "text-[12px] font-medium uppercase tracking-[0.12em]",
        on === "ink" ? "text-verdigris-mist" : "text-verdigris",
      )}
    >
      {children}
    </p>
  )
}

export function SectionTitle({
  children,
  on = "light",
}: {
  children: ReactNode
  on?: "light" | "ink"
}) {
  return (
    <h2
      className={cn(
        "mt-3 max-w-[18rem] text-[2rem] leading-[1.08] font-bold tracking-[-0.02em] sm:max-w-[24rem] md:text-[2.625rem]",
        on === "ink" ? "text-on-band" : "text-ink",
      )}
    >
      {children}
    </h2>
  )
}
