"use client"

import { useRef } from "react"
import { cn } from "cn"
import { easeOut, gsap, useGSAP } from "@/components/marketing/gsap"
import { Section } from "@/components/site/section"
import { faqs } from "@/lib/content/site"

export function Faq() {
  const root = useRef<HTMLDivElement>(null)

  useGSAP(
    () => {
      const motion = gsap.matchMedia()
      motion.add("(prefers-reduced-motion: no-preference)", () => {
        gsap.from("[data-faq]", {
          autoAlpha: 0,
          y: 16,
          duration: 0.55,
          stagger: 0.08,
          ease: easeOut,
          clearProps: "opacity,visibility,transform",
          scrollTrigger: {
            trigger: root.current,
            start: "top 80%",
            once: true,
          },
        })
      })
      return () => motion.revert()
    },
    { scope: root },
  )

  return (
    <Section id="questions" tone="paper">
      <div
        ref={root}
        className="grid gap-10 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)] lg:gap-16"
      >
        <h2
          data-faq
          className="max-w-[10ch] text-[2rem] leading-[1.08] font-bold tracking-[-0.02em] md:text-[2.625rem]"
        >
          Frequently asked
        </h2>
        <div>
          {faqs.map((item, index) => (
            <article
              key={item.q}
              data-faq
              className={cn("py-6", index > 0 && "border-t border-hairline")}
            >
              <h3 className="text-[20px] font-semibold tracking-tight">{item.q}</h3>
              <p className="mt-2 max-w-[62ch] text-[15px] leading-[1.6] text-quiet">
                {item.a}
              </p>
            </article>
          ))}
        </div>
      </div>
    </Section>
  )
}
