import { numpyRecord, sampleRun, sampleStages, sampleWeek } from "@/lib/content/site"

/**
 * Illustrated evidence bench.
 * The sickle-cell run stops when extract hits its quota. Relate does not start.
 * The NumPy record is a separate resolve specimen, not one of the six papers.
 * Explain draws only the link the run can walk, then leaves the rest unresolved.
 */

const INK = "#141414"
const PAPER = "#f3f0ea"
const PAPER_LINE = "#e4e0d8"
const MIST = "#a3a3a3"
const HAIR = "#2a2a2a"
const VERDIGRIS = "#3c6e66"
const VERDIGRIS_MIST = "#b7ccc7"
const VERDIGRIS_SOFT = "#e6efed"
const BRICK = "#9f2d22"
const BRICK_SOFT = "#fde8e6"
const CREAM = "#d9d4cc"

export const BENCH_COMPLETE_AT = 23.55

const T = {
  query: 0,
  ingest: 1.45,
  parse: 5.05,
  extract: 7.85,
  stopped: 11.15,
  resolve: 13.55,
  link: 17.15,
  explain: 20.35,
  complete: BENCH_COMPLETE_AT,
} as const

const PHASES = [
  "query",
  "ingest",
  "parse",
  "extract",
  "stopped",
  "resolve",
  "link",
  "explain",
  "complete",
] as const

type Phase = (typeof PHASES)[number]

type Rect = { x: number; y: number; w: number; h: number }

type Mode = "wide" | "narrow"

type Layout = {
  mode: Mode
  w: number
  h: number
  query: Rect
  calendar: Rect
  pipeline: Rect
  pills: Rect[]
  bot: { x: number; y: number; scale: number }
  tray: Rect
  homes: Rect[]
  doc: Rect
  claim: Rect
  chain: Rect
  leftNodes: Rect[]
  rightNodes: Rect[]
  numpy: Rect
  caption: Rect
}

type Fonts = { sans: string; mono: string }

const BLOCKS = ["Title", "Authors", "Abstract", "Sections", "References", "Full text"]

const LEFT_CHAIN = [
  { title: "6 papers", sub: "Ingest done" },
  { title: "Parsed", sub: "Full text read" },
  { title: "Passage 182", sub: "Highlighted" },
  { title: "Claim", sub: "Stays on that passage" },
]

const RIGHT_CHAIN = [
  { title: "Evidence", sub: "Passage 182" },
  { title: "Limitation", sub: "Not stored" },
  { title: "Gap", sub: "Not started" },
  { title: "Problem", sub: "Not started" },
]

export function worldSize(cssWidth: number) {
  if (cssWidth < 640) return { w: 390, h: 980, mode: "narrow" as const }
  return { w: 1120, h: 620, mode: "wide" as const }
}

function clamp(value: number, min = 0, max = 1) {
  return Math.min(max, Math.max(min, value))
}

function lerp(from: number, to: number, t: number) {
  return from + (to - from) * t
}

function inv(value: number, start: number, end: number) {
  if (end === start) return value >= end ? 1 : 0
  return clamp((value - start) / (end - start))
}

function sampleBezier(t: number, a: number, b: number) {
  const o = 1 - t
  return 3 * o * o * t * a + 3 * o * t * t * b + t * t * t
}

function sampleBezierSlope(t: number, a: number, b: number) {
  const o = 1 - t
  return 3 * o * o * a + 6 * o * t * (b - a) + 3 * t * t * (1 - b)
}

/** CSS cubic-bezier(0.23, 1, 0.32, 1) and cubic-bezier(0.77, 0, 0.175, 1). */
function cubic(t: number, x1: number, y1: number, x2: number, y2: number) {
  const u = clamp(t)
  if (u === 0 || u === 1) return u
  let s = u
  for (let i = 0; i < 6; i += 1) {
    const slope = sampleBezierSlope(s, x1, x2)
    if (Math.abs(slope) < 1e-4) break
    s = clamp(s - (sampleBezier(s, x1, x2) - u) / slope)
  }
  return sampleBezier(s, y1, y2)
}

function easeOut(t: number) {
  return cubic(t, 0.23, 1, 0.32, 1)
}

function easeInOut(t: number) {
  return cubic(t, 0.77, 0, 0.175, 1)
}

function phaseAt(time: number) {
  let index = 0
  const starts = [
    T.query,
    T.ingest,
    T.parse,
    T.extract,
    T.stopped,
    T.resolve,
    T.link,
    T.explain,
    T.complete,
  ]
  for (let i = 0; i < starts.length; i += 1) {
    if (time >= starts[i]) index = i
  }
  return { index, id: PHASES[index] }
}

function blend(time: number, values: Record<Phase, number>, duration = 0.45) {
  const now = phaseAt(time)
  const current = values[now.id]
  const previous = now.index === 0 ? current : values[PHASES[now.index - 1]]
  const local = time - [T.query, T.ingest, T.parse, T.extract, T.stopped, T.resolve, T.link, T.explain, T.complete][now.index]
  return lerp(previous, current, easeInOut(clamp(local / duration)))
}

function paperMotion(index: number, time: number) {
  if (time < T.ingest) return { place: 0, scan: 0, check: 0, gather: 0 }
  if (time >= T.parse) return { place: 1, scan: 1, check: 1, gather: 1 }
  const local = time - T.ingest
  const start = index * 0.36
  return {
    place: easeOut(inv(local, start, start + 0.32)),
    scan: easeOut(inv(local, start + 0.14, start + 0.42)),
    check: easeOut(inv(local, start + 0.34, start + 0.5)),
    gather: easeInOut(inv(local, 2.5, 3.4)),
  }
}

function blockReveal(index: number, time: number) {
  if (time < T.parse) return 0
  const local = time - T.parse
  return easeOut(inv(local, 0.28 + index * 0.26, 0.58 + index * 0.26))
}

function layoutOf(mode: Mode): Layout {
  if (mode === "narrow") {
    const query = { x: 14, y: 12, w: 362, h: 70 }
    const calendar = { x: 14, y: 90, w: 362, h: 46 }
    const pipeline = { x: 14, y: 146, w: 362, h: 148 }
    const tray = { x: 92, y: 310, w: 284, h: 150 }
    const doc = { x: 92, y: 310, w: 284, h: 196 }
    const claim = { x: 92, y: 518, w: 284, h: 68 }
    const chain = { x: 14, y: 600, w: 362, h: 176 }
    const numpy = { x: 14, y: 824, w: 362, h: 96 }
    const caption = { x: 14, y: 932, w: 362, h: 36 }
    const homes = grid(tray, 3, 2)
    const columns = chainColumns(chain)
    return {
      mode,
      w: 390,
      h: 980,
      query,
      calendar,
      pipeline,
      pills: pillGrid(pipeline, 2),
      bot: { x: 44, y: 400, scale: 0.7 },
      tray,
      homes,
      doc,
      claim,
      chain,
      leftNodes: columns.left,
      rightNodes: columns.right,
      numpy,
      caption,
    }
  }

  const query = { x: 20, y: 14, w: 668, h: 70 }
  const calendar = { x: 704, y: 14, w: 396, h: 70 }
  const pipeline = { x: 20, y: 96, w: 1080, h: 52 }
  const tray = { x: 20, y: 164, w: 250, h: 220 }
  const doc = { x: 362, y: 164, w: 248, h: 246 }
  const claim = { x: 362, y: 422, w: 248, h: 80 }
  const chain = { x: 632, y: 164, w: 468, h: 206 }
  const numpy = { x: 632, y: 422, w: 468, h: 100 }
  const caption = { x: 20, y: 568, w: 1080, h: 36 }
  const columns = chainColumns(chain)
  return {
    mode,
    w: 1120,
    h: 620,
    query,
    calendar,
    pipeline,
    pills: pillGrid(pipeline, 6),
    bot: { x: 316, y: 468, scale: 0.9 },
    tray,
    homes: grid(tray, 3, 2),
    doc,
    claim,
    chain,
    leftNodes: columns.left,
    rightNodes: columns.right,
    numpy,
    caption,
  }
}

