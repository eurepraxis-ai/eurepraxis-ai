import { Eyebrow, Section, SectionTitle } from "@/components/site/section"
import { chain, corpus } from "@/lib/content/site"

/**
 * The working pipeline, stage by stage.
 *
 * Each row carries a count and the guard that stands behind it. The counts are
 * read from the corpus, so the section describes a pipeline that ran rather
 * than one that was designed — and the guards are what make the counts worth
 * anything, since a number of claims is only as good as the rule that let them
 * in.
 */
export function Chain() {
  return (
    <Section id="chain" tone="white">
      <Eyebrow>The chain</Eyebrow>
      <SectionTitle>Every step keeps its source.</SectionTitle>
      <p className="mt-4 max-w-[38rem] text-[17px] leading-[1.5] text-pretty text-quiet">
        A passage becomes a claim, claims become a finding, and a finding&rsquo;s stated
        limitations become a gap. Nothing moves up without carrying what it came from,
        so a proposed experiment can be walked back to a sentence on a page.
      </p>

      <dl className="mt-10 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {chain.map((step) => (
          <div
            key={step.stage}
            className="rounded-[18px] border border-hairline bg-surface p-5"
          >
            <dt className="flex items-baseline justify-between gap-3">
              <span className="text-[15px] font-semibold tracking-tight text-ink">
                {step.stage}
              </span>
              {/* The accent marks what resolved. Tabular figures so the row of
                  counts does not shift between cards. */}
              <span className="font-mono text-[13px] tabular-nums text-verdigris">
                {step.count.toLocaleString("en")}
              </span>
            </dt>
            <dd className="mt-2 text-[14px] leading-[1.55] text-pretty text-quiet">
              {step.line}
            </dd>
            <dd className="mt-3 border-t border-hairline pt-3 text-[13px] leading-[1.5] text-pretty text-mist">
              {step.guard}
            </dd>
          </div>
        ))}
      </dl>

      <p className="mt-6 max-w-[46rem] text-[15px] leading-[1.6] text-pretty text-quiet">
        Counted from the working corpus:{" "}
        <span className="tabular-nums text-ink">{corpus.papers.toLocaleString("en")}</span>{" "}
        papers,{" "}
        <span className="tabular-nums text-ink">{corpus.passages.toLocaleString("en")}</span>{" "}
        passages and{" "}
        <span className="tabular-nums text-ink">{corpus.citations.toLocaleString("en")}</span>{" "}
        parsed references. The later stages are smaller because the corpus is still being
        embedded, not because the chain narrows.
      </p>
    </Section>
  )
}
