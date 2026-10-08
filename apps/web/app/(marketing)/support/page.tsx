import type { Metadata } from "next"
import { PillLink } from "@/components/site/pill-link"
import { Section } from "@/components/site/section"
import { site } from "@/lib/content/site"

export const metadata: Metadata = {
  title: "Support",
  description: "How to get help with Eurepraxis on this build.",
}

export default function SupportPage() {
  return (
    <Section tone="white" padding="hero">
      <h1 className="max-w-[16rem] text-[2.5rem] leading-[1.05] font-bold tracking-[-0.02em] sm:text-5xl">
        Support
      </h1>
      <p className="mt-6 max-w-[62ch] text-[16px] leading-[1.6] text-quiet">
        Support mail is not connected on this build. A paper can still be resolved from the local research CLI, with no account.
      </p>
      <div className="mt-8">
        <PillLink href={site.cta.href}>{site.cta.label}</PillLink>
      </div>
    </Section>
  )
}
