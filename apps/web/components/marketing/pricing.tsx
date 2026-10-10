"use client"

import { useEffect, useState, type PointerEvent } from "react"
import {
  motion,
  useMotionTemplate,
  useMotionValue,
  useReducedMotion,
  useSpring,
} from "motion/react"
import { Card, CardContent, CardHeader } from "@/components/ui/card"
import { Eyebrow, Section, SectionTitle } from "@/components/site/section"
import { academicNote, plans, pricingTerms } from "@/lib/content/site"

const tiltSpring = { duration: 0.5, bounce: 0.15 }
const pressSpring = { type: "spring" as const, duration: 0.3, bounce: 0 }

function PlanCard({
  plan,
  tilt,
}: {
  plan: (typeof plans)[number]
  tilt: boolean
}) {
  const reduce = useReducedMotion()
  const rx = useMotionValue(0)
  const ry = useMotionValue(0)
  const rotateX = useSpring(rx, tiltSpring)
  const rotateY = useSpring(ry, tiltSpring)
  const transform = useMotionTemplate`perspective(900px) rotateX(${rotateX}deg) rotateY(${rotateY}deg)`
  const ink = plan.tone === "ink"
  const gestures = tilt && reduce !== true

  function onMove(event: PointerEvent<HTMLDivElement>) {
    if (!gestures) return
    const rect = event.currentTarget.getBoundingClientRect()
    const px = (event.clientX - rect.left) / rect.width - 0.5
    const py = (event.clientY - rect.top) / rect.height - 0.5
    ry.set(px * 7)
    rx.set(py * -7)
  }

  return (
    <motion.div
      className="h-full"
      style={gestures ? { transform } : undefined}
      onPointerMove={onMove}
      onPointerLeave={() => {
        rx.set(0)
        ry.set(0)
      }}
    >
      <motion.div
        className="h-full"
        whileHover={gestures ? { transform: "translateY(-6px)" } : undefined}
        whileTap={reduce ? undefined : { transform: "scale(0.96)" }}
        transition={pressSpring}
      >
        <Card
          className={
            ink
              ? "h-full rounded-[24px] bg-band py-6 text-on-band shadow-none ring-ink-line"
              : "h-full rounded-[24px] bg-surface py-6 shadow-[0_1px_1px_rgba(20,20,20,0.04)] ring-hairline"
          }
        >
          <CardHeader>
            <p className={ink ? "text-[13px] font-medium text-mist" : "text-[13px] font-medium text-quiet"}>
              {plan.audience}
            </p>
            <h3 className="mt-2 text-[20px] font-semibold tracking-tight">{plan.name}</h3>
            <p className="mt-4 flex items-end gap-1.5">
              <span className="text-[2.5rem] leading-none font-bold tracking-[-0.03em] tabular-nums">
                {plan.price}
              </span>
              {plan.unit ? (
                <span className={ink ? "pb-1 text-sm text-mist" : "pb-1 text-sm text-quiet"}>
                  {plan.unit}
                </span>
              ) : null}
            </p>
            {/* Papers, not tokens. A pool of 1,000,000 means nothing to a
                reader; a hundred papers a month is the decision they are
                actually making. The token figure stays, in the fine print,
                because it is what the API counts. */}
            <p className="mt-4">
              <span className="text-[1.35rem] font-semibold tracking-tight tabular-nums">
                {plan.papers}
              </span>
              <span className={ink ? "mt-1 block text-[12px] text-mist" : "mt-1 block text-[12px] text-quiet"}>
                {plan.perPaper}
              </span>
            </p>
          </CardHeader>
          <CardContent>
            <ul className={ink ? "space-y-2 text-[14px] leading-6 text-mist" : "space-y-2 text-[14px] leading-6 text-quiet"}>
              {plan.points.map((point) => (
                <li key={point} className="flex gap-2">
                  <span aria-hidden className="mt-[0.55rem] size-1 shrink-0 rounded-full bg-current opacity-50" />
                  <span>{point}</span>
                </li>
              ))}
            </ul>
            <p className={ink ? "mt-5 text-[14px] leading-[1.6] text-mist" : "mt-5 text-[14px] leading-[1.6] text-quiet"}>
              {plan.note}
            </p>
            <p
              className={
                ink
                  ? "mt-4 border-t border-ink-line pt-3 font-mono text-[11px] tracking-[0.06em] text-mist uppercase"
                  : "mt-4 border-t border-hairline pt-3 font-mono text-[11px] tracking-[0.06em] text-quiet uppercase"
              }
            >
              {plan.tokens === "0" ? "No hosted pool" : `${plan.tokens} hosted tokens`}
            </p>
          </CardContent>
        </Card>
      </motion.div>
    </motion.div>
  )
}

export function Pricing() {
  const [finePointer, setFinePointer] = useState(false)

  useEffect(() => {
    const query = window.matchMedia("(hover: hover) and (pointer: fine)")
    const apply = () => setFinePointer(query.matches)
    apply()
    query.addEventListener("change", apply)
    return () => query.removeEventListener("change", apply)
  }, [])

  return (
    <Section id="pricing" tone="white">
      <Eyebrow>Pricing</Eyebrow>
      <SectionTitle>Four pools of tokens.</SectionTitle>
      <p className="mt-4 max-w-[38rem] text-[17px] leading-[1.5] text-pretty text-quiet">
        A paper costs the same whatever it turns up. Run it on your own machine for
        nothing, or on ours by the hundred.
      </p>
      <div className="mt-10 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {plans.map((plan) => (
          <PlanCard key={plan.name} plan={plan} tilt={finePointer} />
        ))}
      </div>
      <ul className="mt-8 grid gap-2 text-[14px] leading-[1.6] text-quiet sm:grid-cols-3">
        {pricingTerms.map((term) => (
          <li key={term} className="border-t border-hairline pt-3 text-pretty">
            {term}
          </li>
        ))}
      </ul>

      <p className="mt-8 max-w-[44rem] text-[15px] leading-[1.6] text-pretty text-quiet">
        {academicNote}
      </p>

      <p className="mt-6 max-w-[40rem] text-sm leading-6 text-mist">
        This page does not charge a card. A personal sign-up opens on the Reader pool. A shared
        workspace starts on Bench with no hosted tokens. Checkout from a signed-in workspace runs
        only when that deployment has payments configured, and coming back from the payment page
        does not itself add tokens.
      </p>
    </Section>
  )
}
