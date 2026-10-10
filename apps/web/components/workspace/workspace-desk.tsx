"use client"

import { useEffect, useRef, useState, type RefObject } from "react"
import Link from "next/link"
import { cn } from "cn"
import { useActionState } from "react"
import { useFormStatus } from "react-dom"
import { formatTokens, subscriptionNote } from "@/lib/research/copy"
import type {
  BillingCatalog,
  BillingPlan,
  ResearchPool,
  WorkspaceAccount,
  WorkspaceMember,
} from "@/lib/research/types"
import {
  beginCheckout,
  inviteMember,
  openPortal,
  openWorkspace,
  removeMember,
  type CheckoutState,
  type FormState,
  type InviteState,
  type PortalState,
} from "@/lib/research/workspace-actions"

const primary =
  "inline-flex h-11 items-center rounded-full bg-contrast px-4 text-[13px] font-medium text-on-contrast transition-[opacity,transform] duration-150 hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink disabled:opacity-40 motion-safe:active:scale-[0.96]"

const quiet =
  "inline-flex h-11 items-center rounded-full px-4 text-[13px] font-medium text-ink ring-1 ring-hairline transition-[background-color,transform] duration-150 hover:bg-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink disabled:opacity-40 motion-safe:active:scale-[0.96]"

const field =
  "mt-2 h-11 w-full rounded-[12px] border border-hairline bg-paper px-3 text-[15px] text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"

