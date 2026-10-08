"use client"

import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react"
import { cn } from "cn"
import {
  Popover,
  PopoverContent,
  PopoverDescription,
  PopoverHeader,
  PopoverTitle,
  PopoverTrigger,
} from "@/components/ui/popover"
import { formatClock, stageWord } from "@/lib/research/copy"
import { loomHeight, loomPoints, segmentSag, threadPoint, type LoomPoint } from "@/lib/research/loom"
import type { LiveEvent, StageView } from "@/lib/research/types"

type Tone = "done" | "running" | "failed" | "waiting"

const TONE: Record<Tone, string> = {
  done: "text-verdigris",
  running: "text-ink",
  failed: "text-priority",
  waiting: "text-quiet",
}

export function StageLoom({
  stages,
  events,
  onAsk,
}: {
  stages: StageView[]
  events: LiveEvent[]
  onAsk: (stage: string) => void
}) {
  const frame = useRef<HTMLDivElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const buttons = useRef<Array<HTMLElement | null>>([])
  const [box, setBox] = useState({ width: 0, height: 0 })
  const [pinned, setPinned] = useState<string | null>(null)
  const [openName, setOpenName] = useState<string | null>(null)
  const active = pinned ?? followed(stages)
  const height = box.width > 0 ? loomHeight(box.width, stages.length) : undefined
  const points = useMemo(
    () => (box.width > 0 ? loomPoints(box.width, height ?? box.height, stages.length) : []),
    [box.width, box.height, height, stages.length],
  )
  useEffect(() => {
    const node = frame.current
    if (!node) return
    let frameId = 0
    const measure = () => {
      const width = node.clientWidth
      const nextHeight = loomHeight(width, stages.length)
      setBox((current) =>
        current.width === width && current.height === nextHeight
          ? current
          : { width, height: nextHeight },
      )
    }
    frameId = requestAnimationFrame(measure)
    const observer = new ResizeObserver(measure)
    observer.observe(node)
    return () => {
      cancelAnimationFrame(frameId)
      observer.disconnect()
    }
  }, [stages.length])

  useEffect(() => {
    const surface = canvas.current
    if (!surface || box.width === 0) return
    const context = surface.getContext("2d")
    if (!context) return
    const media = window.matchMedia("(prefers-reduced-motion: reduce)")
    let frameId = 0
    let stopped = false

    const paint = (now: number) => {
      if (stopped) return
      const colors = readColors(surface)
      const ratio = window.devicePixelRatio || 1
      const width = box.width
      const nextHeight = box.height
      surface.width = Math.round(width * ratio)
      surface.height = Math.round(nextHeight * ratio)
      context.setTransform(ratio, 0, 0, ratio, 0, 0)
      context.clearRect(0, 0, width, nextHeight)
      drawThreads(context, points, stages, colors, media.matches ? null : now, active)
      const moving =
        !media.matches &&
        stages.some((item) => item.status === "running") &&
        document.visibilityState === "visible"
      if (moving) frameId = requestAnimationFrame(paint)
    }

    const wake = () => {
      cancelAnimationFrame(frameId)
      frameId = requestAnimationFrame(paint)
    }
    frameId = requestAnimationFrame(paint)
    document.addEventListener("visibilitychange", wake)
    media.addEventListener("change", wake)
    const theme = new MutationObserver(wake)
    theme.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] })
    return () => {
      stopped = true
      cancelAnimationFrame(frameId)
      document.removeEventListener("visibilitychange", wake)
      media.removeEventListener("change", wake)
      theme.disconnect()
    }
  }, [active, box, points, stages])

  function move(delta: number) {
    const index = Math.max(0, stages.findIndex((item) => item.name === active))
    const next = Math.min(stages.length - 1, Math.max(0, index + delta))
    const name = stages[next]?.name ?? null
    setPinned(name)
    setOpenName((current) => (current ? name : current))
    buttons.current[next]?.focus()
  }

  return (
    <section aria-labelledby="stage-thread">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 id="stage-thread" className="text-[13px] font-medium tracking-[0.12em] text-quiet uppercase">
          Stages
        </h2>
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-quiet">
          <li>Waiting</li>
          <li className="text-ink">Working</li>
          <li className="text-verdigris">Done</li>
          <li className="text-priority">Stopped</li>
        </ul>
      </div>
      <p className="mt-2 max-w-xl text-[13px] leading-5 text-quiet text-pretty">
        The string runs through the stages in order. Choose a knot to read that stage, then ask about it while the investigation runs.
      </p>
      <div className="mt-4 overflow-hidden rounded-[16px] bg-surface ring-1 ring-hairline">
        <div ref={frame} className="relative min-h-[420px] w-full" style={height ? { height } : undefined}>
          <canvas ref={canvas} className="absolute inset-0 h-full w-full" aria-hidden />
          <ol className="absolute inset-0" onKeyDown={onArrows}>
            {stages.map((item, index) => {
              const point = points[index]
              if (!point) return null
              const inward =
                point.x < 128
                  ? "-translate-x-[14%]"
                  : point.x > box.width - 128
                    ? "-translate-x-[86%]"
                    : "-translate-x-1/2"
              return (
                <li key={item.name}>
                  <span
                    aria-hidden
                    className={cn(
                      "pointer-events-none absolute -translate-y-full pb-2.5 text-[11px] leading-4 whitespace-nowrap",
                      inward,
                      item.name === active ? "font-medium text-ink" : "text-quiet",
                    )}
                    style={{ left: point.x, top: point.y - 20 }}
                  >
                    {item.label}
                  </span>
                  <Popover
                    open={openName === item.name}
                    onOpenChange={(next) => {
                      setPinned(item.name)
                      setOpenName(next ? item.name : null)
                    }}
                  >
                    <PopoverTrigger
                      ref={(node: HTMLElement | null) => {
                        buttons.current[index] = node
                      }}
                      className={cn(
                        "absolute grid size-11 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full text-[13px] font-medium text-ink tabular-nums",
                        "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink",
                      )}
                      style={{ left: point.x, top: point.y }}
                      aria-current={item.name === active ? "step" : undefined}
                    >
                      {index + 1}
                      <span className="sr-only">
                        {item.label}, {stageWord(item.status)}
                      </span>
                    </PopoverTrigger>
                    <PopoverContent
                      side="bottom"
                      sideOffset={12}
                      initialFocus={false}
                      className="!w-[min(22rem,calc(100vw-1.5rem))] gap-3 rounded-[12px] bg-surface p-4 text-ink ring-hairline"
                    >
                      <StageNote
                        stage={item}
                        index={index}
                        total={stages.length}
                        events={events}
                        atStart={stages[0]?.name === item.name}
                        atEnd={stages.at(-1)?.name === item.name}
                        onMove={move}
                        onAsk={() => {
                          onAsk(item.name)
                          setOpenName(null)
                        }}
                      />
                    </PopoverContent>
                  </Popover>
                </li>
              )
            })}
          </ol>
        </div>
      </div>

      <h3 className="mt-10 text-[13px] font-medium tracking-[0.12em] text-quiet uppercase">Reports</h3>
      {events.length === 0 ? (
        <p className="mt-3 text-[14px] leading-6 text-quiet">No stage has reported yet.</p>
      ) : (
        <ol className="mt-3 space-y-3">
          {events.map((event, index) => (
            <li
              key={`${event.timestamp ?? "t"}-${event.stage ?? "stage"}-${index}`}
              className={cn(
                "grid grid-cols-[5.5rem_1fr] gap-3 border-l-2 border-transparent pl-3 text-[13px] leading-5 sm:grid-cols-[6.5rem_1fr]",
                event.stage === active && "border-verdigris",
              )}
            >
              <time className="text-quiet tabular-nums" dateTime={event.timestamp ?? undefined}>
                {formatClock(event.timestamp)}
              </time>
              <p>
                {event.sentence}
                {event.stage === active ? <span className="sr-only"> Selected stage.</span> : null}
              </p>
            </li>
          ))}
        </ol>
      )}
    </section>
  )

  function onArrows(event: KeyboardEvent<HTMLOListElement>) {
    if (event.key === "ArrowRight" || event.key === "ArrowDown") {
      event.preventDefault()
      move(1)
    } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
      event.preventDefault()
      move(-1)
    } else if (event.key === "Home") {
      event.preventDefault()
      setPinned(stages[0]?.name ?? null)
      setOpenName((current) => (current ? stages[0]?.name ?? null : current))
      buttons.current[0]?.focus()
    } else if (event.key === "End") {
      event.preventDefault()
      setPinned(stages.at(-1)?.name ?? null)
      setOpenName((current) => (current ? stages.at(-1)?.name ?? null : current))
      buttons.current[stages.length - 1]?.focus()
    }
  }
}

