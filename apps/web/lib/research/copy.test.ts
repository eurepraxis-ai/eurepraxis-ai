import { describe, expect, test } from "bun:test"
import { formatDay, subscriptionNote } from "./copy"

describe("formatDay", () => {
  test("reads in UTC so the server and the browser agree", () => {
    expect(formatDay("2026-11-08T00:00:00Z")).toBe("8 November 2026")
  })

  test("says nothing rather than Invalid Date", () => {
    expect(formatDay(null)).toBe("")
    expect(formatDay(undefined)).toBe("")
    expect(formatDay("not a date")).toBe("")
  })
})

describe("subscriptionNote", () => {
  test("an active subscription names the renewal date", () => {
    expect(
      subscriptionNote({
        plan: "Lab",
        subscription_status: "active",
        next_billing_date: "2026-11-08T00:00:00Z",
      }),
    ).toBe("Active. Renews on 8 November 2026.")
  })

  test("a failed payment says the pool is still theirs and when that ends", () => {
    // Both halves matter: only the warning alarms them for nothing, only the
    // reassurance lets the pool vanish without notice.
    const note = subscriptionNote({
      plan: "Lab",
      subscription_status: "past_due",
      past_due_ends_at: "2026-11-01T00:00:00Z",
    })
    expect(note).toContain("A payment failed")
    expect(note).toContain("stays until 1 November 2026")
  })

  test("a failed payment with no deadline still says the pool stays", () => {
    const note = subscriptionNote({ plan: "Reader", subscription_status: "past_due" })
    expect(note).toContain("stays for now")
    expect(note).not.toContain("Invalid")
  })

  test("on hold tells them what to do about it", () => {
    expect(subscriptionNote({ plan: "Lab", subscription_status: "on_hold" })).toContain(
      "Update your card",
    )
  })

  test("a subscription set to cancel says when access ends, not that it already has", () => {
    expect(
      subscriptionNote({
        plan: "Lab",
        subscription_status: "active",
        next_billing_date: "2026-11-08T00:00:00Z",
        cancels_at_period_end: true,
      }),
    ).toBe("Cancelled. Lab runs until 8 November 2026, then the pool returns to Bench.")
  })

  test("nothing bought yet says nothing at all", () => {
    expect(subscriptionNote({ plan: "Bench" })).toBe("")
    expect(subscriptionNote({ plan: "Bench", subscription_status: null })).toBe("")
  })

  test("an unrecognised status is shown rather than swallowed", () => {
    // Dodo can add a status. Showing it is better than claiming to know.
    expect(subscriptionNote({ plan: "Lab", subscription_status: "something_new" })).toBe(
      "something_new",
    )
  })
})
