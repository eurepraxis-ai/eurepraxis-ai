"use client"

import { useEffect, useRef, useState } from "react"
import { PillLink } from "@/components/site/pill-link"
import { easeOut, gsap, useGSAP } from "@/components/marketing/gsap"
import { site } from "@/lib/content/site"
import {
  Bubble,
  BubbleContent,
} from "@/components/ui/c-message-3-utils/bubble"
import {
  Message,
  MessageContent,
  MessageFooter,
  MessageHeader,
} from "@/components/ui/c-message-3-utils/message"
import FoldText from "../FoldText"

function MetaDot() {
  return (
    <span aria-hidden="true" className="size-1 shrink-0 rounded-full bg-muted-foreground/40" />
  )
}

const turns = [
  {
    id: "question",
    align: "start" as const,
    name: "Ama Boateng",
    time: "09:12",
    body: "Does hydroxyurea reduce vaso-occlusive crises in sickle cell disease, or only the laboratory markers?",
  },
  {
    id: "finding",
    align: "end" as const,
    body: "Six open-access papers stayed in the run. The shared clinical claim is fewer pain crises. Extract stopped when the quota ran out, and the passages already read are still on the chain.",
    read: "09:14",
  },
  {
    id: "follow",
    align: "start" as const,
    name: "Ama Boateng",
    time: "09:15",
    body: "Then I will read that chain before I treat the long-term gap in children as settled.",
    edited: "09:16",
  },
]

const spoken = turns
  .map((turn) => {
    const who = turn.align === "end" ? "Eurepraxis" : turn.name
    return `${who}: ${turn.body}`
  })
  .join(" ")

export function HeroStage() {
  const root = useRef<HTMLDivElement>(null)
  const scroller = useRef<HTMLDivElement>(null)
  const thread = useRef<HTMLDivElement>(null)
  const [live, setLive] = useState("")

  useGSAP(
    () => {
      const motion = gsap.matchMedia()
      motion.add("(prefers-reduced-motion: no-preference)", () => {
        gsap.from("[data-hero]", {
          autoAlpha: 0,
          y: 16,
          duration: 0.7,
          ease: easeOut,
          stagger: 0.08,
          clearProps: "opacity,visibility,transform",
        })
      })
      return () => motion.revert()
    },
    { scope: root },
  )

  useEffect(() => {
    const el = root.current
    const box = scroller.current
    if (!el || !box) return
    setLive(spoken)

    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches
    if (reduce) return

    const distance = () => Math.max(0, box.scrollHeight - box.clientHeight)
    const tween = gsap.to(box, {
      scrollTop: distance,
      duration: 7,
      ease: "none",
      repeat: -1,
      yoyo: true,
      repeatDelay: 1.1,
      paused: true,
    })

    let onScreen = false
    const sync = () => {
      if (onScreen && !document.hidden && distance() > 0) tween.play()
      else tween.pause()
    }

    const observer = new IntersectionObserver(([entry]) => {
      onScreen = Boolean(entry?.isIntersecting)
      sync()
    })
    observer.observe(el)

    const onResize = () => {
      tween.invalidate()
      if (box.scrollTop > distance()) box.scrollTop = distance()
    }
    const resize = new ResizeObserver(onResize)
    resize.observe(box)
    if (thread.current) resize.observe(thread.current)

    document.addEventListener("visibilitychange", sync)

    return () => {
      tween.kill()
      observer.disconnect()
      resize.disconnect()
      document.removeEventListener("visibilitychange", sync)
    }
  }, [])

  return (
    <div ref={root} className="relative mx-auto flex max-w-[38rem] flex-col items-center text-center">
      <div
        aria-hidden
        className="pointer-events-none absolute -inset-x-4 -inset-y-8 -z-10 bg-[radial-gradient(ellipse_80%_70%_at_50%_22%,rgba(255,255,255,0.9)_0%,rgba(255,255,255,0.45)_52%,rgba(255,255,255,0)_76%)] md:-inset-x-28 md:-inset-y-16 md:bg-[radial-gradient(ellipse_80%_75%_at_50%_24%,rgba(255,255,255,0.96)_0%,rgba(255,255,255,0.84)_50%,rgba(255,255,255,0)_76%)] dark:bg-[radial-gradient(ellipse_80%_70%_at_50%_22%,rgba(13,13,13,0.95)_0%,rgba(13,13,13,0.55)_52%,rgba(13,13,13,0)_76%)] md:dark:bg-[radial-gradient(ellipse_80%_75%_at_50%_24%,rgba(13,13,13,0.96)_0%,rgba(13,13,13,0.84)_50%,rgba(13,13,13,0)_76%)]"
      />
      <FoldText
        text="Every claim keeps its sentence."
        splitBy="char"
        hinge="top"
        trigger="mount"
        duration={0.65}
        stagger={0.045}
        ease="power3.out"
        perspective={700}
        creaseShading={0.55}
        fontSize={70}
        fontWeight={800}
        color="var(--ink)"
      />
      <p data-hero className="mt-5 max-w-[34rem] text-[16px] leading-[1.6] text-quiet">
        A passage becomes a claim, a finding, a gap, a testable hypothesis — and every step still names where it came from.
      </p>
      <div data-hero className="mt-8 w-full">
        <div
          ref={scroller}
          aria-hidden
          className="mx-auto h-60 w-full max-w-sm overflow-y-auto overscroll-y-contain text-left [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
        >
          <div ref={thread} className="flex flex-col gap-7">
            {turns.map((turn) =>
              turn.align === "end" ? (
                <Message key={turn.id} align="end">
                  <MessageContent>
                    <Bubble>
                      <BubbleContent>{turn.body}</BubbleContent>
                    </Bubble>
                    <MessageFooter>Read {turn.read}</MessageFooter>
                  </MessageContent>
                </Message>
              ) : (
                <Message key={turn.id}>
                  <MessageContent>
                    <MessageHeader className="gap-1.5">
                      {turn.name}
                      <MetaDot />
                      <span className="tabular-nums">{turn.time}</span>
                    </MessageHeader>
                    <Bubble variant="muted">
                      <BubbleContent>{turn.body}</BubbleContent>
                    </Bubble>
                    {turn.edited ? (
                      <MessageFooter className="gap-1.5">
                        <span>Edited</span>
                        <MetaDot />
                        <span className="tabular-nums">{turn.edited}</span>
                      </MessageFooter>
                    ) : null}
                  </MessageContent>
                </Message>
              ),
            )}
          </div>
        </div>
        <p className="mt-3 text-[13px] text-quiet">Illustrated conversation. Nothing is sent.</p>
        <p className="sr-only" aria-live="polite">
          {live}
        </p>
      </div>
      <div data-hero className="mt-8">
        <PillLink href={site.cta.href}>{site.cta.label}</PillLink>
      </div>
    </div>
  )
}