function grid(tray: Rect, cols: number, rows: number) {
  const pad = 10
  const gap = 8
  const w = (tray.w - pad * 2 - gap * (cols - 1)) / cols
  const h = (tray.h - pad * 2 - gap * (rows - 1)) / rows
  return Array.from({ length: cols * rows }, (_, index) => {
    const col = index % cols
    const row = Math.floor(index / cols)
    return {
      x: tray.x + pad + col * (w + gap),
      y: tray.y + pad + row * (h + gap),
      w,
      h,
    }
  })
}

function pillGrid(pipeline: Rect, columns: number) {
  const rows = Math.ceil(6 / columns)
  const gap = 8
  const w = (pipeline.w - gap * (columns - 1)) / columns
  const h = (pipeline.h - gap * (rows - 1)) / rows
  return Array.from({ length: 6 }, (_, index) => ({
    x: pipeline.x + (index % columns) * (w + gap),
    y: pipeline.y + Math.floor(index / columns) * (h + gap),
    w,
    h,
  }))
}

function chainColumns(area: Rect) {
  const title = 16
  const body = { x: area.x, y: area.y + title, w: area.w, h: area.h - title }
  const gap = 8
  const colGap = 10
  const w = (body.w - colGap) / 2
  const h = (body.h - gap * 3) / 4
  const nodes = (col: number) =>
    Array.from({ length: 4 }, (_, index) => ({
      x: body.x + col * (w + colGap),
      y: body.y + index * (h + gap),
      w,
      h,
    }))
  return { left: nodes(0), right: nodes(1) }
}

function fanRect(home: Rect, index: number, layout: Layout): Rect {
  const origin = layout.mode === "narrow" ? layout.tray : layout.doc
  return {
    x: origin.x + 12 + index * 8,
    y: origin.y + 12 + index * 6,
    w: home.w,
    h: home.h,
  }
}

function enterRect(home: Rect, index: number, layout: Layout): Rect {
  return {
    x: layout.w + 24 + index * 18,
    y: home.y - 16,
    w: home.w,
    h: home.h,
  }
}

function lerpRect(from: Rect, to: Rect, t: number): Rect {
  return {
    x: lerp(from.x, to.x, t),
    y: lerp(from.y, to.y, t),
    w: lerp(from.w, to.w, t),
    h: lerp(from.h, to.h, t),
  }
}

function paperRect(index: number, time: number, layout: Layout) {
  const home = layout.homes[index]
  const motion = paperMotion(index, time)
  const fan = fanRect(home, index, layout)
  const enter = enterRect(home, index, layout)
  const staged = lerpRect(enter, fan, motion.place)
  return { rect: lerpRect(staged, home, motion.gather), motion }
}

type PillView = {
  title: string
  detail: string
  badge: string
  tone: "dim" | "active" | "done" | "stop" | "wait"
}

function pillView(index: number, time: number): PillView {
  const phase = phaseAt(time).id
  const titles = ["Ingest", "Parse", "Extract", "Relate", "Resolve", "Explain"]
  const title = titles[index] ?? ""
  const dim = { title, detail: "Not started", badge: "", tone: "dim" as const }

  if (index === 0) {
    if (time < T.ingest) return dim
    if (phase === "ingest") return { title, detail: sampleStages[0].detail, badge: "Scanning", tone: "active" }
    return { title, detail: sampleStages[0].detail, badge: sampleStages[0].state, tone: "done" }
  }
  if (index === 1) {
    if (time < T.parse) return dim
    if (phase === "parse") return { title, detail: sampleStages[1].detail, badge: "Reading", tone: "active" }
    return { title, detail: sampleStages[1].detail, badge: sampleStages[1].state, tone: "done" }
  }
  if (index === 2) {
    if (time < T.extract) return dim
    if (phase === "extract") return { title, detail: "Passage 182", badge: "Marking", tone: "active" }
    return { title, detail: sampleStages[2].detail, badge: sampleStages[2].state, tone: "stop" }
  }
  if (index === 3) {
    if (time < T.stopped) return dim
    return { title, detail: sampleStages[3].detail, badge: sampleStages[3].state, tone: "wait" }
  }
  if (index === 4) {
    if (time < T.resolve) return dim
    if (phase === "resolve") return { title, detail: "DOI, PMID, title", badge: "Joining", tone: "active" }
    return { title, detail: numpyRecord.venue, badge: "Record", tone: "done" }
  }
  if (time < T.explain) return dim
  if (phase === "explain") return { title, detail: "The chain", badge: "Checking", tone: "active" }
  return { title, detail: "Chain stops", badge: "Unresolved", tone: "wait" }
}

function reach(
  sx: number,
  sy: number,
  tx: number,
  ty: number,
  upper: number,
  lower: number,
  bend: number,
) {
  const dx = tx - sx
  const dy = ty - sy
  const dist = Math.hypot(dx, dy) || 1
  const max = upper + lower - 1
  const min = Math.abs(upper - lower) + 1
  const d = Math.min(max, Math.max(min, dist))
  const nx = (dx / dist) * d
  const ny = (dy / dist) * d
  const angle = Math.atan2(ny, nx)
  const cos = clamp((upper * upper + d * d - lower * lower) / (2 * upper * d), -1, 1)
  const elbow = angle + bend * Math.acos(cos)
  return {
    ex: sx + Math.cos(elbow) * upper,
    ey: sy + Math.sin(elbow) * upper,
    hx: sx + nx,
    hy: sy + ny,
  }
}

