"use client"

import { useRef } from "react"
import { gsap, useGSAP } from "@/components/marketing/gsap"

type Point = { x: number; y: number }

type Rect = {
  left: number
  right: number
  top: number
  bottom: number
  cy: number
  w: number
}

type Piece = {
  from: number
  to: number
  visible: boolean
  weight: number
}

type Path = {
  pts: Point[]
  seg: number[]
  total: number
  quiet: Point[][]
  pieces: Piece[]
}

function push(pts: Point[], point: Point) {
  const prev = pts[pts.length - 1]
  if (prev && Math.hypot(prev.x - point.x, prev.y - point.y) < 0.5) return
  pts.push(point)
}

function quad(from: Point, control: Point, to: Point, steps: number) {
  const pts: Point[] = []
  for (let step = 0; step <= steps; step++) {
    const t = step / steps
    const u = 1 - t
    pts.push({
      x: u * u * from.x + 2 * u * t * control.x + t * t * to.x,
      y: u * u * from.y + 2 * u * t * control.y + t * t * to.y,
    })
  }
  return pts
}

/** A row stitches through the gaps. A stack stitches down the left gutter so captions stay clear. */
function buildPath(host: HTMLElement): Path | null {
  const films = [...host.querySelectorAll<HTMLElement>("[data-film]")]
  if (films.length < 2) return null
  const origin = host.getBoundingClientRect()
  const rects: Rect[] = films.map((film) => {
    const rect = film.getBoundingClientRect()
    return {
      left: rect.left - origin.left,
      right: rect.right - origin.left,
      top: rect.top - origin.top,
      bottom: rect.bottom - origin.top,
      cy: (rect.top + rect.bottom) / 2 - origin.top,
      w: rect.width,
    }
  })
  const stacked = rects.every(
    (rect, index) => index === 0 || rect.top >= rects[index - 1].bottom - 8,
  )
  const spans: { pts: Point[]; visible: boolean }[] = []

  if (stacked) {
    const gutter = Math.max(10, rects[0].left - 18)
    const line: Point[] = []
    push(line, { x: gutter, y: Math.max(8, rects[0].top - 8) })
    for (const rect of rects) {
      push(line, { x: gutter, y: rect.cy })
      const depth = Math.min(22, rect.w * 0.12)
      const reach = rect.left + depth - gutter
      for (let step = 1; step <= 10; step++) {
        const t = step / 10
        push(line, {
          x: gutter + Math.sin(Math.PI * t) * reach,
          y: rect.cy,
        })
      }
      push(line, { x: gutter, y: rect.cy })
    }
    const last = rects[rects.length - 1]
    push(line, { x: gutter, y: last.bottom + 12 })
    spans.push({ pts: line, visible: true })
  } else {
    for (let index = 0; index < rects.length - 1; index++) {
      const from = rects[index]
      const to = rects[index + 1]
      const leave = { x: from.right, y: from.cy }
      const enter = { x: to.left, y: to.cy }
      const curve: Point[] = []
      if (index === 0) push(curve, { x: from.right - 16, y: from.cy })
      push(curve, leave)
      const bow = {
        x: (leave.x + enter.x) / 2,
        y: (leave.y + enter.y) / 2 + 34,
      }
      for (const point of quad(leave, bow, enter, 24)) push(curve, point)
      push(curve, { x: to.left + 16, y: to.cy })
      spans.push({ pts: curve, visible: true })
      if (index < rects.length - 2) {
        spans.push({
          pts: [
            { x: to.left + 16, y: to.cy },
            { x: to.right, y: to.cy },
          ],
          visible: false,
        })
      }
    }
  }

  return finishPath(spans)
}

function finishPath(spans: { pts: Point[]; visible: boolean }[]): Path | null {
  const pts: Point[] = []
  const seg = [0]
  const ranges: { from: number; to: number; visible: boolean }[] = []
  let total = 0
  for (const span of spans) {
    const from = total
    for (const point of span.pts) {
      const prev = pts[pts.length - 1]
      if (prev && Math.hypot(prev.x - point.x, prev.y - point.y) < 0.5) continue
      if (prev) {
        total += Math.hypot(point.x - prev.x, point.y - prev.y)
        seg.push(total)
      }
      pts.push(point)
    }
    if (total - from > 1) ranges.push({ from, to: total, visible: span.visible })
  }
  if (pts.length < 2 || total < 8 || ranges.length === 0) return null
  const hiddenCount = ranges.filter((range) => !range.visible).length
  const visibleCount = ranges.filter((range) => range.visible).length || 1
  const hiddenWeight = hiddenCount ? 0.08 : 0
  const visibleWeight = (1 - hiddenWeight * hiddenCount) / visibleCount
  return {
    pts,
    seg,
    total,
    quiet: spans.filter((span) => span.visible).map((span) => span.pts),
    pieces: ranges.map((range) => ({
      ...range,
      weight: range.visible ? visibleWeight : hiddenWeight,
    })),
  }
}

function travel(path: Path, amount: number) {
  let remain = Math.min(1, Math.max(0, amount))
  for (let index = 0; index < path.pieces.length; index++) {
    const piece = path.pieces[index]
    const last = index === path.pieces.length - 1
    if (piece.weight <= 0) continue
    if (remain <= piece.weight || last) {
      const local = Math.min(1, Math.max(0, remain / piece.weight))
      return {
        distance: piece.from + (piece.to - piece.from) * local,
        visible: piece.visible,
      }
    }
    remain -= piece.weight
  }
  return { distance: path.total, visible: true }
}

