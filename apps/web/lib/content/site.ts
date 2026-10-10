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

/**
 * The stages of run-20260917-005909 as they were actually recorded. It reached
 * embed and stopped there; naming a different stage would describe a run that
 * did not happen while citing one that did.
 */
export const sampleStages = [
  { name: "Ingest", detail: "6 papers", state: "Done" },
  { name: "Parse", detail: "Full text read", state: "Done" },
  { name: "Extract", detail: "Claims on the chain", state: "Done" },
  { name: "Embed", detail: "Stopped partway", state: "Stopped" },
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
    a: "Stages are saved as they finish. The sickle-cell run shown here ingested six papers, parsed them, extracted their claims, then stopped partway through embedding. Everything up to that point is still readable.",
  },
] as const

/**
 * Choosing a plan opens a sign-up; nothing is charged until it is confirmed on
 * the payment page. Every sign-up opens on Bench, personal or shared, so a
 * hosted pool is something a plan buys rather than something an account is
 * given.
 * Checkout from a signed-in workspace runs only when the API has a payments
 * key, and returning from that page does not add tokens by itself.
 *
 * Plan points state only what the code does. The tiers run the same pipeline.
 * Nothing limits how many runs a pool starts. A pool that would be exceeded
 * refuses the run; it is not metered past it.
 */
export const plans = [
  {
    name: "Bench",
    price: "$0",
    unit: "",
    papers: "Unmetered",
    perPaper: "You pay your model provider directly",
    tokens: "0",
    audience: "Your machine, your model key",
    note: "The whole pipeline runs locally. Nothing is withheld from this tier.",
    points: [
      "Every stage, from search to experiment",
      "Your own provider and your own key",
      "Nothing leaves your machine",
    ],
    tone: "light",
  },
  {
    name: "Reader",
    price: "$29",
    unit: "/month",
    papers: "100 papers",
    perPaper: "29c a paper",
    tokens: "1,000,000",
    audience: "One investigator",
    note: "Hosted runs, so no provider key and no machine of your own to keep running.",
    points: [
      "100 papers a month, hosted",
      "The chain from passage to experiment",
      "A stopped stage stays readable",
    ],
    tone: "light",
  },
  {
    name: "Lab",
    price: "$96",
    unit: "/month",
    papers: "600 papers",
    perPaper: "16c a paper",
    tokens: "6,000,000",
    audience: "A standing question",
    note: "Six times the pool, for a corpus you keep adding to rather than one review.",
    points: [
      "600 papers a month, hosted",
      "Reports that keep the chain",
      "Usage counted per run",
    ],
    tone: "ink",
  },
  {
    name: "Institute",
    price: "$240",
    unit: "/month",
    papers: "2,000 papers",
    perPaper: "12c a paper",
    tokens: "20,000,000",
    audience: "A department",
    note: "The largest pool. A run that would pass it is refused, not billed.",
    points: [
      "2,000 papers a month, hosted",
      "No surprise overage",
      "The same chain at higher volume",
    ],
    tone: "light",
  },
] as const

/**
 * The plans differ in one thing, and saying so is better than implying more.
 * Teams, concurrency limits and per-tier features do not exist: every tier runs
 * the same pipeline and the pool is the only difference.
 */
export const pricingTerms = [
  "Every tier runs the same chain. The pool is the only difference between them.",
  "A paper costs 10,000 hosted tokens, whatever stage it reaches.",
  "A run that would pass your pool is refused before it starts, never billed past it.",
] as const

export const academicNote =
  "Eurepraxis is built in Zambia, for researchers working where these prices are not neutral. If a departmental budget does not reach, write to us: the local tier costs nothing to run and the hosted pools are negotiable."

export const corpus = {
  papers: 251,
  claims: 19343,
  citations: 6760,
  passages: 23331,
} as const

/**
 * The chain as it runs today. Each stage names what it produces and how many
 * of them exist, so the page describes a pipeline that ran rather than one that
 * was designed.
 */
export const chain = [
  {
    stage: "Claim",
    count: 19343,
    line: "An assertion, kept with the verbatim sentence it was read from.",
    guard: "A claim whose quote is absent from its passage is discarded.",
  },
  {
    stage: "Relation",
    count: 277,
    line: "How a claim stands to one from another paper.",
    guard: "Candidates come only from other papers, and most are unrelated.",
  },
  {
    stage: "Finding",
    count: 11,
    line: "What several papers jointly establish.",
    guard: "Author overlap is measured: papers sharing an author are not separate witnesses.",
  },
  {
    stage: "Limitation",
    count: 141,
    line: "What a paper says constrains its own work.",
    guard: "Read from the authors' own words, not inferred.",
  },
  {
    stage: "Gap",
    count: 78,
    line: "What the literature has not established.",
    guard: "Every gap cites the stated limitation it follows from, or it is discarded.",
  },
  {
    stage: "Problem",
    count: 22,
    line: "The unresolved question a gap implies.",
    guard: "Grounded in the gap it came from.",
  },
  {
    stage: "Hypothesis",
    count: 23,
    line: "A falsifiable explanation worth testing.",
    guard: "Marked as a proposal, never as a finding.",
  },
  {
    stage: "Experiment",
    count: 5,
    line: "A design that would test it.",
    guard: "Names the hypothesis it tests and the outcome expected.",
  },
] as const

/**
 * Stated as a plan, not as a capability. Presenting these as working is the one
 * thing that would make everything above untrustworthy, because a reader who
 * finds one false claim has no reason to believe the true ones.
 */
export const roadmap = {
  note: "Not built yet. Listed so the working parts above can be taken at face value.",
  items: [
    {
      title: "Invitation mail",
      line: "An owner can open a shared workspace and copy a one-time invitation. Mail is not sent. The new workspace starts on Bench with no hosted tokens.",
    },
    {
      title: "Checkout",
      line: "This page does not charge a card. A signed-in owner reaches checkout only when that deployment has a payments key, and coming back from the payment page does not add tokens.",
    },
    {
      title: "Measured confidence",
      line: "Every statement carries a model's own confidence, which is uncalibrated. The review harness exists; no sample has been judged yet.",
    },
    {
      title: "Durable runs",
      line: "A person can pause a run and resume it. A crash still does not resume the run by itself.",
    },
  ],
} as const
