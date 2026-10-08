import type { Metadata } from "next"
import { AuthLinks } from "@/components/auth/auth-links"
import { AuthForm } from "@/components/auth/auth-form"
import { resetPassword } from "@/lib/auth/actions"

export const metadata: Metadata = {
  title: "Choose a password",
  description: "Set a new password for an Eurepraxis workspace.",
}

function one(value: string | string[] | undefined): string {
  return Array.isArray(value) ? (value[0] ?? "") : (value ?? "")
}

export default async function ResetPasswordPage({
  searchParams,
}: {
  searchParams: Promise<{ token?: string | string[] }>
}) {
  const token = one((await searchParams).token)

  return (
    <AuthForm
      action={resetPassword}
      title="Choose a password"
      description={
        token
          ? "This replaces the password on the workspace and signs you in."
          : "Open the reset link to choose a new password."
      }
      submitLabel="Update password"
      pendingLabel="Updating"
      acceptedTitle="Password updated"
      hidden={[{ name: "token", value: token }]}
      fields={[
        {
          name: "password",
          label: "New password",
          type: "password",
          autoComplete: "new-password",
          description: "At least 8 characters.",
        },
        {
          name: "confirm",
          label: "Confirm password",
          type: "password",
          autoComplete: "new-password",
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
