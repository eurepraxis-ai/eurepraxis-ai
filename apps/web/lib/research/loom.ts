/** Where the fourteen stages sit, and how the string between them hangs. */

export type LoomPoint = { x: number; y: number }

export function loomColumns(width: number): number {
  if (width < 720) return 2
  if (width < 1080) return 4
  return 7
}

export function loomHeight(width: number, count: number): number {
  const rows = Math.ceil(count / loomColumns(width))
  return 72 + rows * 116
}

export function loomPoints(width: number, height: number, count: number): LoomPoint[] {
  const columns = loomColumns(width)
  const rows = Math.ceil(count / columns)
  const padX = 64
  const padY = 66
  const innerW = Math.max(width - padX * 2, 1)
  const innerH = Math.max(height - padY * 2, 1)
  const points: LoomPoint[] = []
  for (let index = 0; index < count; index += 1) {
    const row = Math.floor(index / columns)
    const col = index % columns
    const visualCol = row % 2 === 1 ? columns - 1 - col : col
    const x = columns === 1 ? width / 2 : padX + (innerW * visualCol) / (columns - 1)
    const y = rows === 1 ? height / 2 : padY + (innerH * row) / (rows - 1)
    points.push({ x, y })
  }
  return points
}

/**
 * A point on the hanging string. `sag` is the control-point offset, so the
 * midpoint hangs by half of it. Horizontal runs sag downward; drops bow outward.
 */
export function threadPoint(
  from: LoomPoint,
  to: LoomPoint,
  sag: number,
  t: number,
  bow = 1,
): LoomPoint {
  const dx = to.x - from.x
  const dy = to.y - from.y
  const horizontal = Math.abs(dx) >= Math.abs(dy)
  const cx = (from.x + to.x) / 2 + (horizontal ? 0 : bow * sag)
  const cy = (from.y + to.y) / 2 + (horizontal ? sag : 0)
  const u = 1 - t
  return {
    x: u * u * from.x + 2 * u * t * cx + t * t * to.x,
    y: u * u * from.y + 2 * u * t * cy + t * t * to.y,
  }
}

/** Control-point offset. Longer spans hang further, the way a real string does. */
export function segmentSag(index: number, horizontal: boolean, span = 240): number {
  const wobble = ((index * 17) % 7) - 3
  const reach = Math.max(span, 1)
  const drop = horizontal
    ? Math.min(96, Math.max(44, reach * 0.32))
    : Math.min(72, Math.max(32, reach * 0.36))
  return drop + wobble
}
