export const site = {
  name: "Eurepraxis",
  cta: { href: "/sign-up", label: "Start a run" },
  nav: [
    { href: "/#method", label: "Method" },
    { href: "/#pricing", label: "Pricing" },
    { href: "/sign-in", label: "Sign in" },
  ],
} as const

export const numpyRecord = {
  title: "Array programming with NumPy",
  authors: "Charles R. Harris and others",
  venue: "Nature (2020)",
  doi: "10.1038/s41586-020-2649-2",
  pmid: "32939066",
} as const

export const sampleRun = {
  id: "run-20260917-005909",
  query: "sickle cell disease AND hydroxyurea",
  papers: 6,
  weekLabel: "14-20 Sep 2026",
  dayId: "thu",
} as const

export const sampleStages = [
  { name: "Ingest", detail: "6 papers", state: "Done" },
  { name: "Parse", detail: "Full text read", state: "Done" },
  { name: "Extract", detail: "Quota exhausted", state: "Stopped" },
  { name: "Relate", detail: "Not started", state: "Waiting" },
] as const

export const sampleWeek = [
  { id: "mon", label: "Mon", date: "14" },
  { id: "tue", label: "Tue", date: "15" },
  { id: "wed", label: "Wed", date: "16" },
  { id: "thu", label: "Thu", date: "17" },
  { id: "fri", label: "Fri", date: "18" },
  { id: "sat", label: "Sat", date: "19" },
  { id: "sun", label: "Sun", date: "20" },
] as const

export const faqs = [
  {
    q: "Is this a chatbot over papers?",
    a: "No. A summary of a PDF is not the product. The record is the chain from a passage to a claim, a finding, and a gap.",
  },
  {
    q: "Which papers can it read?",
    a: "Search stores Europe PMC open-access full text that is in EPMC. Resolve also checks Crossref, PubMed, and DataCite. Full text can come from Europe PMC, arXiv, or a URL you pass.",
  },
  {
    q: "What remains when a run stops?",
    a: "Stages are saved as they finish. The sample sickle-cell run ingested six papers, parsed, then stopped when extract hit its quota. That run can still be read.",
  },
] as const

export const plans = [
  {
    name: "Bench",
    price: "$0",
    tokens: "0",
    audience: "Local CLI",
    note: "No hosted tokens. Resolve a paper without an account.",
    points: [
      "Resolve a DOI, PMID, or title",
      "Store one record per DOI",
      "Read a run after a stage stops",
    ],
    tone: "light",
  },
  {
    name: "Reader",
    price: "$29",
    tokens: "1,000,000",
    audience: "One person",
    note: "A monthly extract pool for a single investigator.",
    points: [
      "Hosted search and extract",
      "One investigation at a time",
      "A stopped stage stays readable",
    ],
    tone: "light",
  },
  {
    name: "Lab",
    price: "$96",
    tokens: "6,000,000",
    audience: "For a group",
    note: "One shared pool for a research group.",
    points: [
      "Shared runs for the group",
      "Reports that keep the chain",
      "More than one investigation at a time",
    ],
    tone: "ink",
  },
  {
    name: "Institute",
    price: "$240",
    tokens: "20,000,000",
    audience: "Metered past the pool",
    note: "After the pool, each extra million tokens is $12.",
    points: [
      "A department-sized pool",
      "Usage counted per run",
      "The same chain at higher volume",
    ],
    tone: "light",
  },
] as const
