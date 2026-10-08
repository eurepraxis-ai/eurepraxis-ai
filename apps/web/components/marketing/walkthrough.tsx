"use client"

import { useRef } from "react"
import { FilmPlayer } from "@/components/marketing/film-player"
import { easeOut, gsap, useGSAP } from "@/components/marketing/gsap"
import { Eyebrow, Section, SectionTitle } from "@/components/site/section"

const line =
  "The chain is what helps. I can walk from the passage to the gap, and the run is still there."

export function Walkthrough() {
  const root = useRef<HTMLDivElement>(null)

  useGSAP(
    () => {
      const motion = gsap.matchMedia()
      motion.add("(prefers-reduced-motion: no-preference)", () => {
        gsap.from("[data-walk]", {
          autoAlpha: 0,
          y: 16,
          duration: 0.6,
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
    <Section tone="paper">
      <div ref={root}>
        <div data-walk>
          <Eyebrow>Walkthrough</Eyebrow>
          <SectionTitle>Why the chain helps.</SectionTitle>
          <p className="mt-4 max-w-[38rem] text-[15px] leading-[1.6] text-quiet">
            Illustrated. Press play to hear the line. It describes the chain the software records.
          </p>
        </div>
        <figure data-walk className="mt-10">
          <FilmPlayer
            src="/films/walkthrough.mp4"
            poster="/films/walkthrough.jpg"
            title="Why the chain helps"
            load="play"
            tone="paper"
          />
          <figcaption className="mt-4 max-w-[46rem] text-[15px] leading-[1.6] text-quiet">
            Illustrated researcher. The spoken line is: &ldquo;{line}&rdquo; It is not a customer quote.
          </figcaption>
        </figure>
      </div>
    </Section>
  )
}
