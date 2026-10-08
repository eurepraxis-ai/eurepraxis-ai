import { Eyebrow, Section, SectionTitle } from "@/components/site/section"
import { roadmap } from "@/lib/content/site"

/**
 * Deliberately plain, and deliberately on the page.
 *
 * None of this uses the accent and none of it is written as a capability. A
 * reader who finds one false claim has no reason to believe the true ones, so
 * naming what is missing is what makes the rest of the page worth reading.
 */
export function Roadmap() {
  return (
    <Section id="roadmap" tone="paper">
      <Eyebrow>Not yet</Eyebrow>
      <SectionTitle>What this does not do.</SectionTitle>
      <p className="mt-4 max-w-[38rem] text-[17px] leading-[1.5] text-pretty text-quiet">
        {roadmap.note}
      </p>

      <ul className="mt-10 grid gap-x-10 gap-y-8 sm:grid-cols-2">
        {roadmap.items.map((item) => (
          <li key={item.title} className="border-t border-hairline pt-4">
            <h3 className="text-[16px] font-semibold tracking-tight text-ink">
              {item.title}
            </h3>
            <p className="mt-2 max-w-[28rem] text-[14px] leading-[1.6] text-pretty text-quiet">
              {item.line}
            </p>
          </li>
        ))}
      </ul>
    </Section>
  )
}