function pointAt(path: Path, distance: number, fallback: number) {
  const dist = Math.min(path.total, Math.max(0, distance))
  let index = 1
  while (index < path.seg.length - 1 && path.seg[index] < dist) index++
  const start = path.seg[index - 1]
  const span = path.seg[index] - start || 1
  const amount = (dist - start) / span
  const from = path.pts[index - 1]
  const to = path.pts[index]
  const dx = to.x - from.x
  const dy = to.y - from.y
  const length = Math.hypot(dx, dy)
  return {
    x: from.x + dx * amount,
    y: from.y + dy * amount,
    angle: length < 0.01 ? fallback : Math.atan2(dy, dx),
  }
}

function slice(path: Path, fromDist: number, toDist: number) {
  const start = Math.min(fromDist, toDist)
  const end = Math.max(fromDist, toDist)
  const from = pointAt(path, start, 0)
  const to = pointAt(path, end, 0)
  const pts: Point[] = [{ x: from.x, y: from.y }]
  for (let index = 1; index < path.pts.length; index++) {
    if (path.seg[index] > start && path.seg[index] < end) pts.push(path.pts[index])
  }
  pts.push({ x: to.x, y: to.y })
  return pts
}

function stroke(ctx: CanvasRenderingContext2D, pts: Point[], color: string, width: number) {
  if (pts.length < 2) return
  ctx.beginPath()
  ctx.moveTo(pts[0].x, pts[0].y)
  for (let index = 1; index < pts.length; index++) {
    ctx.lineTo(pts[index].x, pts[index].y)
  }
  ctx.strokeStyle = color
  ctx.lineWidth = width
  ctx.lineCap = "round"
  ctx.lineJoin = "round"
  ctx.stroke()
}

function drawNeedle(ctx: CanvasRenderingContext2D, x: number, y: number, angle: number) {
  ctx.save()
  ctx.translate(x, y)
  ctx.rotate(angle)
  ctx.strokeStyle = "#f7f7f7"
  ctx.fillStyle = "#f7f7f7"
  ctx.lineWidth = 1.25
  ctx.beginPath()
  ctx.moveTo(-16, 0)
  ctx.lineTo(8, 0)
  ctx.stroke()
  ctx.beginPath()
  ctx.ellipse(-11, 0, 3.4, 2.1, 0, 0, Math.PI * 2)
  ctx.stroke()
  ctx.beginPath()
  ctx.moveTo(7, -2.3)
  ctx.lineTo(16, 0)
  ctx.lineTo(7, 2.3)
  ctx.closePath()
  ctx.fill()
  ctx.restore()
}

export function ThreadNeedle() {
  const canvasRef = useRef<HTMLCanvasElement>(null)

  useGSAP(() => {
    const canvas = canvasRef.current
    const host = canvas?.parentElement
    const ctx = canvas?.getContext("2d")
    if (!canvas || !host || !ctx) return

    const state = { t: 0 }
    let path: Path | null = null
    let direction = 1
    let lastT = 0
    let inView = false
    let tween: gsap.core.Tween | null = null

    const paint = () => {
      const width = host.clientWidth
      const height = host.clientHeight
      ctx.clearRect(0, 0, width, height)
      if (!path) return
      for (const line of path.quiet) {
        stroke(ctx, line, "rgba(236,236,236,0.78)", 1.35)
      }
      const spot = travel(path, state.t)
      if (!spot.visible) return
      const tail = spot.distance - direction * 42
      stroke(ctx, slice(path, tail, spot.distance), "rgba(255,255,255,0.96)", 1.8)
      const tip = pointAt(path, spot.distance, 0)
      drawNeedle(ctx, tip.x, tip.y, tip.angle)
    }

    const measure = () => {
      const width = host.clientWidth
      const height = host.clientHeight
      if (width < 2 || height < 2) return
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      const nextW = Math.round(width * dpr)
      const nextH = Math.round(height * dpr)
      if (canvas.width !== nextW || canvas.height !== nextH) {
        canvas.width = nextW
        canvas.height = nextH
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      path = buildPath(host)
      paint()
    }

    const frame = () => {
      direction = state.t >= lastT ? 1 : -1
      lastT = state.t
      paint()
    }

    const motion = gsap.matchMedia()
    motion.add("(prefers-reduced-motion: no-preference)", () => {
      tween = gsap.to(state, {
        t: 1,
        duration: 9,
        ease: "none",
        yoyo: true,
        repeat: -1,
        paused: true,
        onUpdate: frame,
      })
    })
    motion.add("(prefers-reduced-motion: reduce)", () => {
      state.t = 1
    })

    const sync = () => {
      if (!tween) return
      if (inView && document.visibilityState === "visible") tween.play()
      else tween.pause()
    }

    const resize = new ResizeObserver(measure)
    resize.observe(host)
    const visibility = new IntersectionObserver(([entry]) => {
      inView = entry?.isIntersecting ?? false
      sync()
    })
    visibility.observe(host)
    document.addEventListener("visibilitychange", sync)
    measure()
    const later = window.setTimeout(measure, 300)

    return () => {
      window.clearTimeout(later)
      tween?.kill()
      motion.revert()
      resize.disconnect()
      visibility.disconnect()
      document.removeEventListener("visibilitychange", sync)
    }
  })

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 z-20 h-full w-full"
    />
  )
}
