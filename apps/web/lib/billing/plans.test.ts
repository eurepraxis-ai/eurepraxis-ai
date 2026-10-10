import { describe, expect, test } from "bun:test"
import { paidPlan, planCallToAction, planDestination } from "./plans"

describe("paidPlan", () => {
  test("accepts the plans that are actually sold", () => {
    expect(paidPlan("Reader")).toBe("Reader")
    expect(paidPlan("Lab")).toBe("Lab")
    expect(paidPlan("Institute")).toBe("Institute")
  })

  test("refuses the free tier, which has no product to buy", () => {
    expect(paidPlan("Bench")).toBeNull()
  })

  test("refuses anything a query string might carry", () => {
    // The value reaches a server action that posts to the billing API, so a
    // name is matched rather than passed along.
    expect(paidPlan("lab")).toBeNull()
    expect(paidPlan("Lab; DROP")).toBeNull()
    expect(paidPlan("../../etc/passwd")).toBeNull()
    expect(paidPlan("")).toBeNull()
    expect(paidPlan(undefined)).toBeNull()
    expect(paidPlan(null)).toBeNull()
  })

  test("takes the first value when a parameter is repeated", () => {
    expect(paidPlan(["Lab", "Institute"])).toBe("Lab")
    expect(paidPlan(["nonsense"])).toBeNull()
  })

  test("tolerates surrounding whitespace", () => {
    expect(paidPlan("  Lab  ")).toBe("Lab")
  })
})

describe("planDestination", () => {
  test("a visitor choosing a paid plan signs up with the choice carried", () => {
    expect(planDestination("Lab", false)).toBe("/sign-up?plan=Lab")
  })

  test("someone already signed in finishes in their workspace", () => {
    expect(planDestination("Lab", true)).toBe("/home/settings?plan=Lab")
  })

  test("the free tier just opens an account", () => {
    expect(planDestination("Bench", false)).toBe("/sign-up")
    expect(planDestination("Bench", true)).toBe("/home")
  })

  test("an unknown plan is treated as no choice at all", () => {
    expect(planDestination("Enterprise", false)).toBe("/sign-up")
  })
})

describe("planCallToAction", () => {
  test("names the plan being bought, or offers the free run", () => {
    expect(planCallToAction("Lab")).toBe("Choose Lab")
    expect(planCallToAction("Bench")).toBe("Start a run")
  })
})
