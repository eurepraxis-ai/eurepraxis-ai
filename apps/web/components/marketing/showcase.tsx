"use client"

import { useRef } from "react"
import { cn } from "cn"
import { ChainField } from "@/components/marketing/chain-field"
import { FilmPlayer } from "@/components/marketing/film-player"
import { easeOut, gsap, useGSAP } from "@/components/marketing/gsap"
import { ThreadNeedle } from "@/components/marketing/thread-needle"
import { Eyebrow, Section, SectionTitle } from "@/components/site/section"

const films = [
  {
    title: "Resolve a paper",
    detail: "One record carries every provider that saw the work.",
    src: "/films/resolve.mp4",
    poster: "/films/resolve.jpg",
    lift: "",
  },
  {
    title: "Keep the passage",
    detail: "A claim cannot leave the passage it was read from.",
    src: "/films/passage.mp4",
    poster: "/films/passage.jpg",
    lift: "md:pt-20",
  },
  {
    title: "Explain the gap",
    detail: "The path from finding to problem stays on the record.",
    src: "/films/explain.mp4",
    poster: "/films/explain.jpg",
    lift: "md:pt-8",
  },
]

export function Showcase() {
  const root = useRef<HTMLDivElement>(null)

  useGSAP(
    () => {
      const motion = gsap.matchMedia()
      motion.add("(prefers-reduced-motion: no-preference)", () => {
        const timeline = gsap.timeline({
          scrollTrigger: {
            trigger: root.current,
            start: "top 80%",
            once: true,
          },
        })
        timeline
          .from("[data-film]", {
            autoAlpha: 0,
            duration: 0.6,
            stagger: 0.12,
            ease: easeOut,
            clearProps: "opacity,visibility",
          })
          .from(
            "[data-run='caption']",
            {
              autoAlpha: 0,
              y: 12,
              duration: 0.45,
              stagger: 0.08,
              ease: easeOut,
              clearProps: "opacity,visibility,transform",
            },
            "-=0.35",
          )
      })
      return () => motion.revert()
    },
    { scope: root },
  )

  return (
    <Section tone="ink" backdrop={<ChainField />}>
      <div ref={root}>
        <Eyebrow on="ink">The run</Eyebrow>
        <SectionTitle on="ink">Three films. One chain.</SectionTitle>
        <div className="relative mt-14">
          <ThreadNeedle />
          <ul className="relative z-30 grid gap-16 pl-10 md:grid-cols-3 md:gap-x-16 md:gap-y-0 md:pl-0">
            {films.map((film) => (
              <li key={film.title} className={cn("flex flex-col", film.lift)}>
                <div data-film>
                  <FilmPlayer
                    src={film.src}
                    poster={film.poster}
                    title={film.title}
                    muted
                    loop
                    autoPlay
                    load="visible"
                  />
                </div>
                <div data-run="caption" className="mt-6 text-center">
                  <h3 className="text-[20px] font-semibold tracking-tight text-on-band">
                    {film.title}
                  </h3>
                  <p className="mx-auto mt-2 max-w-[28ch] text-[15px] leading-[1.6] text-mist">
                    {film.detail}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </Section>
  )
}
