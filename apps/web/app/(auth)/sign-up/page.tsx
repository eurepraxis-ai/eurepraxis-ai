import type { Metadata } from "next"
import { AuthLinks } from "@/components/auth/auth-links"
import { AuthForm } from "@/components/auth/auth-form"
import { signUp } from "@/lib/auth/actions"
import { paidPlan } from "@/lib/billing/plans"

export const metadata: Metadata = {
  title: "Start a run",
  description: "Open an Eurepraxis workspace on the Reader pool.",
}

export default async function SignUpPage({
  searchParams,
}: {
  searchParams: Promise<{ plan?: string | string[] }>
}) {
  // Validated rather than echoed: the value comes from a URL and ends up in a
  // server action. Anything unrecognised reads as no choice at all.
  const chosen = paidPlan((await searchParams).plan)

  return (
    <AuthForm
      action={signUp}
      title={chosen ? `Start on ${chosen}` : "Start a run"}
      description={
        chosen
          ? `Your workspace opens first. Payment for ${chosen} comes after, and nothing is charged until you confirm it.`
          : "A new workspace starts on the Reader pool of one million hosted tokens."
      }
      submitLabel="Continue"
      pendingLabel="Opening"
      acceptedTitle="Workspace opened"
      hidden={chosen ? [{ name: "plan", value: chosen }] : undefined}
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