export function renderBench(
  ctx: CanvasRenderingContext2D,
  cssWidth: number,
  cssHeight: number,
  dpr: number,
  seconds: number,
  reduced: boolean,
  fonts: Fonts,
) {
  const time = reduced ? BENCH_COMPLETE_AT + 1.2 : seconds
  const spec = worldSize(cssWidth)
  const layout = layoutOf(spec.mode)
  const fit = Math.min(cssWidth / layout.w, (cssHeight > 0 ? cssHeight : cssWidth) / layout.h)

  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  ctx.clearRect(0, 0, cssWidth, cssHeight)
  ctx.fillStyle = INK
  ctx.fillRect(0, 0, cssWidth, cssHeight)

  ctx.setTransform(dpr * fit, 0, 0, dpr * fit, 0, 0)
  const camera = frameCamera(time, reduced, layout)
  ctx.translate(layout.w / 2, layout.h / 2)
  ctx.scale(camera.scale, camera.scale)
  ctx.translate(-camera.x, -camera.y)

  ctx.lineJoin = "round"
  ctx.lineCap = "round"
  drawField(ctx, layout)
  drawQuery(ctx, layout, time, fonts)
  drawCalendar(ctx, layout, time, fonts)
  drawPipeline(ctx, layout, time, fonts)

  const papers = layout.homes.map((_, index) => paperRect(index, time, layout))
  const pose = botPose(time, reduced, layout)
  drawTray(ctx, layout, time, fonts)
  papers.forEach((paper, index) => {
    if (paper.motion.place <= 0 && time < T.parse) return
    drawPaper(ctx, paper.rect, index, paper.motion.scan, paper.motion.check, 1, fonts)
  })
  drawDocument(ctx, layout, time, fonts)
  drawClaim(ctx, layout, time, fonts)
  drawChains(ctx, layout, time, fonts)
  drawNumpy(ctx, layout, time, fonts)
  if (pose.beam) drawBeam(ctx, pose.sensor, pose.beam, pose.beamStrength)
  drawBot(ctx, pose)
  drawCaption(ctx, layout, time, fonts)

  return phaseAt(time).id
}

function frameCamera(time: number, reduced: boolean, layout: Layout) {
  void time
  void reduced
  return { x: layout.w / 2, y: layout.h / 2, scale: 1 }
}

function drawField(ctx: CanvasRenderingContext2D, layout: Layout) {
  ctx.save()
  ctx.beginPath()
  ctx.rect(-40, -40, layout.w + 80, layout.h + 80)
  ctx.clip()
  ctx.fillStyle = "rgba(255,255,255,0.035)"
  for (let x = 18; x < layout.w; x += 22) {
    for (let y = 18; y < layout.h; y += 22) {
      ctx.beginPath()
      ctx.arc(x, y, 0.7, 0, Math.PI * 2)
      ctx.fill()
    }
  }
  ctx.restore()
}

function panel(
  ctx: CanvasRenderingContext2D,
  rect: Rect,
  fill: string,
  stroke: string,
  radius: number,
  shadow = true,
) {
  ctx.save()
  ctx.beginPath()
  ctx.roundRect(rect.x, rect.y, rect.w, rect.h, radius)
  if (shadow) {
    ctx.shadowColor = "rgba(0,0,0,0.28)"
    ctx.shadowBlur = 16
    ctx.shadowOffsetY = 8
  }
  ctx.fillStyle = fill
  ctx.fill()
  ctx.shadowColor = "transparent"
  ctx.strokeStyle = stroke
  ctx.lineWidth = 1
  ctx.stroke()
  ctx.restore()
}

function font(fonts: Fonts, size: number, weight: number, mono = false) {
  return `${weight} ${size}px ${mono ? fonts.mono : fonts.sans}`
}

function wrapText(ctx: CanvasRenderingContext2D, text: string, maxWidth: number) {
  const words = text.split(" ")
  const lines: string[] = []
  let line = ""
  for (const word of words) {
    const next = line ? `${line} ${word}` : word
    if (line && ctx.measureText(next).width > maxWidth) {
      lines.push(line)
      line = word
    } else {
      line = next
    }
  }
  if (line) lines.push(line)
  return lines
}

function drawQuery(ctx: CanvasRenderingContext2D, layout: Layout, time: number, fonts: Fonts) {
  const appear = easeOut(inv(time, 0.05, 0.55))
  if (appear <= 0) return
  ctx.save()
  ctx.globalAlpha = appear
  const rect = { ...layout.query, y: layout.query.y + (1 - appear) * 10 }
  panel(ctx, rect, PAPER, "#e7e5e1", 16)
  ctx.font = font(fonts, 10, 600)
  ctx.fillStyle = VERDIGRIS
  ctx.textBaseline = "top"
  ctx.textAlign = "left"
  ctx.fillText("RESEARCH QUESTION", rect.x + 14, rect.y + 10)
  ctx.font = font(fonts, layout.mode === "wide" ? 16 : 14, 600, true)
  ctx.fillStyle = INK
  const lines = wrapText(ctx, sampleRun.query, rect.w - 28).slice(0, 2)
  lines.forEach((line, index) => {
    ctx.fillText(line, rect.x + 14, rect.y + 26 + index * 18)
  })
  const idAlpha = easeOut(inv(time, 0.35, 0.8))
  ctx.globalAlpha = appear * idAlpha
  ctx.font = font(fonts, 11, 500, true)
  ctx.fillStyle = "#6f6f6f"
  ctx.fillText(sampleRun.id, rect.x + 14, rect.y + rect.h - 22)
  ctx.restore()
}

function drawCalendar(ctx: CanvasRenderingContext2D, layout: Layout, time: number, fonts: Fonts) {
  const appear = easeOut(inv(time, 0.4, 0.95))
  if (appear <= 0) return
  ctx.save()
  ctx.globalAlpha = appear
  const rect = layout.calendar
  ctx.font = font(fonts, 10, 600)
  ctx.fillStyle = VERDIGRIS_MIST
  ctx.textBaseline = "top"
  ctx.textAlign = "left"
  ctx.fillText(sampleRun.weekLabel.toUpperCase(), rect.x, rect.y + 2)
  const gap = 6
  const chipW = (rect.w - gap * 6) / 7
  const chipH = layout.mode === "wide" ? 40 : 28
  const y = rect.y + (layout.mode === "wide" ? 20 : 16)
  sampleWeek.forEach((day, index) => {
    const x = rect.x + index * (chipW + gap)
    const active = day.id === sampleRun.dayId
    ctx.beginPath()
    ctx.roundRect(x, y, chipW, chipH, 8)
    ctx.fillStyle = active ? VERDIGRIS : "#1c1c1c"
    ctx.fill()
    ctx.strokeStyle = active ? VERDIGRIS : HAIR
    ctx.lineWidth = 1
    ctx.stroke()
    ctx.textAlign = "center"
    ctx.font = font(fonts, 9, 500)
    ctx.fillStyle = active ? "rgba(255,255,255,0.76)" : MIST
    ctx.fillText(day.label.toUpperCase(), x + chipW / 2, y + 4)
    ctx.font = font(fonts, 13, 600, true)
    ctx.fillStyle = active ? "#ffffff" : "#f4f1ec"
    ctx.fillText(day.date, x + chipW / 2, y + (layout.mode === "wide" ? 16 : 13))
  })
  ctx.restore()
}

