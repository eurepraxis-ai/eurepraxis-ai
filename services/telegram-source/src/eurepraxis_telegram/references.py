"""Pull paper references out of Telegram messages.

Channels that post papers follow loose conventions: a title in bold, a journal,
and a "Study the paper" hyperlink whose URL is the only reliable part. The text
is written for humans and varies by channel, so extraction leans on identifiers
that cannot be mistaken — a DOI, a PMID, a PMC id, an arXiv id — and treats the
prose as a fallback.

Nothing here talks to Telegram. It takes message text and its entity URLs, so
it can be tested exhaustively without an account.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, unquote, urlparse

#: A DOI as it appears in text or at the end of a resolver URL.
DOI = re.compile(r"\b(10\.\d{4,9}/[-._;()/:a-z0-9<>+\[\]]+)", re.I)

#: Identifiers carried in URLs rather than prose.
PMC = re.compile(r"\b(PMC\d{6,9})\b", re.I)
PMID = re.compile(r"\bPMID:?\s*(\d{6,8})\b", re.I)
ARXIV = re.compile(r"\barxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})(?:v\d+)?", re.I)
PUBMED_URL = re.compile(r"pubmed\.ncbi\.nlm\.nih\.gov/(\d{6,8})", re.I)

#: Trailing characters that punctuation or markup glue onto a DOI.
_TRAILING = ".,;:)]}>\"'"

#: Path segments publishers append after the DOI in an article URL.
#: `frontiersin.org/articles/10.3389/x/full` carries the DOI and then the view.
_VIEW_SEGMENTS = frozenset(
    {
        "abstract",
        "citation",
        "epdf",
        "full",
        "fulltext",
        "html",
        "meta",
        "pdf",
        "references",
        "supplementary",
    }
)

#: File extensions on the last segment of a download URL.
_EXTENSIONS = (".pdf", ".xml", ".html", ".epub", ".full")

#: Suffixes publishers add to a DOI-named file: `..._reference.pdf`.
_FILE_SUFFIXES = ("_reference", "_supplementary", "_supp", "-supplementary")

#: Link shorteners and trackers that hide the real destination. A reference
#: taken from one of these resolves to the wrapper, not the paper.
OPAQUE_HOSTS = frozenset(
    {
        "bit.ly",
        "buff.ly",
        "doi.org",  # not opaque, but handled by DOI extraction instead
        "t.co",
        "tinyurl.com",
    }
)


@dataclass(frozen=True, slots=True)
class Reference:
    """A resolvable reference found in a message."""

    kind: str
    value: str

    @property
    def query(self) -> str:
        """The form `eurepraxis resolve` accepts."""
        return {
            "doi": self.value,
            "pmid": f"PMID:{self.value}",
            "pmc": self.value,
            "arxiv": f"10.48550/arXiv.{self.value}",
        }.get(self.kind, self.value)


def clean_doi(raw: str) -> str:
    """Recover a DOI from the URL or prose it was found in.

    A DOI may contain slashes, so a pattern that accepts them also swallows
    whatever the publisher appended: the view (`/full`), the file
    (`/btag353.pdf`), or an internal article id. Those arrive looking like part
    of the identifier and resolve to nothing, which reads as a missing paper
    rather than a mangled reference.
    """
    doi = unquote(raw).rstrip(_TRAILING)

    prefix, _, suffix = doi.partition("/")
    if not suffix:
        return doi

    segments = suffix.split("/")

    # A file extension belongs to the file, not to the identifier.
    last = segments[-1]
    for extension in _EXTENSIONS:
        if last.lower().endswith(extension):
            last = last[: -len(extension)]
            break
    for marker in _FILE_SUFFIXES:
        if last.lower().endswith(marker):
            last = last[: -len(marker)]
            break
    segments[-1] = last

    while len(segments) > 1:
        last = segments[-1]
        # A view name, an empty segment, or a repeat of an earlier one, which
        # is how publishers name the file after the article.
        if (
            not last
            or last.lower() in _VIEW_SEGMENTS
            or last in segments[:-1]
            # An internal article id, always longer than a DOI's own numbering.
            or (last.isdigit() and len(last) >= 6)
        ):
            segments.pop()
            continue
        break

    return f"{prefix}/{'/'.join(segments)}".rstrip(_TRAILING)


def unwrap(url: str) -> str:
    """Recover a destination hidden behind a redirect parameter.

    Channels often route links through a tracker carrying the real URL in a
    query parameter, and resolving the wrapper would fetch the tracker.
    """
    parsed = urlparse(url)
    for key in ("url", "u", "target", "redirect", "link"):
        values = parse_qs(parsed.query).get(key)
        if values and values[0].startswith("http"):
            return unquote(values[0])
    return url


def from_url(url: str) -> Reference | None:
    """Identify a paper from a single URL."""
    url = unwrap(url)

    if match := DOI.search(url):
        return Reference("doi", clean_doi(match.group(1)))
    if match := PUBMED_URL.search(url):
        return Reference("pmid", match.group(1))
    if match := ARXIV.search(url):
        return Reference("arxiv", match.group(1))
    if match := PMC.search(url):
        return Reference("pmc", match.group(1).upper())

    return None


def from_text(text: str) -> list[Reference]:
    """Identify papers named in the body of a message."""
    found: list[Reference] = []

    for match in DOI.finditer(text):
        found.append(Reference("doi", clean_doi(match.group(1))))
    for match in PMID.finditer(text):
        found.append(Reference("pmid", match.group(1)))
    for match in PMC.finditer(text):
        found.append(Reference("pmc", match.group(1).upper()))

    return found


def extract(text: str, urls: list[str] | None = None) -> list[Reference]:
    """Every distinct reference a message points to.

    URLs are read first: the "Study the paper" link is the author's own
    statement of what the post is about, while a DOI mentioned in passing may
    belong to something cited rather than the subject.
    """
    found: list[Reference] = []

    for url in urls or []:
        if reference := from_url(url):
            found.append(reference)

    found.extend(from_text(text))

    # Order-preserving deduplication, so the link's reference stays first.
    seen: set[tuple[str, str]] = set()
    unique: list[Reference] = []
    for reference in found:
        key = (reference.kind, reference.value.lower())
        if key not in seen:
            seen.add(key)
            unique.append(reference)

    return unique


#: The labelled metadata lines these posts are built from. Matched as labels
#: rather than "any line containing a colon", because scientific titles contain
#: colons constantly — "SARS-CoV-2: origins" is a title, not a label.
_LABELS = re.compile(
    r"^\s*(journal|authors?|universit(y|ies)|affiliations?|publish(ed)?\s*year|"
    r"year|doi|channel|source|tags?|abstract|impact\s*factor|i\.?f\.?)\b\s*:",
    re.I,
)

#: Markdown emphasis Telegram renders from entities. Reading `raw_text` avoids
#: these, but a post may also contain them literally.
_EMPHASIS = re.compile(r"\*\*|__|~~|\*|_|`")


def _strip_ornament(line: str) -> str:
    """Remove the decoration a channel puts in front of a title.

    Channels prefix titles with an emoji that differs between channels and even
    between posts, so anything non-alphanumeric is stripped from the front
    rather than matched against a list of the ones seen so far.
    """
    stripped = _EMPHASIS.sub("", line).strip()

    index = 0
    # `#` and `@` stop the scan rather than being stripped: a hashtag row would
    # otherwise arrive looking like an ordinary line of prose.
    while index < len(stripped) and not (stripped[index].isalnum() or stripped[index] in "(\"'#@"):
        index += 1

    return stripped[index:].strip()


def title_of(text: str) -> str | None:
    """The post's own title line, kept as a fallback for resolution.

    Channels put the title first, behind a decorative character. It is only a
    hint: a title search can return the wrong paper, so it is used when no
    identifier was found rather than instead of one — and it is stored so a
    human can tell when an identifier resolved to something else.
    """
    for line in text.splitlines():
        if _LABELS.match(line.strip().lstrip("\U0001f300-\U0001faff \t")):
            continue

        candidate = _strip_ornament(line)
        if not candidate or _LABELS.match(candidate):
            continue
        # Hashtag rows, channel handles and other short furniture.
        if len(candidate) < 25 or candidate.startswith(("#", "@")):
            continue

        return candidate

    return None
