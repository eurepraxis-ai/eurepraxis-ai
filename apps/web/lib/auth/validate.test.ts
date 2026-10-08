import { describe, expect, test } from "bun:test"
import {
  hasErrors,
  validateForgot,
  validateReset,
  validateSignIn,
  validateSignUp,
} from "./validate"

describe("validateSignIn", () => {
  test("requires an email and a password", () => {
    const errors = validateSignIn({ email: " ", password: "" })
    expect(errors.email).toBe("Enter an email address.")
    expect(errors.password).toBe("Enter a password.")
  })

  test("rejects a malformed email and a short password", () => {
    const errors = validateSignIn({ email: "ada@lab", password: "short" })
    expect(errors.email).toBe("Enter a valid email address.")
    expect(errors.password).toBe("Use at least 8 characters.")
  })

  test("accepts a well-formed sign-in", () => {
    const errors = validateSignIn({
      email: "kofi.mensah@cbu.ac.zm",
      password: "long-enough",
    })
    expect(hasErrors(errors)).toBe(false)
  })
})

describe("validateSignUp", () => {
  test("checks the name and a mismatched confirmation", () => {
    const errors = validateSignUp({
      name: "1",
      email: "kofi.mensah@cbu.ac.zm",
      password: "long-enough",
      confirm: "different-pass",
    })
    expect(errors.name).toBe("Use letters, spaces, hyphens, or apostrophes.")
    expect(errors.confirm).toBe("Passwords do not match.")
  })

  test("accepts a complete sign-up", () => {
    const errors = validateSignUp({
      name: "Kofi Mensah",
      email: "kofi.mensah@cbu.ac.zm",
      password: "long-enough",
      confirm: "long-enough",
    })
    expect(hasErrors(errors)).toBe(false)
  })
})

describe("validateReset", () => {
  test("requires a matching password", () => {
    const errors = validateReset({ password: "long-enough", confirm: "other-password" })
    expect(errors.confirm).toBe("Passwords do not match.")
    expect(hasErrors(validateReset({ password: "long-enough", confirm: "long-enough" }))).toBe(
      false,
    )
  })
})

describe("validateForgot", () => {
  test("requires a valid email", () => {
    expect(validateForgot({ email: "not-an-email" }).email).toBe(
      "Enter a valid email address.",
    )
    expect(hasErrors(validateForgot({ email: "a@b.co" }))).toBe(false)
  })
})