function drawPipeline(ctx: CanvasRenderingContext2D, layout: Layout, time: number, fonts: Fonts) {
  layout.pills.forEach((rect, index) => {
    const view = pillView(index, time)
    ctx.beginPath()
    ctx.roundRect(rect.x, rect.y, rect.w, rect.h, 12)
    ctx.fillStyle = view.tone === "dim" ? "rgba(255,255,255,0.03)" : "#1b1b1b"
    ctx.fill()
    ctx.strokeStyle =
      view.tone === "active" ? VERDIGRIS : view.tone === "stop" ? BRICK : view.tone === "dim" ? "#2a2a2a" : HAIR
    ctx.lineWidth = view.tone === "active" || view.tone === "stop" ? 1.5 : 1
    ctx.stroke()

    const titleColor = view.tone === "dim" ? "#6f6f6f" : "#f4f1ec"
    const detailColor = view.tone === "dim" ? "#5c5c5c" : MIST
    ctx.textBaseline = "top"
    ctx.textAlign = "left"
    ctx.font = font(fonts, layout.mode === "wide" ? 12 : 11, 600)
    ctx.fillStyle = titleColor
    ctx.fillText(view.title.toUpperCase(), rect.x + 10, rect.y + 8)
    const detailY = rect.y + (layout.mode === "wide" ? 28 : 24)
    const badge = view.badge.toUpperCase()
    ctx.font = font(fonts, 10, 600)
    const badgeW = view.badge ? ctx.measureText(badge).width : 0
    ctx.font = font(fonts, layout.mode === "wide" ? 11 : 10, 500)
    ctx.fillStyle = detailColor
    const detail = fitText(ctx, view.detail, rect.w - 20 - (badgeW > 0 ? badgeW + 8 : 0))
    ctx.fillText(detail, rect.x + 10, detailY)
    if (!view.badge) return
    const badgeColor =
      view.tone === "stop" ? BRICK_SOFT : view.tone === "done" || view.tone === "active" ? VERDIGRIS_MIST : MIST
    ctx.font = font(fonts, 10, 600)
    ctx.fillStyle = badgeColor
    ctx.textAlign = "right"
    ctx.fillText(badge, rect.x + rect.w - 10, detailY)
  })

  const marker = easeOut(inv(time, T.stopped, T.stopped + 0.4))
  if (marker <= 0) return
  const pill = layout.pills[2]
  ctx.save()
  ctx.globalAlpha = marker
  const x = pill.x + pill.w - 18
  const y = pill.y + 6
  ctx.beginPath()
  ctx.roundRect(x, y, 10, 10, 2)
  ctx.fillStyle = BRICK
  ctx.fill()
  ctx.fillStyle = BRICK_SOFT
  ctx.fillRect(x + 2.5, y + 2.5, 1.6, 5)
  ctx.fillRect(x + 5.8, y + 2.5, 1.6, 5)
  ctx.restore()
}

function fitText(ctx: CanvasRenderingContext2D, text: string, maxWidth: number) {
  if (ctx.measureText(text).width <= maxWidth) return text
  let next = text
  while (next.length > 1 && ctx.measureText(`${next}…`).width > maxWidth) next = next.slice(0, -1)
  return `${next}…`
}

function drawTray(ctx: CanvasRenderingContext2D, layout: Layout, time: number, fonts: Fonts) {
  const seen = easeOut(inv(time, T.ingest, T.ingest + 0.3))
  const focus = blend(time, {
    query: 0.35,
    ingest: 1,
    parse: 0.85,
    extract: 0.45,
    stopped: 0.7,
    resolve: 0.28,
    link: 0.55,
    explain: 0.8,
    complete: 1,
  })
  ctx.save()
  ctx.globalAlpha = Math.max(seen, 0.25) * focus
  ctx.beginPath()
  ctx.roundRect(layout.tray.x, layout.tray.y, layout.tray.w, layout.tray.h, 18)
  ctx.strokeStyle = "rgba(183,204,199,0.35)"
  ctx.lineWidth = 1
  ctx.stroke()
  ctx.restore()

  const label = easeOut(inv(time, T.ingest + 2.7, T.ingest + 3.3))
  if (label <= 0) return
  ctx.save()
  ctx.globalAlpha = label * focus
  ctx.font = font(fonts, 10, 600)
  ctx.fillStyle = VERDIGRIS_MIST
  ctx.textBaseline = "bottom"
  ctx.textAlign = "left"
  ctx.fillText("INGEST  ·  6 PAPERS  ·  DONE", layout.tray.x + 12, layout.tray.y - 6)
  ctx.restore()
}

const LINE_MASKS = [
  [0.92, 0.7, 0.84],
  [0.8, 0.88, 0.62],
  [0.86, 0.66, 0.78],
  [0.74, 0.9, 0.68],
  [0.88, 0.72, 0.6],
  [0.7, 0.84, 0.9],
]

function drawPaper(
  ctx: CanvasRenderingContext2D,
  rect: Rect,
  index: number,
  scan: number,
  check: number,
  alpha: number,
  fonts: Fonts,
) {
  ctx.save()
  ctx.globalAlpha = alpha
  panel(ctx, rect, PAPER, "#e7e5e1", 10)
  ctx.font = font(fonts, 10, 600)
  ctx.fillStyle = INK
  ctx.textBaseline = "top"
  ctx.textAlign = "left"
  ctx.fillText(`PAPER ${String(index + 1).padStart(2, "0")}`, rect.x + 8, rect.y + 8)
  const lines = LINE_MASKS[index] ?? LINE_MASKS[0]
  lines.forEach((width, line) => {
    ctx.fillStyle = PAPER_LINE
    ctx.fillRect(rect.x + 8, rect.y + 26 + line * 8, (rect.w - 16) * width, 3)
  })
  if (scan > 0 && scan < 1) {
    const y = rect.y + 22 + scan * (rect.h - 30)
    ctx.strokeStyle = VERDIGRIS
    ctx.globalAlpha = alpha * 0.85
    ctx.lineWidth = 1.5
    ctx.beginPath()
    ctx.moveTo(rect.x + 6, y)
    ctx.lineTo(rect.x + rect.w - 6, y)
    ctx.stroke()
  }
  if (check > 0) {
    ctx.globalAlpha = alpha * check
    const cx = rect.x + rect.w - 14
    const cy = rect.y + 14
    ctx.translate(cx, cy)
    ctx.scale(lerp(0.92, 1, check), lerp(0.92, 1, check))
    ctx.beginPath()
    ctx.arc(0, 0, 6, 0, Math.PI * 2)
    ctx.fillStyle = VERDIGRIS
    ctx.fill()
    ctx.strokeStyle = "#ffffff"
    ctx.lineWidth = 1.4
    ctx.beginPath()
    ctx.moveTo(-3, 0)
    ctx.lineTo(-1, 2.2)
    ctx.lineTo(3.2, -2.4)
    ctx.stroke()
  }
  ctx.restore()
}