function StageNote({
  stage,
  index,
  total,
  events,
  atStart,
  atEnd,
  onMove,
  onAsk,
}: {
  stage: StageView
  index: number
  total: number
  events: LiveEvent[]
  atStart: boolean
  atEnd: boolean
  onMove: (delta: number) => void
  onAsk: () => void
}) {
  const reports = events.filter((event) => event.stage === stage.name)
  return (
    <>
      <PopoverHeader>
        <div className="flex items-baseline justify-between gap-3">
          <PopoverTitle className="text-[15px] tracking-[-0.01em]">{stage.label}</PopoverTitle>
          <p className={cn("shrink-0 text-[13px] font-medium", TONE[toneOf(stage)])}>
            {stageWord(stage.status)}
          </p>
        </div>
      </PopoverHeader>
      <PopoverDescription className="text-[13px] leading-5 text-pretty text-quiet">
        {stage.work}
      </PopoverDescription>
      <p className="text-[13px] leading-5 text-pretty">
        {stage.detail ? `Latest note: ${stage.detail}` : "Nothing reported from this stage yet."}
      </p>
      {reports.length > 0 ? (
        <ul className="space-y-1 text-[13px] leading-5 text-quiet">
          {reports.slice(-3).map((event, eventIndex) => (
            <li key={`${event.timestamp ?? "t"}-${eventIndex}`}>{event.sentence}</li>
          ))}
        </ul>
      ) : null}
      <p className="text-[12px] text-quiet tabular-nums">
        {index + 1} of {total}
      </p>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className="h-11 rounded-full px-3 text-[13px] text-quiet hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink disabled:opacity-40"
          disabled={atStart}
          onClick={() => onMove(-1)}
        >
          Previous stage
        </button>
        <button
          type="button"
          className="h-11 rounded-full px-3 text-[13px] text-quiet hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink disabled:opacity-40"
          disabled={atEnd}
          onClick={() => onMove(1)}
        >
          Next stage
        </button>
        <button
          type="button"
          className="h-11 rounded-full bg-contrast px-3 text-[13px] font-medium text-on-contrast hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink motion-safe:active:scale-[0.96]"
          onClick={onAsk}
        >
          Ask about this stage
        </button>
      </div>
    </>
  )
}

