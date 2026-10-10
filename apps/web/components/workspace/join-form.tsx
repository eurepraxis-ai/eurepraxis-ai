"use client"

import { useActionState } from "react"
import { useFormStatus } from "react-dom"
import { acceptInvite, type FormState } from "@/lib/research/workspace-actions"

const field =
  "mt-2 h-11 w-full rounded-[12px] border border-hairline bg-paper px-3 text-[15px] text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"

export function JoinForm({ initialToken }: { initialToken: string }) {
  const [state, action] = useActionState(acceptInvite, {} as FormState)
  const errorId = "join-error"
  return (
    <form action={action} className="mt-6 max-w-md">
      <label htmlFor="invite-token" className="text-[13px] font-medium">
        Invitation
      </label>
      <input
        id="invite-token"
        name="token"
        defaultValue={initialToken}
        autoComplete="off"
        spellCheck={false}
        aria-invalid={state.field === "token" ? true : undefined}
        aria-describedby={state.error ? `${errorId} join-hint` : "join-hint"}
        className={field}
      />
      <p id="join-hint" className="mt-2 text-[13px] leading-5 text-pretty text-quiet">
        Use the address the invitation was sent for. Mail is not sent, so the owner gives you the
        token. It works once.
      </p>
      {state.error ? (
        <p id={errorId} role="alert" className="mt-2 text-[13px] leading-5 text-priority">
          {state.error}
        </p>
      ) : null}
      <JoinButton />
    </form>
  )
}

function JoinButton() {
  const { pending } = useFormStatus()
  return (
    <button
      type="submit"
      disabled={pending}
      aria-busy={pending}
      className="mt-3 inline-flex h-11 items-center rounded-full bg-contrast px-4 text-[13px] font-medium text-on-contrast transition-[opacity,transform] duration-150 hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink disabled:opacity-40 motion-safe:active:scale-[0.96]"
    >
      {pending ? "Joining workspace" : "Join workspace"}
    </button>
  )
}
