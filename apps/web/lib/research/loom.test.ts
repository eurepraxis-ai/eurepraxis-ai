import { describe, expect, test } from "bun:test"
import { loomHeight, loomPoints, segmentSag, threadPoint } from "./loom"

describe("loom", () => {
  test("fourteen stages use two rows on a wide frame and reverse the return", () => {
    const width = 1200
    const points = loomPoints(width, loomHeight(width, 14), 14)
    expect(points).toHaveLength(14)
    expect(points[0].x).toBeLessThan(points[1].x)
    expect(points[7].x).toBeGreaterThan(points[8].x)
    for (const point of points) {
      expect(point.x).toBeGreaterThan(40)
      expect(point.x).toBeLessThan(width - 40)
      expect(point.y).toBeGreaterThan(40)
      expect(point.y).toBeLessThan(loomHeight(width, 14) - 40)
    }
  })

  test("a narrow frame stacks seven rows", () => {
    expect(loomHeight(400, 14)).toBe(72 + 7 * 116)
  })

  test("a horizontal string hangs below the straight line", () => {
    const mid = threadPoint({ x: 0, y: 40 }, { x: 200, y: 40 }, 20, 0.5)
    expect(mid.y).toBeGreaterThan(40)
    expect(mid.x).toBeCloseTo(100)
  })

  test("a long span hangs further than a short one", () => {
    const short = segmentSag(0, true, 80)
    const long = segmentSag(0, true, 320)
    expect(long).toBeGreaterThan(short)
    const mid = threadPoint({ x: 0, y: 80 }, { x: 320, y: 80 }, long, 0.5)
    expect(mid.y - 80).toBeGreaterThan(28)
    expect(mid.y - 80).toBeLessThan(56)
  })

  test("a vertical drop bows out to the side", () => {
    const mid = threadPoint({ x: 40, y: 0 }, { x: 40, y: 180 }, 40, 0.5, 1)
    expect(mid.x).toBeGreaterThan(52)
    expect(mid.y).toBeCloseTo(90)
  })
})
