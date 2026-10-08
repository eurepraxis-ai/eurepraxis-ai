import type { Metadata } from "next"
import { AuthLinks } from "@/components/auth/auth-links"
import { AuthForm } from "@/components/auth/auth-form"
import { requestReset } from "@/lib/auth/actions"

export const metadata: Metadata = {
  title: "Reset password",
  description: "Prepare a password reset for an Eurepraxis workspace.",
}

export default function ForgotPasswordPage() {
  return (
    <AuthForm
      action={requestReset}
      title="Reset password"
      description="If a workspace uses this address, a reset is prepared. Mail is not connected, so the link is returned only when the API is set to show it."
      submitLabel="Continue"
      pendingLabel="Preparing"
      acceptedTitle="Reset prepared"
      fields={[
        {
          name: "email",
          label: "Email",
          type: "email",
          autoComplete: "email",
        },
      ]}
      footer={
        <AuthLinks
          secondary={{
            prompt: "Remembered it?",
            href: "/sign-in",
            label: "Sign in",
          }}
        />
      }
    />
  )
}