function drawDocument(ctx: CanvasRenderingContext2D, layout: Layout, time: number, fonts: Fonts) {
  const alpha = blend(time, {
    query: 0,
    ingest: 0,
    parse: 1,
    extract: 1,
    stopped: 1,
    resolve: 0.16,
    link: 1,
    explain: 0,
    complete: 0,
  })
  if (alpha <= 0.02) return
  const rect = layout.doc
  ctx.save()
  ctx.globalAlpha = alpha
  panel(ctx, rect, PAPER, "#e7e5e1", 16)
  ctx.font = font(fonts, 10, 600)
  ctx.fillStyle = VERDIGRIS
  ctx.textBaseline = "top"
  ctx.textAlign = "left"
  ctx.fillText("PAPER 01  ·  FULL TEXT", rect.x + 14, rect.y + 12)

  const skeleton = 1 - blockReveal(0, time)
  if (skeleton > 0) {
    ctx.globalAlpha = alpha * skeleton
    for (let i = 0; i < 7; i += 1) {
      ctx.fillStyle = PAPER_LINE
      ctx.fillRect(rect.x + 14, rect.y + 40 + i * 16, (rect.w - 28) * (0.55 + ((i * 3) % 5) * 0.08), 4)
    }
  }

  const highlight = easeOut(inv(time, T.extract + 0.1, T.extract + 0.7))
  BLOCKS.forEach((label, index) => {
    const shown = blockReveal(index, time)
    if (shown <= 0) return
    const y = rect.y + 34 + index * (layout.mode === "narrow" ? 20 : 22)
    ctx.globalAlpha = alpha * shown
    const isPassage = index === 3 && highlight > 0
    if (isPassage) {
      ctx.beginPath()
      ctx.roundRect(rect.x + 12, y - 2, rect.w - 24, 22, 6)
      ctx.fillStyle = `rgba(230,239,237,${highlight})`
      ctx.fill()
      ctx.strokeStyle = VERDIGRIS
      ctx.lineWidth = 1
      ctx.stroke()
    }
    ctx.font = font(fonts, 11, 600)
    ctx.fillStyle = INK
    ctx.textAlign = "left"
    ctx.fillText(isPassage ? "Passage 182" : label, rect.x + 16, y + 2)
  })

  const quota = easeInOut(inv(time, T.extract + 0.55, T.stopped + 0.15))
  if (quota > 0) {
    ctx.globalAlpha = alpha
    const bar = { x: rect.x + 14, y: rect.y + rect.h - 22, w: rect.w - 28, h: 6 }
    ctx.beginPath()
    ctx.roundRect(bar.x, bar.y, bar.w, bar.h, 3)
    ctx.fillStyle = "#e7e5e1"
    ctx.fill()
    ctx.beginPath()
    ctx.roundRect(bar.x, bar.y, Math.max(6, bar.w * quota), bar.h, 3)
    ctx.fillStyle = VERDIGRIS
    ctx.fill()
    if (time >= T.stopped) {
      ctx.font = font(fonts, 10, 600)
      ctx.fillStyle = BRICK
      ctx.textAlign = "right"
      ctx.fillText("QUOTA EXHAUSTED", rect.x + rect.w - 14, rect.y + rect.h - 38)
    }
  }

  if (time >= T.parse + 2.2 && time < T.extract + 0.2) {
    ctx.globalAlpha = alpha * easeOut(inv(time, T.parse + 2.15, T.parse + 2.5))
    ctx.font = font(fonts, 10, 600)
    ctx.fillStyle = VERDIGRIS
    ctx.textAlign = "right"
    ctx.fillText("PARSE  ·  DONE", rect.x + rect.w - 14, rect.y + rect.h - 34)
  }
  ctx.restore()
}

function drawClaim(ctx: CanvasRenderingContext2D, layout: Layout, time: number, fonts: Fonts) {
  const rise = easeOut(inv(time, T.extract + 0.7, T.extract + 1.35))
  const alpha =
    rise *
    blend(time, {
      query: 0,
      ingest: 0,
      parse: 0,
      extract: 1,
      stopped: 1,
      resolve: 0.12,
      link: 1,
      explain: 0,
      complete: 0,
    })
  if (alpha <= 0.02) return
  const rect = { ...layout.claim, y: layout.claim.y + (1 - rise) * 28 }
  const passage = passageAnchor(layout)
  const rail = layout.doc.x + layout.doc.w - 16
  ctx.save()
  ctx.globalAlpha = alpha
  ctx.strokeStyle = VERDIGRIS
  ctx.lineWidth = 1.6
  ctx.beginPath()
  ctx.moveTo(passage.x, passage.y)
  ctx.lineTo(rail, passage.y)
  ctx.lineTo(rail, rect.y)
  ctx.stroke()
  ctx.fillStyle = VERDIGRIS
  ctx.beginPath()
  ctx.arc(passage.x, passage.y, 2.4, 0, Math.PI * 2)
  ctx.arc(rail, rect.y, 2.4, 0, Math.PI * 2)
  ctx.fill()
  panel(ctx, rect, "#ffffff", VERDIGRIS, 14)
  ctx.font = font(fonts, 10, 600)
  ctx.fillStyle = VERDIGRIS
  ctx.textBaseline = "top"
  ctx.textAlign = "left"
  ctx.fillText("CLAIM", rect.x + 12, rect.y + 10)
  ctx.font = font(fonts, 13, 600)
  ctx.fillStyle = INK
  const lines = wrapText(ctx, "Claim stays on that passage.", rect.w - 24)
  lines.forEach((line, index) => ctx.fillText(line, rect.x + 12, rect.y + 26 + index * 16))
  ctx.font = font(fonts, 10, 500, true)
  ctx.fillStyle = "#6f6f6f"
  ctx.fillText("Source  ·  Passage 182", rect.x + 12, rect.y + rect.h - 20)
  ctx.restore()
}

function passageAnchor(layout: Layout) {
  const step = layout.mode === "narrow" ? 20 : 22
  return { x: layout.doc.x + layout.doc.w - 28, y: layout.doc.y + 34 + 3 * step + 8 }
}

function strokeCurve(
  ctx: CanvasRenderingContext2D,
  x1: number,
  y1: number,
  x2: number,
  y2: number,
  amount: number,
  bend: number,
  color: string,
  width: number,
) {
  if (amount <= 0) return
  const mx = (x1 + x2) / 2 + (y2 - y1) * bend
  const my = (y1 + y2) / 2 + (x1 - x2) * bend
  const steps = 32
  const count = Math.max(2, Math.round(steps * amount))
  ctx.beginPath()
  for (let i = 0; i <= count; i += 1) {
    const s = (i / count) * amount
    const o = 1 - s
    const x = o * o * x1 + 2 * o * s * mx + s * s * x2
    const y = o * o * y1 + 2 * o * s * my + s * s * y2
    if (i === 0) ctx.moveTo(x, y)
    else ctx.lineTo(x, y)
  }
  ctx.strokeStyle = color
  ctx.lineWidth = width
  ctx.stroke()
}

