import type { Metadata } from "next"
import { AuthLinks } from "@/components/auth/auth-links"
import { AuthForm } from "@/components/auth/auth-form"
import { signIn } from "@/lib/auth/actions"

export const metadata: Metadata = {
  title: "Sign in",
  description: "Sign in to an Eurepraxis workspace.",
}

export default function SignInPage() {
  return (
    <AuthForm
      action={signIn}
      title="Sign in"
      description="Open a workspace that already exists."
      submitLabel="Sign in"
      pendingLabel="Checking"
      acceptedTitle="Signed in"
      fields={[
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
          autoComplete: "current-password",
        },
      ]}
      footer={
        <AuthLinks
          primary={{ href: "/forgot-password", label: "Forgot password" }}
          secondary={{
            prompt: "New to Eurepraxis?",
            href: "/sign-up",
            label: "Start a run",
          }}
        />
      }
    />
  )
}
