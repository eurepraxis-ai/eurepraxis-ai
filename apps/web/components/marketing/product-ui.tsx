"use client"

import { useRef } from "react"
import { cn } from "cn"
import { gsap, useGSAP } from "@/components/marketing/gsap"
import { numpyRecord, sampleStages } from "@/lib/content/site"

const bars = [18, 34, 26, 62, 44, 78, 50, 92, 58, 70, 38, 84, 30, 56, 22, 46]

export function Waveform({ className }: { className?: string }) {
  const root = useRef<HTMLDivElement>(null)

  useGSAP(
    () => {
      const motion = gsap.matchMedia()
      motion.add("(prefers-reduced-motion: no-preference)", () => {
        gsap.to("[data-bar]", {
          scaleY: 0.42,
          transformOrigin: "bottom center",
          duration: 1.15,
          ease: "sine.inOut",
          stagger: { each: 0.07, repeat: -1, yoyo: true },
        })
      })
      return () => motion.revert()
    },
    { scope: root },
  )

  return (
    <div
      ref={root}
      aria-hidden
      className={cn("flex h-24 items-end gap-1", className)}
    >
      {bars.map((height, index) => (
        <span
          key={index}
          data-bar
          className="block w-full origin-bottom rounded-full bg-current"
          style={{ height: `${height}%`, opacity: index % 3 === 0 ? 0.45 : 0.9 }}
        />
      ))}
    </div>
  )
}

export function StageList({ on = "light" }: { on?: "light" | "ink" }) {
  return (
    <ol className="space-y-2">
      {sampleStages.map((stage) => (
        <li key={stage.name} className="flex items-baseline justify-between gap-3">
          <span className="min-w-0">
            <span
              className={cn(
                "block text-[13px] font-semibold",
                on === "ink" ? "text-on-band" : "text-ink",
              )}
            >
              {stage.name}
            </span>
            <span
              className={cn(
                "block text-[12px] leading-5",
                on === "ink" ? "text-mist" : "text-quiet",
              )}
            >
              {stage.detail}
            </span>
          </span>
          <span
            className={cn(
              "shrink-0 text-[11px] font-medium",
              stage.state === "Stopped"
                ? "text-priority"
                : stage.state === "Done"
                  ? on === "ink"
                    ? "text-verdigris-mist"
                    : "text-verdigris"
                  : on === "ink"
                    ? "text-mist"
                    : "text-quiet",
            )}
          >
            {stage.state}
          </span>
        </li>
      ))}
    </ol>
  )
}

export function ResolveScreen() {
  return (
    <div>
      <p className="text-[11px] font-medium uppercase tracking-[0.12em] text-quiet">
        Resolve
      </p>
      <p className="mt-2 text-[15px] leading-5 font-semibold tracking-tight">
        {numpyRecord.title}
      </p>
      <p className="mt-2 text-[12px] leading-5 text-quiet">{numpyRecord.authors}</p>
      <p className="text-[12px] leading-5 text-quiet">{numpyRecord.venue}</p>
      <dl className="mt-4 space-y-2 font-mono text-[11px] leading-4">
        <div>
          <dt className="text-quiet">DOI</dt>
          <dd className="text-ink">{numpyRecord.doi}</dd>
        </div>
        <div>
          <dt className="text-quiet">PMID</dt>
          <dd className="text-ink">{numpyRecord.pmid}</dd>
        </div>
      </dl>
    </div>
  )
}

export function PassageScreen() {
  return (
    <div>
      <p className="text-[11px] font-medium uppercase tracking-[0.12em] text-quiet">
        Passage
      </p>
      <p className="mt-2 text-[15px] font-semibold tracking-tight">Passage 182</p>
      <p className="mt-3 text-[12px] leading-5 text-quiet">
        The claim stays on this passage. It is not a free-floating summary of the paper.
      </p>
      <p className="mt-4 rounded-2xl bg-paper px-3 py-2 text-[12px] leading-5">
        Source, then passage, then claim.
      </p>
    </div>
  )
}

export function ExplainScreen() {
  return (
    <div>
      <p className="text-[11px] font-medium uppercase tracking-[0.12em] text-quiet">
        Explain
      </p>
      <p className="mt-2 text-[15px] font-semibold tracking-tight">
        Why this gap?
      </p>
      <ol className="mt-4 space-y-2 text-[12px] leading-5">
        {["Finding", "Limitation", "Gap", "Problem"].map((step) => (
          <li
            key={step}
            className="rounded-xl border border-hairline px-3 py-2 font-medium"
          >
            {step}
          </li>
        ))}
      </ol>
    </div>
  )
}
