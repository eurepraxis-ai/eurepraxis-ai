export type FieldName = "name" | "email" | "password" | "confirm"

export type FieldErrors = Partial<Record<FieldName, string>>

export type AuthState = {
  status: "idle" | "invalid" | "rejected" | "accepted"
  message?: string
  errors: FieldErrors
}

export const initialAuthState: AuthState = {
  status: "idle",
  errors: {},
}
