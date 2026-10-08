"use client"

import { useEffect, useRef, useState } from "react"
import { useRouter } from "next/navigation"
import { formatTokens, statusWord } from "@/lib/research/copy"
import type { InvestigationLive } from "@/lib/research/types"
import { RunControls } from "@/components/workspace/run-controls"
import { StageAsk, useAskRail } from "@/components/workspace/stage-ask"
import { StageLoom } from "@/components/workspace/stage-loom"

function settled(status: string) {
  return status === "complete" || status === "failed" || status === "cancelled"
}

function workClock(minutes: number | null | undefined): string | null {
  if (minutes == null) return null
  if (minutes === 1) return "1 minute of work"
  return `${minutes} minutes of work`
}

export function InvestigationView({ initial }: { initial: InvestigationLive }) {
  const router = useRouter()
  const [live, setLive] = useState(initial)
  const [updatesHeld, setUpdatesHeld] = useState(false)
  const statusRef = useRef(initial.status)
  const seen = useRef(`${initial.status}:${initial.estimate.stages_done}`)

  useEffect(() => {
    const progress = `${live.status}:${live.estimate.stages_done}`
    if (progress !== seen.current) {
      seen.current = progress
      router.refresh()
    }
  }, [live.status, live.estimate.stages_done, router])

  useEffect(() => {
    statusRef.current = live.status
  }, [live.status])

  useEffect(() => {
    let stopped = false
    let timer = 0
    const id = initial.research_id

    const apply = (data: InvestigationLive) => {
      if (stopped) return
      statusRef.current = data.status
      setLive(data)
      setUpdatesHeld(false)
    }

    const poll = async () => {
      if (stopped) return
      if (settled(statusRef.current)) return
      try {
        const response = await fetch(`/api/research/${encodeURIComponent(id)}`, {
          cache: "no-store",
        })
        if (response.ok) apply((await response.json()) as InvestigationLive)
      } catch {
        setUpdatesHeld(true)
      }
      if (!stopped && !settled(statusRef.current)) {
        timer = window.setTimeout(() => void poll(), 2000)
      }
    }

    let fallingBack = false
    const source = new EventSource(`/api/research/${encodeURIComponent(id)}/events`)
    source.addEventListener("research", (event) => {
      const message = event as MessageEvent<string>
      try {
        apply(JSON.parse(message.data) as InvestigationLive)
      } catch {
        setUpdatesHeld(true)
      }
    })
    source.onerror = () => {
      if (stopped || fallingBack) return
      if (settled(statusRef.current)) return
      fallingBack = true
      setUpdatesHeld(true)
      source.close()
      void poll()
    }

    return () => {
      stopped = true
      source.close()
      window.clearTimeout(timer)
    }
  }, [initial.research_id])

  const latest = live.events.at(-1)?.sentence
  const clock = settled(live.status) ? null : live.estimate.label
  const worked = workClock(live.elapsed_minutes)
  const papers =
    live.papers === 1 ? "1 paper stored" : `${live.papers} papers stored`
  const askRef = useRef<HTMLTextAreaElement>(null)
  const [askStage, setAskStage] = useState<string | null>(null)
  const rail = useAskRail()
  const running = live.stages.find(
    (stage) => stage.status === "running" || stage.status === "paused",
  )?.name
  const stageName = askStage ?? running ?? live.stages[0]?.name ?? ""

  function askAbout(name: string) {
    setAskStage(name)
    rail.open()
    requestAnimationFrame(() => askRef.current?.focus())
  }

  return (
    <div className="relative flex min-h-0 w-full flex-1 overflow-hidden">
      {rail.collapsed ? null : (
        <button
          type="button"
          className="absolute inset-0 z-20 bg-ink/15 xl:hidden"
          aria-label="Hide stage questions"
          onClick={rail.toggle}
        />
      )}
      <article className="min-h-0 min-w-0 flex-1 overflow-y-auto px-4 py-8 sm:px-8 sm:py-10">
        <p className="text-[11px] font-medium tracking-[0.12em] text-quiet uppercase">
          Investigation
        </p>
        <h1 className="mt-2 text-[1.75rem] font-semibold tracking-[-0.02em] text-balance sm:text-[2rem]">
          {live.seed}
        </h1>
        <p className="mt-3 text-[15px] leading-6 text-quiet">
          {statusWord(live.status)} · {papers}
          {clock ? ` · ${clock}` : ""}
          {" · "}
          {live.estimate.stages_done} of {live.estimate.stages_total} stages
        </p>
        <p className="mt-1 text-[13px] leading-5 text-quiet">
          {formatTokens(live.tokens_charged)} tokens drawn
          {worked ? <span className="tabular-nums"> · {worked}</span> : null}
          {updatesHeld ? " · Live updates stalled. Checking again." : ""}
        </p>
        <p className="sr-only" aria-live="polite">
          {`${statusWord(live.status)}. ${latest ?? clock ?? worked ?? ""}`}
        </p>

        <RunControls live={live} onLive={setLive} />

        <div className="mt-6">
          <StageLoom stages={live.stages} events={live.events} onAsk={askAbout} />
        </div>

        {live.report_ready ? (
          <p className="mt-10">
            <a
              href={`/api/research/${encodeURIComponent(live.research_id)}/report`}
              className="text-[15px] font-medium underline decoration-hairline underline-offset-4 hover:decoration-ink focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ink"
            >
              Read the report
            </a>
          </p>
        ) : null}
      </article>
      <StageAsk
        researchId={live.research_id}
        stages={live.stages}
        events={live.events}
        stageName={stageName}
        onStage={setAskStage}
        inputRef={askRef}
        collapsed={rail.collapsed}
        onToggle={rail.toggle}
      />
    </div>
  )
}


