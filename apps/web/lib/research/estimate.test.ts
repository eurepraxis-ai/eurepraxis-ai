import { describe, expect, test } from "bun:test"
import { estimateLabel, remainingMinutes } from "./estimate"

describe("research time plan", () => {
  test("fifteen papers, before any stage, match the API plan", () => {
    expect(remainingMinutes(15, [], null)).toEqual({ low: 72, high: 112 })
    expect(estimateLabel(15)).toBe("About 72–112 minutes")
  })

  test("a slow corpus bends the remainder toward the clock", () => {
    expect(remainingMinutes(15, ["ingest", "parse", "extract"], 90)).toEqual({
      low: 22,
      high: 34,
    })
  })
})