function drawChains(ctx: CanvasRenderingContext2D, layout: Layout, time: number, fonts: Fonts) {
  const alpha = blend(time, {
    query: 0,
    ingest: 0,
    parse: 0,
    extract: 0,
    stopped: 0,
    resolve: 0,
    link: 1,
    explain: 1,
    complete: 1,
  })
  if (alpha <= 0.02) return
  const drawAmount = easeInOut(inv(time, T.link + 0.15, T.link + 1.7))
  const explainAmount = easeInOut(inv(time, T.explain + 0.15, T.explain + 1.5))
  ctx.save()
  ctx.globalAlpha = alpha
  ctx.font = font(fonts, 10, 600)
  ctx.fillStyle = VERDIGRIS_MIST
  ctx.textBaseline = "top"
  ctx.textAlign = "left"
  ctx.fillText("THE RUN", layout.leftNodes[0].x, layout.chain.y)
  ctx.fillText("FINDING", layout.rightNodes[0].x, layout.chain.y)

  for (let index = 1; index < LEFT_CHAIN.length; index += 1) {
    const shown = easeOut(inv(drawAmount, index * 0.18, index * 0.18 + 0.28))
    const from = layout.leftNodes[index - 1]
    const to = layout.leftNodes[index]
    strokeCurve(
      ctx,
      from.x + from.w / 2,
      from.y + from.h,
      to.x + to.w / 2,
      to.y,
      shown,
      0.04,
      VERDIGRIS_MIST,
      1.25,
    )
  }
  LEFT_CHAIN.forEach((node, index) => {
    const shown = easeOut(inv(drawAmount, index * 0.18, index * 0.18 + 0.28))
    drawNode(ctx, layout.leftNodes[index], node.title, node.sub, "solid", shown, fonts)
  })

  const linkNote =
    easeOut(inv(time, T.link + 1.15, T.link + 1.7)) * (1 - easeOut(inv(time, T.explain, T.explain + 0.35)))
  if (linkNote > 0) {
    ctx.globalAlpha = alpha * linkNote
    ctx.font = font(fonts, 12, 600)
    ctx.fillStyle = "#f4f1ec"
    ctx.fillText("Claim stays on that passage.", layout.chain.x, layout.chain.y + layout.chain.h + 8)
  }

  RIGHT_CHAIN.forEach((node, index) => {
    const open = index === 0 ? explainAmount : easeOut(inv(explainAmount, 0.35 + index * 0.12, 0.55 + index * 0.12))
    const tone = index === 0 ? "solid" : "open"
    drawNode(ctx, layout.rightNodes[index], node.title, node.sub, tone, Math.max(0.35, open) * (index === 0 ? 1 : 0.9), fonts)
  })

  const evidence = layout.rightNodes[0]
  const claim = layout.leftNodes[3]
  strokeCurve(
    ctx,
    claim.x + claim.w,
    claim.y + claim.h / 2,
    evidence.x,
    evidence.y + evidence.h / 2,
    explainAmount,
    0.12,
    VERDIGRIS_MIST,
    1.25,
  )
  const limit = layout.rightNodes[1]
  strokeCurve(
    ctx,
    evidence.x + evidence.w / 2,
    evidence.y + evidence.h,
    limit.x + limit.w / 2,
    limit.y,
    Math.min(explainAmount, 0.42),
    0.02,
    BRICK_SOFT,
    1.25,
  )

  const note = easeOut(inv(time, T.explain + 1.35, T.explain + 2))
  if (note > 0) {
    ctx.globalAlpha = alpha * note
    ctx.font = font(fonts, layout.mode === "wide" ? 12 : 11, 500)
    ctx.fillStyle = "#f4f1ec"
    const lines = wrapText(ctx, "A gap is proposed only when the chain can be walked.", layout.chain.w)
    lines.forEach((line, index) => {
      ctx.fillText(line, layout.chain.x, layout.chain.y + layout.chain.h + 8 + index * 14)
    })
  }
  ctx.restore()
}

function drawNode(
  ctx: CanvasRenderingContext2D,
  rect: Rect,
  title: string,
  sub: string,
  tone: "solid" | "open",
  alpha: number,
  fonts: Fonts,
) {
  if (alpha <= 0) return
  ctx.save()
  ctx.globalAlpha *= alpha
  ctx.beginPath()
  ctx.roundRect(rect.x, rect.y, rect.w, rect.h, 10)
  if (tone === "solid") {
    ctx.fillStyle = PAPER
    ctx.fill()
    ctx.strokeStyle = "#e7e5e1"
  } else {
    ctx.fillStyle = "rgba(255,255,255,0.02)"
    ctx.fill()
    ctx.setLineDash([3, 3])
    ctx.strokeStyle = "#6f6f6f"
  }
  ctx.lineWidth = 1
  ctx.stroke()
  ctx.setLineDash([])
  ctx.font = font(fonts, 11, 600)
  ctx.fillStyle = tone === "solid" ? INK : VERDIGRIS_MIST
  ctx.textBaseline = "top"
  ctx.textAlign = "left"
  ctx.fillText(fitText(ctx, title, rect.w - 16), rect.x + 8, rect.y + 7)
  ctx.font = font(fonts, 10, 500)
  ctx.fillStyle = tone === "solid" ? "#6f6f6f" : MIST
  ctx.fillText(fitText(ctx, sub, rect.w - 16), rect.x + 8, rect.y + 22)
  ctx.restore()
}

function drawNumpy(ctx: CanvasRenderingContext2D, layout: Layout, time: number, fonts: Fonts) {
  const alpha = blend(time, {
    query: 0,
    ingest: 0,
    parse: 0,
    extract: 0,
    stopped: 0,
    resolve: 1,
    link: 0.85,
    explain: 0.9,
    complete: 1,
  })
  if (alpha <= 0.02) return
  const local = Math.max(0, time - T.resolve)
  const joined = easeInOut(inv(local, 0.2, 1.7))
  const rect = layout.numpy
  ctx.save()
  ctx.globalAlpha = alpha
  panel(ctx, rect, "#1b1b1b", joined > 0.85 ? VERDIGRIS : HAIR, 14, false)
  ctx.font = font(fonts, 10, 600)
  ctx.fillStyle = VERDIGRIS_MIST
  ctx.textBaseline = "top"
  ctx.textAlign = "left"
  ctx.fillText("RESOLVED RECORD", rect.x + 12, rect.y + 10)

  const chips = [
    { k: "DOI", x: rect.x + 16, y: rect.y + 36 },
    { k: "PMID", x: rect.x + rect.w - 72, y: rect.y + 36 },
    { k: "TITLE", x: rect.x + 16, y: rect.y + rect.h - 28 },
    { k: "JOURNAL", x: rect.x + rect.w - 92, y: rect.y + rect.h - 28 },
  ]
  const slots = [0, 1, 2, 3].map((index) => ({
    x: rect.x + 12,
    y: rect.y + 28 + index * 15,
  }))

  if (joined < 0.98 && time < T.link) {
    chips.forEach((chip, index) => {
      const slot = slots[index]
      const x = lerp(chip.x, slot.x, joined)
      const y = lerp(chip.y, slot.y, joined)
      ctx.globalAlpha = alpha * (1 - easeOut(inv(joined, 0.62, 0.84)))
      ctx.font = font(fonts, 11, 600, true)
      ctx.fillStyle = VERDIGRIS_MIST
      ctx.fillText(chip.k, x, y)
    })
  }

  ctx.globalAlpha = alpha * easeOut(inv(joined, 0.78, 1))
  ctx.font = font(fonts, layout.mode === "wide" ? 13 : 12, 600)
  ctx.fillStyle = "#f4f1ec"
  ctx.fillText(fitText(ctx, numpyRecord.title, rect.w - 24), rect.x + 12, rect.y + 28)
  ctx.font = font(fonts, 11, 500)
  ctx.fillStyle = MIST
  ctx.fillText(numpyRecord.venue, rect.x + 12, rect.y + 46)
  ctx.font = font(fonts, 10, 500, true)
  ctx.fillStyle = VERDIGRIS_MIST
  ctx.fillText(`doi:${numpyRecord.doi}`, rect.x + 12, rect.y + 64)
  ctx.fillText(`PMID ${numpyRecord.pmid}`, rect.x + 12, rect.y + rect.h - 18)
  ctx.restore()
}