function followed(stages: StageView[]): string | null {
  const running = stages.find(
    (stage) => stage.status === "running" || stage.status === "paused",
  )
  if (running) return running.name
  const done = [...stages].reverse().find((stage) => stage.status === "done")
  return done?.name ?? stages[0]?.name ?? null
}

function toneOf(stage: StageView): Tone {
  if (stage.status === "done" || stage.status === "running" || stage.status === "failed") {
    return stage.status
  }
  return "waiting"
}

function readColors(node: HTMLElement) {
  const css = getComputedStyle(node)
  const pick = (name: string) => css.getPropertyValue(name).trim()
  return {
    ink: pick("--ink") || "#141414",
    quiet: pick("--quiet") || "#6f6f6f",
    paper: pick("--paper") || "#f1f0ee",
    verdigris: pick("--verdigris") || "#3c6e66",
    priority: pick("--priority") || "#9f2d22",
  }
}

function drawThreads(
  context: CanvasRenderingContext2D,
  points: LoomPoint[],
  stages: StageView[],
  colors: ReturnType<typeof readColors>,
  now: number | null,
  active: string | null,
) {
  if (points.length === 0) return
  const left = Math.min(...points.map((point) => point.x))
  const right = Math.max(...points.map((point) => point.x))
  const center = (left + right) / 2
  points.forEach((from, index) => {
    const to = points[index + 1]
    const target = stages[index + 1]
    if (!to || !target) return
    const horizontal = Math.abs(to.x - from.x) >= Math.abs(to.y - from.y)
    const span = Math.hypot(to.x - from.x, to.y - from.y)
    const sag = segmentSag(index, horizontal, span)
    const bow = from.x >= center ? 1 : -1
    const tone = toneOf(target)
    strokeCord(context, from, to, sag, bow, colors, tone)
    if (tone === "running") drawBead(context, from, to, sag, bow, colors, now)
  })

  points.forEach((point, index) => {
    const stage = stages[index]
    if (!stage) return
    drawKnot(context, point, toneOf(stage), colors, stage.name === active, now)
  })
}

