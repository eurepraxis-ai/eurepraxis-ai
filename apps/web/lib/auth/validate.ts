import type { FieldErrors } from "@/lib/auth/types"

const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
const namePattern = /^[\p{L}][\p{L}\p{M} .'-]{1,79}$/u

export function validateName(name: string): string | undefined {
  const trimmed = name.trim()
  if (!trimmed) return "Enter your name."
  if (!namePattern.test(trimmed)) {
    return "Use letters, spaces, hyphens, or apostrophes."
  }
  return undefined
}

export function validateEmail(email: string): string | undefined {
  const trimmed = email.trim()
  if (!trimmed) return "Enter an email address."
  if (!emailPattern.test(trimmed)) return "Enter a valid email address."
  return undefined
}

export function validatePassword(password: string): string | undefined {
  if (!password) return "Enter a password."
  if (password.length < 8) return "Use at least 8 characters."
  if (password.length > 72) return "Use at most 72 characters."
  return undefined
}

export function validateSignIn(input: {
  email: string
  password: string
}): FieldErrors {
  const errors: FieldErrors = {}
  const emailError = validateEmail(input.email)
  const passwordError = validatePassword(input.password)
  if (emailError) errors.email = emailError
  if (passwordError) errors.password = passwordError
  return errors
}

export function validateSignUp(input: {
  name: string
  email: string
  password: string
  confirm: string
}): FieldErrors {
  const errors: FieldErrors = {}
  const nameError = validateName(input.name)
  const emailError = validateEmail(input.email)
  const passwordError = validatePassword(input.password)
  if (nameError) errors.name = nameError
  if (emailError) errors.email = emailError
  if (passwordError) errors.password = passwordError
  if (!input.confirm) errors.confirm = "Confirm the password."
  else if (!passwordError && input.confirm !== input.password) {
    errors.confirm = "Passwords do not match."
  }
  return errors
}

export function validateReset(input: {
  password: string
  confirm: string
}): FieldErrors {
  const errors: FieldErrors = {}
  const passwordError = validatePassword(input.password)
  if (passwordError) errors.password = passwordError
  if (!input.confirm) errors.confirm = "Confirm the password."
  else if (!passwordError && input.confirm !== input.password) {
    errors.confirm = "Passwords do not match."
  }
  return errors
}

export function validateForgot(input: { email: string }): FieldErrors {
  const errors: FieldErrors = {}
  const emailError = validateEmail(input.email)
  if (emailError) errors.email = emailError
  return errors
}

export function hasErrors(errors: FieldErrors): boolean {
  return Object.keys(errors).length > 0
}