function drawCaption(ctx: CanvasRenderingContext2D, layout: Layout, time: number, fonts: Fonts) {
  const appear = easeOut(inv(time, T.explain + 1.6, T.complete))
  if (appear <= 0) return
  ctx.save()
  ctx.globalAlpha = appear
  ctx.font = font(fonts, layout.mode === "wide" ? 16 : 14, 600)
  ctx.fillStyle = "#f4f1ec"
  ctx.textAlign = "center"
  ctx.textBaseline = "middle"
  ctx.fillText("A claim you can walk back.", layout.caption.x + layout.caption.w / 2, layout.caption.y + layout.caption.h / 2)
  ctx.restore()
}

type Beam = { x: number; y: number }

function station(time: number, layout: Layout) {
  const phase = phaseAt(time).id
  const papers = layout.homes.map((_, index) => paperRect(index, time, layout))
  let x = layout.bot.x
  let y = layout.bot.y
  let beam: Beam | null = null
  let beamStrength = 0

  if (phase === "ingest") {
    const local = time - T.ingest
    const slot = clamp(local / 0.36, 0, 5)
    const index = Math.min(5, Math.floor(slot))
    const paper = papers[Math.min(5, local >= 2.45 ? 5 : index)]
    x = layout.bot.x
    y = clamp(paper.rect.y + paper.rect.h * 0.35, layout.tray.y + 24, layout.tray.y + layout.tray.h - 20)
    if (paper.motion.scan > 0 && paper.motion.scan < 1 && paper.rect.x < layout.w - 8) {
      beam = {
        x: paper.rect.x + paper.rect.w * 0.55,
        y: paper.rect.y + 16 + paper.motion.scan * Math.max(10, paper.rect.h - 26),
      }
      const reach = Math.hypot(beam.x - x, beam.y - (y - 36 * layout.bot.scale))
      beamStrength = reach < 260 ? Math.sin(paper.motion.scan * Math.PI) : 0
    }
  } else if (phase === "parse" || phase === "extract" || phase === "stopped" || phase === "link") {
    x = layout.bot.x
    y = layout.doc.y + layout.doc.h * 0.46
    if (phase === "parse") {
      const sweep = easeInOut(inv(time, T.parse + 0.2, T.parse + 2.1))
      beam = { x: layout.doc.x + 28, y: layout.doc.y + 44 + sweep * (layout.doc.h - 90) }
      beamStrength = sweep > 0 && sweep < 1 ? 0.75 : 0
    }
  } else if (phase === "resolve") {
    x = layout.bot.x
    y = layout.doc.y + layout.doc.h * 0.42
  } else if (phase === "explain" || phase === "complete") {
    x = layout.mode === "narrow" ? layout.bot.x : layout.chain.x - 64
    y = layout.mode === "narrow" ? layout.bot.y : layout.chain.y + layout.chain.h * 0.46
  }

  return { x, y, beam, beamStrength, papers }
}

function botPose(time: number, reduced: boolean, layout: Layout) {
  const phase = phaseAt(time).id
  const starts = [T.query, T.ingest, T.parse, T.extract, T.stopped, T.resolve, T.link, T.explain, T.complete]
  const index = phaseAt(time).index
  const placed = station(time, layout)
  const previous = station(Math.max(0, starts[index] - 0.04), layout)
  const glide = index === 0 ? 1 : easeInOut(clamp((time - starts[index]) / 0.48))
  const x = lerp(previous.x, placed.x, glide)
  const y = lerp(previous.y, placed.y, glide)
  const amp = reduced ? 0 : phase === "stopped" ? 0.4 : phase === "complete" ? 2.1 : 1.5
  const bob = Math.sin(time * 1.35) * amp
  const scale = layout.bot.scale
  const aim = aimPoint(time, reduced, layout, placed.papers)
  const drift = reduced || phase === "stopped" ? 0 : Math.sin(time * 0.7) * 0.22
  const leftShoulder = { x: x - 22 * scale, y: y + bob - 34 * scale }
  const rightShoulder = { x: x + 22 * scale, y: y + bob - 34 * scale }
  const relaxedL = { x: x - 16 * scale, y: y + bob + 2 * scale }
  const relaxedR = { x: x + 18 * scale, y: y + bob + 4 * scale }

  return {
    x,
    y,
    scale,
    bob,
    lean: reduced || phase === "stopped" ? 0 : clamp((aim.x - x) / 220, -1, 1) * 0.06,
    lookX: clamp((aim.x - x) / 160 + drift, -1, 1),
    lookY: clamp((aim.y - y) / 160, -1, 1),
    blink: eyeOpen(time, reduced),
    led: phase === "stopped" || phase === "explain" ? "stop" : "work",
    sensor: { x, y: y + bob - 42 * scale },
    beam: placed.beam,
    beamStrength: placed.beamStrength,
    leftShoulder,
    rightShoulder,
    left: reach(leftShoulder.x, leftShoulder.y, relaxedL.x, relaxedL.y, 26 * scale, 22 * scale, -1),
    right: reach(
      rightShoulder.x,
      rightShoulder.y,
      aim.hand ? aim.x : relaxedR.x,
      aim.hand ? aim.y : relaxedR.y,
      26 * scale,
      22 * scale,
      1,
    ),
  }
}

function aimPoint(
  time: number,
  reduced: boolean,
  layout: Layout,
  papers: { rect: Rect; motion: { check: number } }[],
) {
  const phase = phaseAt(time).id
  if (phase === "query") return { x: layout.query.x + 40, y: layout.query.y + layout.query.h, hand: false }
  if (phase === "ingest") {
    const active = papers.findIndex((paper) => paper.motion.check < 1)
    const paper = papers[active === -1 ? papers.length - 1 : active]
    return { x: paper.rect.x + 8, y: paper.rect.y + paper.rect.h * 0.45, hand: true }
  }
  if (phase === "parse") return { x: layout.doc.x + 20, y: layout.doc.y + layout.doc.h * 0.4, hand: true }
  if (phase === "extract" || phase === "link") return { x: layout.claim.x + 12, y: layout.claim.y + 20, hand: true }
  if (phase === "stopped") {
    const pill = layout.pills[3]
    return { x: pill.x + pill.w / 2, y: pill.y + pill.h, hand: true }
  }
  if (phase === "resolve") return { x: layout.numpy.x + 40, y: layout.numpy.y + 36, hand: true }
  if (phase === "explain") {
    const evidence = layout.rightNodes[0]
    const limit = layout.rightNodes[1]
    const local = easeInOut(inv(time, T.explain + 0.4, T.explain + 1.6))
    const stop = Math.min(local, 0.42)
    return {
      x: lerp(evidence.x + evidence.w / 2, limit.x + limit.w / 2, stop),
      y: lerp(evidence.y + evidence.h, limit.y, stop),
      hand: true,
    }
  }
  const claim = layout.leftNodes[3]
  const passage = layout.leftNodes[2]
  const papersNode = layout.leftNodes[0]
  if (reduced) return { ...nodeEdge(claim), hand: true }
  const points = [nodeEdge(claim), nodeEdge(passage), nodeEdge(papersNode)]
  const cycle = 8.5
  const u = ((time - T.complete) % cycle) / cycle
  if (u > 0.78) return { ...nodeEdge(claim), hand: true }
  const p = clamp(u / 0.78) * (points.length - 1)
  const index = Math.min(points.length - 2, Math.floor(p))
  const t = easeInOut(p - index)
  return {
    x: lerp(points[index].x, points[index + 1].x, t),
    y: lerp(points[index].y, points[index + 1].y, t),
    hand: true,
  }
}

