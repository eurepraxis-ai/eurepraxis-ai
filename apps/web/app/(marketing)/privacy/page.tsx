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
          A valid sign-up opens a personal workspace on Bench, which has no hosted pool. Reset mail is not connected, so a valid address does not send a message. An invitation is a token the owner copies; that mail is not sent either.
        </p>
        <p>
          This site does not run analytics. The sign-in cookie and the selected-workspace cookie identify the session and the pool. They are not tracking cookies.
        </p>
      </div>
    </Section>
  )
}