export function WorkspaceDesk({
  account,
  pool,
  members,
  membersUnreadable,
  catalog,
  offline,
  bought,
  chosen,
}: {
  account: WorkspaceAccount | null
  pool: ResearchPool | null
  members: WorkspaceMember[]
  membersUnreadable: boolean
  catalog: BillingCatalog | null
  chosen: string | null
  offline: boolean
  bought: boolean
}) {
  const owner = pool?.role === "owner"
  const purchasable = catalog?.plans.filter((plan) => plan.purchasable) ?? []

  return (
    <div className="min-h-0 flex-1 overflow-y-auto px-6 py-8">
      <div className="mx-auto w-full max-w-2xl">
        <h1 className="text-balance text-[1.75rem] leading-tight font-semibold tracking-tight">
          {pool?.name ?? "Workspace"}
        </h1>
        <p className="mt-2 max-w-[48ch] text-[15px] leading-6 text-pretty text-quiet tabular-nums">
          {pool
            ? pool.token_allowance === 0
              ? // "0 of 0 tokens remain" is arithmetic, not a sentence. Nothing
                // is running out here; nothing was bought.
                `${pool.plan}: no hosted pool. Add a plan to run on ours.`
              : `${formatTokens(pool.tokens_remaining)} of ${formatTokens(pool.token_allowance)} tokens remain on ${pool.plan}.`
            : account
              ? `${account.plan} · ${formatTokens(account.tokens_remaining)} tokens on your personal pool. The workspace list could not be read.`
              : "The pool could not be read."}
        </p>
        {pool ? (
          <p className="mt-1 text-[13px] leading-5 text-quiet">
            {owner ? "You are the owner." : "You are a member."}
            {pool.personal ? " This is your personal workspace." : " This workspace is shared."}
          </p>
        ) : null}

        {chosen && owner && pool && pool.plan !== chosen ? (
          <FinishSubscribing workspaceId={pool.id} plan={chosen} catalog={catalog} />
        ) : null}

        {bought ? (
          <p role="status" className="mt-4 max-w-[48ch] text-[14px] leading-6 text-pretty text-ink">
            You came back from checkout. That return is not proof of payment. The pool changes when
            payment is confirmed.
          </p>
        ) : null}
        {offline ? (
          <p role="status" className="mt-4 text-[14px] leading-6 text-quiet">
            The research service is not running.
          </p>
        ) : null}

        <section className="mt-10 border-t border-hairline pt-6">
          <h2 className="text-[15px] font-semibold">Open a workspace</h2>
          <p className="mt-1 max-w-[48ch] text-[13px] leading-5 text-pretty text-quiet">
            A new workspace starts on Bench with no hosted tokens, and a plan is bought for one
            workspace at a time. Buying for this one does not fund another.
          </p>
          <OpenForm />
        </section>

        {pool ? (
          <section className="mt-10 border-t border-hairline pt-6">
            <h2 className="text-[15px] font-semibold">People</h2>
            {membersUnreadable ? (
              <p role="status" className="mt-2 text-[13px] leading-5 text-quiet">
                Members could not be read.
              </p>
            ) : (
              <ul className="mt-3 divide-y divide-hairline">
                {members.map((member) => (
                  <li key={member.account_id} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3">
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[14px] font-medium">{member.name}</span>
                      <span className="block truncate text-[13px] text-quiet">{member.email}</span>
                    </span>
                    <span className="text-[13px] text-quiet capitalize">{member.role}</span>
                    {owner && member.role !== "owner" ? (
                      <RemoveControl
                        workspaceId={pool.id}
                        accountId={member.account_id}
                        name={member.name}
                      />
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
            {owner ? (
              <InviteForm workspaceId={pool.id} />
            ) : (
              <p className="mt-4 max-w-[48ch] text-[13px] leading-5 text-pretty text-quiet">
                Only the owner can buy a plan or invite people.
              </p>
            )}
          </section>
        ) : null}

        {pool && owner ? (
          <section className="mt-10 border-t border-hairline pt-6">
            <h2 className="text-[15px] font-semibold">Plan</h2>
            <Subscription pool={pool} />
            <PlanOffers
              workspaceId={pool.id}
              catalog={catalog}
              purchasable={purchasable}
              current={pool.plan}
              manageable={Boolean(pool.manageable)}
            />
          </section>
        ) : null}

        <p className="mt-10 text-[14px]">
          <Link
            href="/home/join"
            className="font-medium underline decoration-hairline underline-offset-4 hover:decoration-ink focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ink"
          >
            Join with an invitation
          </Link>
        </p>
      </div>
    </div>
  )
}

function OpenForm() {
  const [state, action] = useActionState(openWorkspace, {} as FormState)
  const errorId = "open-workspace-error"
  return (
    <form action={action} className="mt-4 max-w-md">
      <label htmlFor="workspace-name" className="text-[13px] font-medium">
        Name
      </label>
      <input
        id="workspace-name"
        name="name"
        maxLength={80}
        autoComplete="organization"
        aria-invalid={state.field === "name" ? true : undefined}
        aria-describedby={state.error ? errorId : undefined}
        className={field}
      />
      {state.error ? (
        <p id={errorId} role="alert" className="mt-2 text-[13px] leading-5 text-priority">
          {state.error}
        </p>
      ) : null}
      <Submit label="Open workspace" pendingLabel="Opening workspace" />
    </form>
  )
}

function InviteForm({ workspaceId }: { workspaceId: string }) {
  const [state, action] = useActionState(inviteMember, {} as InviteState)
  const errorId = "invite-error"
  return (
    <form action={action} className="mt-6 max-w-md">
      <input type="hidden" name="workspace_id" value={workspaceId} />
      <label htmlFor="invite-email" className="text-[13px] font-medium">
        Invite by email
      </label>
      <input
        id="invite-email"
        name="email"
        type="email"
        autoComplete="email"
        aria-invalid={state.field === "email" ? true : undefined}
        aria-describedby={state.error ? `${errorId} invite-hint` : "invite-hint"}
        className={field}
      />
      <p id="invite-hint" className="mt-2 text-[13px] leading-5 text-pretty text-quiet">
        Mail is not sent. You copy the invitation and pass it on. It lasts 14 days, works only for
        that email, and works once.
      </p>
      {state.error ? (
        <p id={errorId} role="alert" className="mt-2 text-[13px] leading-5 text-priority">
          {state.error}
        </p>
      ) : null}
      {state.inviteToken ? <InviteToken token={state.inviteToken} days={state.expiresInDays ?? 14} /> : null}
      <Submit label="Create invitation" pendingLabel="Creating invitation" />
    </form>
  )
}

function InviteToken({ token, days }: { token: string; days: number }) {
  const [copied, setCopied] = useState<"yes" | "no" | null>(null)
  return (
    <div className="mt-3">
      <label htmlFor="invite-token" className="text-[13px] font-medium">
        Invitation
      </label>
      <input
        id="invite-token"
        readOnly
        value={token}
        spellCheck={false}
        autoComplete="off"
        onFocus={(event) => event.currentTarget.select()}
        className={field}
      />
      <p className="mt-2 text-[13px] leading-5 text-pretty text-ink">
        Copy it now. It is not shown again. It lasts {days} {days === 1 ? "day" : "days"}, is bound
        to that email, and is spent once. Mail is not sent.
      </p>
      <button
        type="button"
        className={`${quiet} mt-2`}
        onClick={() => {
          void navigator.clipboard.writeText(token).then(
            () => setCopied("yes"),
            () => setCopied("no"),
          )
        }}
      >
        Copy invitation
      </button>
      {copied ? (
        <p role="status" className="mt-2 text-[13px] leading-5 text-quiet">
          {copied === "yes" ? "Copied." : "Select the invitation and copy it yourself."}
        </p>
      ) : null}
    </div>
  )
}

function RemoveControl({
  workspaceId,
  accountId,
  name,
}: {
  workspaceId: string
  accountId: string
  name: string
}) {
  const [state, action] = useActionState(removeMember, {} as FormState)
  const [armed, setArmed] = useState(false)
  const confirmRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (armed) confirmRef.current?.focus()
  }, [armed])

  return (
    <div
      onKeyDown={(event) => {
        if (event.key === "Escape" && armed) {
          event.preventDefault()
          setArmed(false)
        }
      }}
    >
      {armed ? (
        <form action={action} className="flex flex-wrap items-center gap-2">
          <input type="hidden" name="workspace_id" value={workspaceId} />
          <input type="hidden" name="account_id" value={accountId} />
          <RemoveSubmit confirmRef={confirmRef} name={name} />
          <button type="button" className={quiet} onClick={() => setArmed(false)}>
            Keep {name}
          </button>
        </form>
      ) : (
        <button type="button" className={quiet} onClick={() => setArmed(true)}>
          Remove {name}
        </button>
      )}
      {state.error ? (
        <p role="alert" className="mt-2 text-[13px] leading-5 text-priority">
          {state.error}
        </p>
      ) : null}
    </div>
  )
}

function RemoveSubmit({
  confirmRef,
  name,
}: {
  confirmRef: RefObject<HTMLButtonElement | null>
  name: string
}) {
  const { pending } = useFormStatus()
  return (
    <button ref={confirmRef} type="submit" disabled={pending} aria-busy={pending} className={primary}>
      {pending ? "Removing" : `Remove ${name}`}
    </button>
  )
}

/**
 * The last step of choosing a plan on the pricing page.
 *
 * The account exists and the workspace is open; this is the one click that
 * opens the payment page. It is a click rather than an automatic redirect so
 * that a deployment without payments configured says so here, instead of
 * making an account and then showing a 503.
 */
function FinishSubscribing({
  workspaceId,
  plan,
  catalog,
}: {
  workspaceId: string
  plan: string
  catalog: BillingCatalog | null
}) {
  const sellable = catalog?.plans.find((row) => row.name === plan && row.purchasable)

  return (
    <section className="mt-6 rounded-[20px] bg-band p-5 text-on-band ring-1 ring-ink-line">
      <h2 className="text-[15px] font-semibold">Finish setting up {plan}</h2>
      {sellable ? (
        <>
          <p className="mt-1 max-w-[48ch] text-[13px] leading-5 text-pretty text-mist">
            {formatTokens(sellable.tokens)} hosted tokens a month for this workspace. Nothing is
            charged until you confirm on the payment page.
          </p>
          <BuyPlan workspaceId={workspaceId} plan={sellable} />
        </>
      ) : (
        <p className="mt-1 max-w-[48ch] text-[13px] leading-5 text-pretty text-mist">
          {plan} cannot be bought on this deployment yet. Your workspace is open and runs on the
          pool it already has.
        </p>
      )}
    </section>
  )
}

function Subscription({ pool }: { pool: ResearchPool }) {
  const note = subscriptionNote(pool)
  // A failed payment has not taken the pool away yet, so it is said plainly
  // rather than coloured like an error.
  const unsettled =
    pool.subscription_status === "past_due" || pool.subscription_status === "on_hold"

  return (
    <div className="mt-3">
      {/* Said unconditionally. This returned nothing whenever there was no
          subscription — which is the state of every pool granted rather than
          bought — so the section listed plans to buy without ever saying
          which one the workspace was already on. */}
      <p className="text-[14px] leading-6 text-pretty">
        <span className="font-medium">{pool.plan}</span>
        <span className="text-quiet">
          {" · "}
          {pool.token_allowance === 0
            ? "No hosted pool. Runs go on your own machine, against your own provider key."
            : `${formatTokens(pool.token_allowance)} hosted tokens a month`}
        </span>
      </p>
      {note ? (
        <p
          role={unsettled ? "status" : undefined}
          className={cn(
            "max-w-[48ch] text-[13px] leading-5 text-pretty",
            unsettled ? "text-ink" : "text-quiet",
          )}
        >
          {note}
        </p>
      ) : null}
      {pool.manageable ? <ManageBilling workspaceId={pool.id} /> : null}
    </div>
  )
}

function ManageBilling({ workspaceId }: { workspaceId: string }) {
  const [state, action] = useActionState(openPortal, {} as PortalState)
  const errorId = "manage-billing-error"

  return (
    <form action={action} className="mt-3">
      <input type="hidden" name="workspace_id" value={workspaceId} />
      <ManageSubmit describedBy={state.error ? errorId : undefined} />
      <p className="mt-2 max-w-[48ch] text-[13px] leading-5 text-pretty text-quiet">
        Cards, invoices and cancelling are handled by the payment provider, not here.
      </p>
      {state.error ? (
        <p id={errorId} role="alert" className="mt-2 text-[13px] leading-5 text-ink">
          {state.error}
        </p>
      ) : null}
    </form>
  )
}

function ManageSubmit({ describedBy }: { describedBy?: string }) {
  const { pending } = useFormStatus()
  return (
    <button
      type="submit"
      className={quiet}
      disabled={pending}
      aria-describedby={describedBy}
      aria-label={pending ? "Opening the billing portal" : "Manage billing"}
    >
      {pending ? "Opening\u2026" : "Manage billing"}
    </button>
  )
}

function PlanOffers({
  workspaceId,
  catalog,
  purchasable,
  current,
  manageable,
}: {
  workspaceId: string
  catalog: BillingCatalog | null
  purchasable: BillingPlan[]
  current: string
  manageable: boolean
}) {
  if (!catalog) {
    return (
      <p role="status" className="mt-2 text-[13px] leading-5 text-quiet">
        Plans could not be read.
      </p>
    )
  }
  if (!catalog.configured || purchasable.length === 0) {
    return (
      <p className="mt-2 max-w-[48ch] text-[13px] leading-5 text-pretty text-quiet">
        Checkout is not configured on this deployment.
      </p>
    )
  }
  const others = purchasable.filter((plan) => plan.name !== current)

  // With a subscription already running, a second checkout would open a
  // second subscription and charge for both. Dodo's portal is where a plan
  // changes, so that is where a change goes.
  if (manageable) {
    return (
      <div className="mt-4">
        <p className="max-w-[48ch] text-[13px] leading-5 text-pretty text-quiet">
          Changing plan, like cancelling, happens where the subscription lives. Buying a second
          one here would charge you twice.
        </p>
      </div>
    )
  }

  if (others.length === 0) {
    return (
      <p className="mt-3 max-w-[48ch] text-[13px] leading-5 text-pretty text-quiet">
        There is nothing larger to move to.
      </p>
    )
  }

  return (
    <div className="mt-4">
      <h3 className="text-[13px] font-medium">Change plan</h3>
      <p className="mt-1 max-w-[48ch] text-[13px] leading-5 text-pretty text-quiet">
        {catalog.environment === "live_mode"
          ? "A payment page opens. Tokens are added only after payment is confirmed."
          : "Checkout is in test mode. A payment page opens, and a return here does not add tokens."}
      </p>
      <ul className="mt-3 flex flex-col items-start gap-2">
        {others.map((plan) => (
          <li key={plan.name}>
            <BuyPlan workspaceId={workspaceId} plan={plan} />
          </li>
        ))}
      </ul>
    </div>
  )
}

function BuyPlan({ workspaceId, plan }: { workspaceId: string; plan: BillingPlan }) {
  const [state, action] = useActionState(beginCheckout, {} as CheckoutState)
  const errorId = `buy-${plan.name}-error`
  return (
    <form action={action}>
      <input type="hidden" name="workspace_id" value={workspaceId} />
      <input type="hidden" name="plan" value={plan.name} />
      <BuySubmit
        plan={plan}
        describedBy={state.error ? errorId : undefined}
      />
      {state.error ? (
        <p id={errorId} role="alert" className="mt-2 text-[13px] leading-5 text-priority">
          {state.error}
        </p>
      ) : null}
    </form>
  )
}

function BuySubmit({ plan, describedBy }: { plan: BillingPlan; describedBy?: string }) {
  const { pending } = useFormStatus()
  return (
    <button
      type="submit"
      disabled={pending}
      aria-busy={pending}
      aria-describedby={describedBy}
      className={cn(primary, "mt-0 h-auto min-h-11 py-2 text-left whitespace-normal")}
    >
      {pending
        ? `Opening checkout for ${plan.name}`
        : `Open checkout for ${plan.name}, ${formatTokens(plan.tokens)} tokens`}
    </button>
  )
}

function Submit({ label, pendingLabel }: { label: string; pendingLabel: string }) {
  const { pending } = useFormStatus()
  return (
    <button type="submit" disabled={pending} aria-busy={pending} className={`${primary} mt-3`}>
      {pending ? pendingLabel : label}
    </button>
  )
}
