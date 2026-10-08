import type { Metadata } from "next"
import { Section } from "@/components/site/section"

export const metadata: Metadata = {
  title: "Privacy",
  description: "What this Eurepraxis site does with the details you type.",
}

export default function PrivacyPage() {
  return (
    <Section tone="white" padding="hero">
      <h1 className="max-w-[16rem] text-[2.5rem] leading-[1.05] font-bold tracking-[-0.02em] sm:text-5xl">
        Privacy
      </h1>
      <div className="mt-8 max-w-[62ch] space-y-4 text-[16px] leading-[1.6] text-quiet">
        <p>
          Sign-in, sign-up, and reset forms are checked on the server. The password is not written to a database, a file, or a cookie.
        </p>
        <p>
          A valid sign-up does not open a workspace. Reset mail is not connected, so a valid address does not send a message.
        </p>
        <p>This site does not run analytics and does not set a tracking cookie.</p>
      </div>
    </Section>
  )
}
