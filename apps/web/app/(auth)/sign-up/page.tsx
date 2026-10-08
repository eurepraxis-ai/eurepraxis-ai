import type { Metadata } from "next"
import { AuthLinks } from "@/components/auth/auth-links"
import { AuthForm } from "@/components/auth/auth-form"
import { signUp } from "@/lib/auth/actions"

export const metadata: Metadata = {
  title: "Start a run",
  description: "Open an Eurepraxis workspace on the Reader pool.",
}

export default function SignUpPage() {
  return (
    <AuthForm
      action={signUp}
      title="Start a run"
      description="A new workspace starts on the Reader pool of one million hosted tokens."
      submitLabel="Continue"
      pendingLabel="Opening"
      acceptedTitle="Workspace opened"
      fields={[
        {
          name: "name",
          label: "Name",
          type: "text",
          autoComplete: "name",
        },
        {
          name: "email",
          label: "Email",
          type: "email",
          autoComplete: "email",
        },
        {
          name: "password",
          label: "Password",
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
            prompt: "Already have a workspace?",
            href: "/sign-in",
            label: "Sign in",
          }}
        />
      }
    />
  )
}
