"use server"

import { cookies } from "next/headers"
import { redirect } from "next/navigation"
import { apiBase, postAuth, type AuthSuccess } from "@/lib/auth/api"
import { WORKSPACE_COOKIE } from "@/lib/research/server"
import type { AuthState } from "@/lib/auth/types"
import {
  hasErrors,
  validateForgot,
  validateReset,
  validateSignIn,
  validateSignUp,
} from "@/lib/auth/validate"

function text(formData: FormData, key: string): string {
  const value = formData.get(key)
  return typeof value === "string" ? value : ""
}

function invalid(errors: AuthState["errors"]): AuthState {
  return { status: "invalid", errors }
}

async function finish(result: AuthSuccess): Promise<AuthState> {
  if (result.session) {
    const jar = await cookies()
    jar.set("eurepraxis_session", result.session.accessToken, {
      httpOnly: true,
      sameSite: "lax",
      secure: process.env.NODE_ENV === "production",
      path: "/",
      expires: new Date(result.session.expiresAt),
    })
    redirect("/home")
  }
  return result.state
}

export async function signOut() {
  const jar = await cookies()
  const token = jar.get("eurepraxis_session")?.value
  if (token) {
    try {
      await fetch(`${apiBase()}/auth/logout`, {
        method: "POST",
        headers: { authorization: `Bearer ${token}` },
        cache: "no-store",
      })
    } catch {
      // A down API must not keep the browser signed in.
    }
  }
  jar.delete("eurepraxis_session")
  jar.delete(WORKSPACE_COOKIE)
  redirect("/")
}

export async function signIn(
  _state: AuthState,
  formData: FormData,
): Promise<AuthState> {
  const email = text(formData, "email")
  const password = text(formData, "password")
  const errors = validateSignIn({ email, password })
  if (hasErrors(errors)) return invalid(errors)

  return finish(
    await postAuth("/auth/login", { email, password }, "Signed in."),
  )
}

export async function signUp(
  _state: AuthState,
  formData: FormData,
): Promise<AuthState> {
  const name = text(formData, "name")
  const email = text(formData, "email")
  const password = text(formData, "password")
  const errors = validateSignUp({
    name,
    email,
    password,
    confirm: text(formData, "confirm"),
  })
  if (hasErrors(errors)) return invalid(errors)

  return finish(
    await postAuth("/auth/accounts", { name, email, password }, "Workspace opened."),
  )
}

export async function requestReset(
  _state: AuthState,
  formData: FormData,
): Promise<AuthState> {
  const email = text(formData, "email")
  const errors = validateForgot({ email })
  if (hasErrors(errors)) return invalid(errors)

  return finish(await postAuth("/auth/forgot-password", { email }, "Reset prepared."))
}

export async function resetPassword(
  _state: AuthState,
  formData: FormData,
): Promise<AuthState> {
  const password = text(formData, "password")
  const errors = validateReset({
    password,
    confirm: text(formData, "confirm"),
  })
  if (hasErrors(errors)) return invalid(errors)

  return finish(
    await postAuth(
      "/auth/reset-password",
      { token: text(formData, "token"), password },
      "Password updated.",
    ),
  )
}