function strokeCord(
  context: CanvasRenderingContext2D,
  from: LoomPoint,
  to: LoomPoint,
  sag: number,
  bow: number,
  colors: ReturnType<typeof readColors>,
  tone: Tone,
) {
  const samples = 48
  const points: LoomPoint[] = []
  const normals: LoomPoint[] = []
  for (let step = 0; step <= samples; step += 1) {
    const t = step / samples
    points.push(threadPoint(from, to, sag, t, bow))
    normals.push(threadNormal(from, to, sag, bow, t))
  }
  const span = Math.hypot(to.x - from.x, to.y - from.y)
  const dye = cordColor(colors, tone)
  const body = tone === "waiting" ? 0.62 : 0.95
  trace(context, points.map((point) => ({ x: point.x + 0.8, y: point.y + 4 })), rgba("#141414", 0.1), 6)
  trace(context, along(points, normals, 1.35), rgba(dye, body * 0.72), 2.6)
  trace(context, along(points, normals, -1.15), rgba(dye, body), 2.2)
  const turns = Math.max(4, Math.round(span / 52))
  for (const phase of [0, Math.PI]) {
    const ply = points.map((point, index) => {
      const normal = normals[index] ?? { x: 0, y: 0 }
      const twist = Math.sin((index / samples) * Math.PI * turns + phase) * 2.35
      return { x: point.x + normal.x * twist, y: point.y + normal.y * twist }
    })
    trace(context, ply, rgba(dye, tone === "waiting" ? 0.4 : 0.78), 1.15)
  }
  trace(
    context,
    points.map((point) => ({ x: point.x, y: point.y - 1.15 })),
    rgba("#ffffff", tone === "waiting" ? 0.32 : 0.46),
    0.9,
  )
}

function drawBead(
  context: CanvasRenderingContext2D,
  from: LoomPoint,
  to: LoomPoint,
  sag: number,
  bow: number,
  colors: ReturnType<typeof readColors>,
  now: number | null,
) {
  const travel = now === null ? 0.72 : (now % 2800) / 2800
  const bead = threadPoint(from, to, sag, ease(travel), bow)
  context.beginPath()
  context.ellipse(bead.x + 0.4, bead.y + 2.4, 6.5, 5.2, 0, 0, Math.PI * 2)
  context.fillStyle = rgba("#141414", 0.12)
  context.fill()
  context.beginPath()
  context.arc(bead.x, bead.y, 6, 0, Math.PI * 2)
  context.fillStyle = colors.paper
  context.fill()
  context.lineWidth = 2
  context.strokeStyle = colors.verdigris
  context.stroke()
}

