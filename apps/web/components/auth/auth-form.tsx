"use client"

import { useState, type ReactNode } from "react"
import { useActionState } from "react"
import { useFormStatus } from "react-dom"
import { AnimatePresence, motion, useReducedMotion } from "motion/react"
import { Button } from "@/components/ui/button"
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { PasswordField } from "@/components/auth/password-field"
import { initialAuthState, type AuthState, type FieldName } from "@/lib/auth/types"
import { PillLink } from "@/components/site/pill-link"

type FieldConfig = {
  name: FieldName
  label: string
  type: "text" | "email" | "password"
  autoComplete: string
  description?: string
}

/** Opening a form is infrequent and staged, so the parts arrive in order. */
const STAGGER = 0.06
const EASE = [0.2, 0, 0, 1] as const

/**
 * Inputs share one ring so focus reads the same on every field. Monochrome, per
 * DESIGN.md: the ring is structure, and colour is not carrying meaning here.
 */
const INPUT_CLASS =
  "h-11 rounded-[12px] border-hairline bg-surface px-3.5 text-base transition-[border-color,box-shadow] duration-150 " +
  "focus-visible:border-ink focus-visible:ring-[3px] focus-visible:ring-ink/10 " +
  "aria-invalid:border-priority aria-invalid:ring-[3px] aria-invalid:ring-priority/15 md:text-base"

function FormFields({
  fields,
  state,
  submitLabel,
  pendingLabel,
}: {
  fields: FieldConfig[]
  state: AuthState
  submitLabel: string
  pendingLabel: string
}) {
  const { pending } = useFormStatus()
  const [values, setValues] = useState<Partial<Record<FieldName, string>>>({})
  const still = useReducedMotion()

  return (
    <fieldset disabled={pending} className="min-w-0 border-0 p-0 disabled:opacity-70">
      {/* A plain block between the fieldset and the flex group. Chrome otherwise
          collapses that group to 0px once a sibling is added after submit. */}
      <div className="w-full">
        <FieldGroup>
          {fields.map((field, index) => {
            const message = state.errors[field.name]
            const errorId = `${field.name}-error`
            const Control = field.type === "password" ? PasswordField : Input

            return (
              <motion.div
                key={field.name}
                initial={still ? false : { opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.28, ease: EASE, delay: index * STAGGER }}
              >
                <Field data-invalid={message ? true : undefined}>
                  <FieldLabel htmlFor={field.name}>{field.label}</FieldLabel>
                  <Control
                    id={field.name}
                    name={field.name}
                    type={field.type}
                    autoComplete={field.autoComplete}
                    required
                    value={values[field.name] ?? ""}
                    onChange={(event) => {
                      const next = event.target.value
                      setValues((current) => ({ ...current, [field.name]: next }))
                    }}
                    aria-invalid={message ? true : undefined}
                    aria-describedby={message ? errorId : undefined}
                    className={INPUT_CLASS}
                  />
                  {field.description ? (
                    <FieldDescription>{field.description}</FieldDescription>
                  ) : null}
                  {/* Errors arrive and leave rather than appearing between two
                      frames, so the field below does not jump. The exit is
                      shorter than the enter: leaving should be quieter. */}
                  <AnimatePresence initial={false}>
                    {message ? (
                      <motion.div
                        initial={{ opacity: 0, y: -4 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, y: -2 }}
                        transition={{ duration: 0.16, ease: EASE }}
                      >
                        <FieldError id={errorId} errors={[{ message }]} />
                      </motion.div>
                    ) : null}
                  </AnimatePresence>
                </Field>
              </motion.div>
            )
          })}
        </FieldGroup>

        <AnimatePresence initial={false}>
          {state.status === "rejected" && state.message ? (
            <motion.p
              role="alert"
              initial={{ opacity: 0, y: -4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -2 }}
              transition={{ duration: 0.16, ease: EASE }}
              className="mt-4 rounded-[10px] bg-priority-soft px-3 py-2 text-sm leading-5 text-priority"
            >
              {state.message}
            </motion.p>
          ) : null}
        </AnimatePresence>

        <motion.div
          initial={still ? false : { opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.28, ease: EASE, delay: fields.length * STAGGER }}
        >
          <Button
            type="submit"
            variant="pill"
            size="pill"
            className="mt-6 w-full"
            aria-busy={pending}
          >
            {/* The label is the real signal; the dot only accompanies it. Motion
                is never the only cue that something is happening. */}
            {pending ? (
              <span className="inline-flex items-center gap-2">
                <span
                  aria-hidden
                  className="size-1.5 rounded-full bg-on-contrast/70 motion-safe:animate-pulse"
                />
                {pendingLabel}
              </span>
            ) : (
              submitLabel
            )}
          </Button>
        </motion.div>
      </div>
    </fieldset>
  )
}

export function AuthForm({
  action,
  title,
  description,
  submitLabel,
  pendingLabel,
  fields,
  footer,
  acceptedTitle,
  hidden,
}: {
  action: (state: AuthState, formData: FormData) => Promise<AuthState>
  title: string
  description: string
  submitLabel: string
  pendingLabel: string
  fields: FieldConfig[]
  footer: ReactNode
  acceptedTitle: string
  hidden?: { name: string; value: string }[]
}) {
  const [state, formAction] = useActionState(action, initialAuthState)
  const still = useReducedMotion()

  return (
    <motion.div
      initial={still ? false : { opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.36, ease: EASE }}
      className="relative w-full max-w-[440px] rounded-[24px] bg-surface px-6 py-8 shadow-[0_1px_2px_rgba(20,20,20,0.04),0_8px_24px_-12px_rgba(20,20,20,0.10)] ring-1 ring-hairline sm:px-8"
    >
      {state.status === "accepted" ? (
        <div role="status">
          <h1 className="text-[2rem] leading-[1.1] font-bold tracking-[-0.02em] text-balance">
            {acceptedTitle}
          </h1>
          <p className="mt-3 text-[15px] leading-[1.6] text-quiet text-pretty">
            {state.message}
          </p>
          <div className="mt-8">
            <PillLink href="/">Back home</PillLink>
          </div>
        </div>
      ) : (
        <>
          <h1 className="text-[2rem] leading-[1.1] font-bold tracking-[-0.02em] text-balance">
            {title}
          </h1>
          <p className="mt-3 text-[15px] leading-[1.6] text-quiet text-pretty">
            {description}
          </p>
          <form action={formAction} className="mt-8" noValidate>
            {hidden?.map((field) => (
              <input key={field.name} type="hidden" name={field.name} value={field.value} />
            ))}
            <FormFields
              fields={fields}
              state={state}
              submitLabel={submitLabel}
              pendingLabel={pendingLabel}
            />
          </form>
          <div className="mt-6 space-y-3 text-sm leading-6 text-quiet">{footer}</div>
        </>
      )}
    </motion.div>
  )
}
