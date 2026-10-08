"use client"

import { useEffect, useRef, useState } from "react"
import { AnimatePresence, motion, useReducedMotion } from "motion/react"
import { sampleStages } from "@/lib/content/site"
import { cn } from "cn"

/**
 * An original figure, drawn from rectangles and circles so it inherits
 * `currentColor` and needs no second palette on a dark band.
 *
 * It has two states and they are the point of the section. While a stage is
 * running the antenna pulses and the eyes are open; once the run stops the eyes
 * go flat and the pulse ends. A mascot that keeps working cheerfully through a
 * failure is the dishonest version of this illustration.
 */
function Bot({ stopped, still }: { stopped: boolean; still: boolean }) {
  return (
    <svg
      viewBox="0 0 120 132"
      className="h-full w-full"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      aria-hidden
    >
      {/* antenna */}
      <line x1="60" y1="20" x2="60" y2="34" />
      <circle
        cx="60"
        cy="14"
        r="4.5"
        fill="currentColor"
        stroke="none"
        className={cn(!stopped && !still && "bot-signal")}
        opacity={stopped ? 0.3 : 1}
      />

      {/* head */}
      <rect x="24" y="34" width="72" height="54" rx="16" />

      {/* eyes: open while working, closed once the run stops */}
      {stopped ? (
        <>
          <line x1="44" y1="60" x2="54" y2="60" />
          <line x1="66" y1="60" x2="76" y2="60" />
        </>
      ) : (
        <>
          <circle cx="49" cy="59" r="4" fill="currentColor" stroke="none" />
          <circle cx="71" cy="59" r="4" fill="currentColor" stroke="none" />
        </>
      )}

      {/* a flat mouth: it reports, it does not emote */}
      <line x1="52" y1="75" x2="68" y2="75" opacity="0.5" />

      {/* body and the bench it works at */}
      <path d="M44 88v10a8 8 0 0 0 8 8h16a8 8 0 0 0 8-8V88" />
      <line x1="18" y1="118" x2="102" y2="118" opacity="0.35" />
      <line x1="38" y1="106" x2="38" y2="118" opacity="0.35" />
      <line x1="82" y1="106" x2="82" y2="118" opacity="0.35" />
    </svg>
  )
}

const STATE_LABEL: Record<string, string> = {
  Done: "done",
  Stopped: "stopped",
  Waiting: "never started",
}

export function MethodBot() {
  const still = useReducedMotion() === true
  const stopIndex = sampleStages.findIndex((stage) => stage.state === "Stopped")
  const [reached, setReached] = useState(still ? stopIndex : 0)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    if (still || reached >= stopIndex) return
    timer.current = setTimeout(() => setReached((index) => index + 1), 1400)
    return () => {
      if (timer.current) clearTimeout(timer.current)
    }
  }, [reached, stopIndex, still])

  const stopped = reached >= stopIndex
  const current = sampleStages[Math.min(reached, sampleStages.length - 1)]

  return (
    <div className="grid gap-8 p-6 sm:p-8 md:grid-cols-[150px_1fr] md:items-start md:gap-10">
      <div className="flex flex-col items-center gap-4">
        <div className="h-[132px] w-[120px] text-on-band">
          <Bot stopped={stopped} still={still} />
        </div>
        {/* The figure's own report. Announced, because it is the content. */}
        <p
          aria-live="polite"
          className="min-h-[2.5rem] max-w-[14rem] text-center text-[13px] leading-5 text-mist"
        >
          <AnimatePresence mode="wait" initial={false}>
            <motion.span
              key={stopped ? "stopped" : current.name}
              initial={still ? false : { opacity: 0, y: 3 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -3 }}
              transition={{ duration: 0.18, ease: [0.2, 0, 0, 1] }}
              className="block"
            >
              {stopped
                ? "I stopped here. I am not going to tell you what the next stage would have found."
                : `Running ${current.name.toLowerCase()}.`}
            </motion.span>
          </AnimatePresence>
        </p>
      </div>

      <ol className="min-w-0 space-y-px">
        {sampleStages.map((stage, index) => {
          const done = index < reached || (stage.state === "Done" && index <= reached)
          const isStop = stage.state === "Stopped" && stopped
          const unreached = index > reached

          return (
            <li
              key={stage.name}
              className={cn(
                "flex items-baseline gap-3 rounded-[10px] px-3 py-2.5 transition-opacity duration-300",
                unreached && "opacity-35",
              )}
            >
              <span
                aria-hidden
                className={cn(
                  "mt-1.5 size-1.5 shrink-0 rounded-full",
                  isStop ? "bg-priority" : done ? "bg-on-band" : "bg-mist",
                )}
              />
              <span className="min-w-0 flex-1">
                <span className="text-[15px] font-medium text-on-band">{stage.name}</span>
                <span className="ml-2 text-[13px] text-mist">{stage.detail}</span>
              </span>
              {/* The state is a word, never only a colour. */}
              <span
                className={cn(
                  "shrink-0 font-mono text-[11px] tracking-[0.08em] uppercase",
                  isStop ? "text-priority" : "text-mist",
                )}
              >
                {STATE_LABEL[stage.state] ?? stage.state}
              </span>
            </li>
          )
        })}
      </ol>
    </div>
  )
}