function drawKnot(
  context: CanvasRenderingContext2D,
  point: LoomPoint,
  tone: Tone,
  colors: ReturnType<typeof readColors>,
  selected: boolean,
  now: number | null,
) {
  const { x, y } = point
  context.beginPath()
  context.ellipse(x + 0.4, y + 2.6, 15.5, 13.5, 0, 0, Math.PI * 2)
  context.fillStyle = rgba("#141414", 0.08)
  context.fill()
  context.beginPath()
  context.arc(x, y, 16, 0, Math.PI * 2)
  context.fillStyle = colors.paper
  context.fill()
  const thread = cordColor(colors, tone)
  context.strokeStyle = rgba(thread, tone === "waiting" ? 0.55 : 0.95)
  context.lineWidth = 1.7
  context.lineCap = "round"
  context.beginPath()
  context.arc(x, y, 12.4, -0.15, 2.15)
  context.stroke()
  context.beginPath()
  context.arc(x, y, 12.4, 2.55, 5.15)
  context.stroke()
  context.beginPath()
  context.arc(x, y, 16, 0, Math.PI * 2)
  context.lineWidth = tone === "running" ? 2 : 1.2
  context.strokeStyle = ringColor(colors, tone)
  context.stroke()
  if (tone === "running" && now !== null) {
    const pulse = 0.5 + 0.5 * Math.sin(now / 420)
    context.beginPath()
    context.arc(x, y, 18.5 + pulse * 2.2, 0, Math.PI * 2)
    context.lineWidth = 1.25
    context.strokeStyle = rgba(colors.verdigris, 0.28 + pulse * 0.2)
    context.stroke()
  }
  if (selected) {
    context.beginPath()
    context.arc(x, y, 20.5, 0, Math.PI * 2)
    context.lineWidth = 2
    context.strokeStyle = colors.ink
    context.stroke()
  }
}

function along(points: LoomPoint[], normals: LoomPoint[], amount: number): LoomPoint[] {
  return points.map((point, index) => {
    const normal = normals[index] ?? { x: 0, y: -1 }
    return { x: point.x + normal.x * amount, y: point.y + normal.y * amount }
  })
}

function trace(context: CanvasRenderingContext2D, points: LoomPoint[], color: string, width: number) {
  const first = points[0]
  if (!first) return
  context.beginPath()
  context.moveTo(first.x, first.y)
  for (const point of points.slice(1)) context.lineTo(point.x, point.y)
  context.strokeStyle = color
  context.lineWidth = width
  context.lineCap = "round"
  context.lineJoin = "round"
  context.stroke()
}

function cordColor(colors: ReturnType<typeof readColors>, tone: Tone): string {
  if (tone === "failed") return colors.priority
  if (tone === "done" || tone === "running") return colors.verdigris
  return colors.ink
}

function threadNormal(from: LoomPoint, to: LoomPoint, sag: number, bow: number, t: number): LoomPoint {
  const before = threadPoint(from, to, sag, Math.max(0, t - 0.03), bow)
  const after = threadPoint(from, to, sag, Math.min(1, t + 0.03), bow)
  const dx = after.x - before.x
  const dy = after.y - before.y
  const length = Math.hypot(dx, dy) || 1
  return { x: -dy / length, y: dx / length }
}

function ringColor(colors: ReturnType<typeof readColors>, tone: Tone): string {
  if (tone === "failed") return colors.priority
  if (tone === "waiting") return colors.quiet
  return colors.verdigris
}

function ease(t: number): number {
  return t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2
}

function rgba(hex: string, alpha: number): string {
  const value = hex.trim()
  if (value.startsWith("rgb")) return value
  const raw = value.replace("#", "")
  const full = raw.length === 3 ? raw.split("").map((part) => part + part).join("") : raw
  const parsed = Number.parseInt(full, 16)
  if (!Number.isFinite(parsed) || full.length !== 6) return `rgba(20,20,20,${alpha})`
  return `rgba(${(parsed >> 16) & 255},${(parsed >> 8) & 255},${parsed & 255},${alpha})`
}