function nodeEdge(rect: Rect) {
  return { x: rect.x - 4, y: rect.y + rect.h / 2 }
}

function eyeOpen(time: number, reduced: boolean) {
  if (reduced) return 1
  const p = time % 5.2
  if (p < 4.95) return 1
  const u = (p - 4.95) / 0.25
  return u < 0.5 ? 1 - u * 2 : (u - 0.5) * 2
}

function drawBeam(ctx: CanvasRenderingContext2D, from: Beam, to: Beam, strength: number) {
  if (strength <= 0) return
  ctx.save()
  ctx.globalAlpha = 0.35 * strength
  ctx.strokeStyle = VERDIGRIS_MIST
  ctx.lineWidth = 5
  ctx.beginPath()
  ctx.moveTo(from.x, from.y)
  ctx.lineTo(to.x, to.y)
  ctx.stroke()
  ctx.globalAlpha = 0.9 * strength
  ctx.strokeStyle = VERDIGRIS_SOFT
  ctx.lineWidth = 1.25
  ctx.stroke()
  ctx.restore()
}

type Pose = ReturnType<typeof botPose>

function drawBot(ctx: CanvasRenderingContext2D, pose: Pose) {
  ctx.save()
  ctx.translate(pose.x, pose.y + pose.bob)
  ctx.scale(pose.scale, pose.scale)
  ctx.rotate(pose.lean)

  ctx.fillStyle = "rgba(0,0,0,0.28)"
  ctx.beginPath()
  ctx.ellipse(0, 4, 26, 6, 0, 0, Math.PI * 2)
  ctx.fill()

  ctx.strokeStyle = "rgba(60,110,102,0.85)"
  ctx.lineWidth = 1.4
  ctx.beginPath()
  ctx.ellipse(0, -2, 24, 7, 0, 0, Math.PI * 2)
  ctx.stroke()

  drawWheel(ctx, -12, -6, pose.x)
  drawWheel(ctx, 8, -6, pose.x)
  ctx.restore()

  ctx.save()
  ctx.translate(pose.x, pose.y + pose.bob)
  ctx.scale(pose.scale, pose.scale)
  ctx.rotate(pose.lean)

  ctx.beginPath()
  ctx.roundRect(-26, -62, 52, 42, 16)
  ctx.fillStyle = CREAM
  ctx.fill()
  ctx.strokeStyle = "#b7b2aa"
  ctx.lineWidth = 1
  ctx.stroke()

  ctx.beginPath()
  ctx.roundRect(-16, -56, 32, 18, 6)
  ctx.fillStyle = "#161616"
  ctx.fill()

  const open = pose.blink
  const eyeY = -50 + pose.lookY * 1.4
  drawEye(ctx, -6 + pose.lookX * 2.2, eyeY, open)
  drawEye(ctx, 5 + pose.lookX * 2.2, eyeY, open)
  ctx.strokeStyle = "#8a8680"
  ctx.lineWidth = 1
  ctx.beginPath()
  ctx.moveTo(-4, -42)
  ctx.lineTo(4, -42)
  ctx.stroke()

  ctx.beginPath()
  ctx.arc(0, -30, 5, 0, Math.PI * 2)
  ctx.fillStyle = VERDIGRIS
  ctx.fill()
  ctx.beginPath()
  ctx.arc(0, -30, 2, 0, Math.PI * 2)
  ctx.fillStyle = VERDIGRIS_SOFT
  ctx.fill()

  const led = pose.led === "stop" ? BRICK : VERDIGRIS
  ctx.beginPath()
  ctx.arc(18, -52, 3.2, 0, Math.PI * 2)
  ctx.fillStyle = led
  ctx.fill()

  ctx.restore()
  drawLimbFrom(ctx, pose.leftShoulder.x, pose.leftShoulder.y, pose.left, pose.scale)
  drawLimbFrom(ctx, pose.rightShoulder.x, pose.rightShoulder.y, pose.right, pose.scale)
}

function drawWheel(ctx: CanvasRenderingContext2D, x: number, y: number, travel: number) {
  ctx.save()
  ctx.translate(x, y)
  ctx.beginPath()
  ctx.roundRect(-5, -4, 10, 8, 3)
  ctx.fillStyle = "#2a2a2a"
  ctx.fill()
  ctx.translate(0, 0)
  ctx.rotate(travel * 0.08)
  ctx.strokeStyle = "#8a8680"
  ctx.lineWidth = 1
  ctx.beginPath()
  ctx.moveTo(-2, 0)
  ctx.lineTo(2, 0)
  ctx.stroke()
  ctx.restore()
}

function drawEye(ctx: CanvasRenderingContext2D, x: number, y: number, open: number) {
  ctx.save()
  ctx.translate(x, y)
  ctx.scale(1, Math.max(0.12, open))
  ctx.beginPath()
  ctx.roundRect(-2.3, -2.1, 4.6, 4.2, 1.4)
  ctx.fillStyle = VERDIGRIS_SOFT
  ctx.fill()
  ctx.restore()
}

function drawLimbFrom(
  ctx: CanvasRenderingContext2D,
  sx: number,
  sy: number,
  limb: { ex: number; ey: number; hx: number; hy: number },
  scale: number,
) {
  ctx.save()
  ctx.strokeStyle = "#8d8880"
  ctx.lineWidth = 3.2 * scale
  ctx.lineCap = "round"
  ctx.beginPath()
  ctx.moveTo(sx, sy)
  ctx.lineTo(limb.ex, limb.ey)
  ctx.lineTo(limb.hx, limb.hy)
  ctx.stroke()
  ctx.beginPath()
  ctx.arc(limb.ex, limb.ey, 2.4, 0, Math.PI * 2)
  ctx.fillStyle = "#c8c3bb"
  ctx.fill()
  const angle = Math.atan2(limb.hy - limb.ey, limb.hx - limb.ex)
  ctx.translate(limb.hx, limb.hy)
  ctx.rotate(angle)
  ctx.strokeStyle = "#6f6a64"
  ctx.lineWidth = 1.4
  ctx.beginPath()
  ctx.moveTo(0, 0)
  ctx.lineTo(6, -2.4)
  ctx.moveTo(0, 0)
  ctx.lineTo(6, 2.4)
  ctx.stroke()
  ctx.restore()
}
