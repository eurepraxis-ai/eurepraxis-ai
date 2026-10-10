import { describe, expect, test } from "bun:test"
import { interpretAuth } from "./api"

describe("interpretAuth", () => {
  test("turns a session into an accepted state without keeping the token in the message", () => {
    const result = interpretAuth(
      201,
      {
        access_token: "ep_secret",
        expires_at: "2026-10-20T00:00:00+00:00",
        account: { plan: "Reader", tokens_remaining: 1000000 },
      },
      "Workspace opened.",
    )
    expect(result.state.status).toBe("accepted")
    expect(result.state.message).toBe(
      "Workspace opened. 1,000,000 hosted tokens remain on the Reader pool.",
    )
    expect(result.state.message).not.toContain("ep_secret")
    expect(result.session).toEqual({
      accessToken: "ep_secret",
      expiresAt: "2026-10-20T00:00:00+00:00",
    })
  })

  test("maps field errors and a refused login", () => {
    const invalid = interpretAuth(
      422,
      { detail: { errors: { email: "Enter a valid email address." } } },
      "Signed in.",
    )
    expect(invalid.state).toEqual({
      status: "invalid",
      errors: { email: "Enter a valid email address." },
      message: "Check the form.",
    })

    const rejected = interpretAuth(
      401,
      { detail: "No workspace matches that email." },
      "Signed in.",
    )
    expect(rejected.state.status).toBe("rejected")
    expect(rejected.state.message).toBe("No workspace matches that email.")
    expect(rejected.session).toBeUndefined()
  })

  test("appends a local reset link only when the API returns a token", () => {
    const hidden = interpretAuth(
      200,
      { status: "accepted", message: "If a workspace uses that email, a reset was prepared." },
      "Reset prepared.",
    )
    expect(hidden.state.message).toBe(
      "If a workspace uses that email, a reset was prepared.",
    )
    expect(hidden.session).toBeUndefined()

    const exposed = interpretAuth(
      200,
      {
        status: "accepted",
        message: "If a workspace uses that email, a reset was prepared.",
        reset_token: "epr_abc",
      },
      "Reset prepared.",
    )
    expect(exposed.state.message).toContain("/reset-password?token=epr_abc")
  })

  test("treats a network failure shape as the service being down", () => {
    const down = interpretAuth(503, { detail: "mongodb unavailable: down" }, "Signed in.")
    expect(down.state.status).toBe("rejected")
    expect(down.state.message).toBe("The workspace service is not running.")
  })
})

describe("interpretAuth on a pool that has not been bought", () => {
  test("a new workspace is told what it can do, not what it lacks", () => {
    // "0 hosted tokens remain on the Bench pool" is accurate and a dismal
    // first sentence for someone who has just signed up.
    const result = interpretAuth(
      201,
      {
        access_token: "ep_secret",
        expires_at: "2026-10-20T00:00:00+00:00",
        account: { plan: "Bench", tokens_remaining: 0 },
      },
      "Workspace opened.",
    )

    expect(result.state.message).toBe(
      "Workspace opened. Bench runs on your own machine. Add a plan for hosted runs.",
    )
    expect(result.state.message).not.toContain("0 hosted tokens")
  })
})
