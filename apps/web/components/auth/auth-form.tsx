"use client"

import { useState, type ReactNode } from "react"
import { useActionState } from "react"
import { useFormStatus } from "react-dom"
import { Button } from "@/components/ui/button"
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { initialAuthState, type AuthState, type FieldName } from "@/lib/auth/types"
import { PillLink } from "@/components/site/pill-link"

type FieldConfig = {
  name: FieldName
  label: string
  type: "text" | "email" | "password"
  autoComplete: string
  description?: string
}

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

  return (
    <fieldset disabled={pending} className="min-w-0 border-0 p-0 disabled:opacity-70">
      {/* A plain block between the fieldset and the flex group. Chrome otherwise
          collapses that group to 0px once a sibling is added after submit. */}
      <div className="w-full">
        <FieldGroup>
          {fields.map((field) => {
            const message = state.errors[field.name]
            const errorId = `${field.name}-error`
            return (
              <Field key={field.name} data-invalid={message ? true : undefined}>
                <FieldLabel htmlFor={field.name}>{field.label}</FieldLabel>
                <Input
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
                  className="h-11 rounded-[12px] bg-white px-3 text-base md:text-base"
                />
                {field.description ? (
                  <FieldDescription>{field.description}</FieldDescription>
                ) : null}
                <FieldError id={errorId} errors={[{ message }]} />
              </Field>
            )
          })}
        </FieldGroup>
        {state.status === "rejected" && state.message ? (
          <p role="alert" className="mt-4 text-sm text-priority">
            {state.message}
          </p>
        ) : null}
        <Button
          type="submit"
          variant="pill"
          size="pill"
          className="mt-6 w-full"
          aria-busy={pending}
        >
          {pending ? pendingLabel : submitLabel}
        </Button>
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

  return (
    <div className="w-full max-w-[440px] rounded-[24px] bg-white px-6 py-8 shadow-[0_1px_1px_rgba(20,20,20,0.04)] ring-1 ring-hairline sm:px-8">
      {state.status === "accepted" ? (
        <div role="status">
          <h1 className="text-[2rem] leading-[1.1] font-bold tracking-[-0.02em]">
            {acceptedTitle}
          </h1>
          <p className="mt-3 text-[15px] leading-[1.6] text-quiet">{state.message}</p>
          <div className="mt-8">
            <PillLink href="/">Back home</PillLink>
          </div>
        </div>
      ) : (
        <>
          <h1 className="text-[2rem] leading-[1.1] font-bold tracking-[-0.02em]">
            {title}
          </h1>
          <p className="mt-3 text-[15px] leading-[1.6] text-quiet">{description}</p>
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
    </div>
  )
}
