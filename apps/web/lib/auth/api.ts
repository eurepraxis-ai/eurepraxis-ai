import type { AuthState, FieldErrors, FieldName } from "@/lib/auth/types"

const fieldNames: FieldName[] = ["name", "email", "password", "confirm"]

export type WorkspaceSession = {
  accessToken: string
  expiresAt: string
}

export type AuthSuccess = {
  state: AuthState
  session?: WorkspaceSession
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null
}

function detailMessage(body: unknown, fallback: string): string {
  if (!isRecord(body)) return fallback
  return typeof body.detail === "string" && body.detail ? body.detail : fallback
}

function fieldErrors(body: unknown): FieldErrors | undefined {
  if (!isRecord(body) || !isRecord(body.detail)) return undefined
  const errors = body.detail.errors
  if (!isRecord(errors)) return undefined
  const out: FieldErrors = {}
  for (const name of fieldNames) {
    const message = errors[name]
    if (typeof message === "string") out[name] = message
  }
  return Object.keys(out).length > 0 ? out : undefined
}

export function interpretAuth(
  status: number,
  body: unknown,
  acceptedMessage: string,
): AuthSuccess {
  if (status === 422) {
    return {
      state: {
        status: "invalid",
        errors: fieldErrors(body) ?? {},
        message: detailMessage(body, "Check the form."),
      },
    }
  }
  if (status === 400 || status === 401 || status === 402 || status === 409) {
    return {
      state: {
        status: "rejected",
        errors: {},
        message: detailMessage(body, "The workspace refused that request."),
      },
    }
  }
  if (status >= 200 && status < 300 && isRecord(body)) {
    const resetToken = typeof body.reset_token === "string" ? body.reset_token : undefined
    const accessToken = typeof body.access_token === "string" ? body.access_token : undefined
    const expiresAt = typeof body.expires_at === "string" ? body.expires_at : undefined
    const account = isRecord(body.account) ? body.account : undefined
    let message =
      typeof body.message === "string" && body.message ? body.message : acceptedMessage
    if (
      account &&
      typeof account.tokens_remaining === "number" &&
      typeof account.plan === "string"
    ) {
      // "0 hosted tokens remain on the Bench pool" is true and a miserable
      // first sentence. A workspace with no pool is not short of anything
      // yet — it has not bought one.
      if (account.tokens_remaining === 0) {
        message = `${acceptedMessage} ${account.plan} runs on your own machine. Add a plan for hosted runs.`
      } else {
        const tokens = new Intl.NumberFormat("en-US").format(account.tokens_remaining)
        message = `${acceptedMessage} ${tokens} hosted tokens remain on the ${account.plan} pool.`
      }
    }
    if (resetToken) {
      message = `${message} Continue at /reset-password?token=${encodeURIComponent(resetToken)}`
    }
    return {
      state: { status: "accepted", errors: {}, message },
      session: accessToken && expiresAt ? { accessToken, expiresAt } : undefined,
    }
  }
  return {
    state: {
      status: "rejected",
      errors: {},
      message: "The workspace service is not running.",
    },
  }
}

export function apiBase(): string {
  return process.env.EUREPRAXIS_API_URL ?? "http://127.0.0.1:8000"
}

export async function postAuth(
  path: string,
  payload: unknown,
  acceptedMessage: string,
): Promise<AuthSuccess> {
  try {
    const response = await fetch(`${apiBase()}${path}`, {
      method: "POST",
      headers: { "content-type": "application/json", accept: "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    })
    const body: unknown = await response.json().catch(() => null)
    return interpretAuth(response.status, body, acceptedMessage)
  } catch {
    return {
      state: {
        status: "rejected",
        errors: {},
        message: "The workspace service is not running.",
      },
    }
  }
}
