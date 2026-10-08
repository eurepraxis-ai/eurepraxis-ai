"use client"

import { useRef } from "react"
import { easeOut, gsap, useGSAP } from "@/components/marketing/gsap"
import { PillLink } from "@/components/site/pill-link"
import { Section } from "@/components/site/section"
import { InkOrb } from "@/components/site/ink-orb"
import { site } from "@/lib/content/site"

export function Closing() {
  const root = useRef<HTMLDivElement>(null)

  useGSAP(
    () => {
      const motion = gsap.matchMedia()
      motion.add("(prefers-reduced-motion: no-preference)", () => {
        gsap
          .timeline({
            defaults: { ease: easeOut },
            scrollTrigger: {
              trigger: root.current,
              start: "top 85%",
              once: true,
            },
          })
          .from("[data-close='orb']", { autoAlpha: 0, y: 12, duration: 0.55 })
          .from("[data-close='title']", { autoAlpha: 0, y: 16, duration: 0.6 }, "-=0.3")
          .from("[data-close='cta']", { autoAlpha: 0, y: 10, duration: 0.45 }, "-=0.28")
      })
      return () => motion.revert()
    },
    { scope: root },
  )

  return (
    <Section tone="ink" padding="close">
      <div ref={root} className="flex flex-col items-center text-center">
        <div data-close="orb">
          <InkOrb className="size-20" />
        </div>
        <h2
          data-close="title"
          className="mt-8 max-w-[16rem] text-[2rem] leading-[1.08] font-bold tracking-[-0.02em] text-on-band sm:max-w-none md:text-[2.625rem]"
        >
          Bring a question. Leave with the chain.
        </h2>
        <div data-close="cta" className="mt-8">
          <PillLink href={site.cta.href} tone="paper">
            {site.cta.label}
          </PillLink>
        </div>
      </div>
    </Section>
  )
}
