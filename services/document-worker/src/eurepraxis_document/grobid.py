"""GROBID client.

GROBID turns a PDF into TEI that knows its own structure. The two flags below
are not optional extras: without ``teiCoordinates`` there are no page numbers at
all, and without ``segmentSentences`` passages arrive paragraph-sized, which is
too coarse to anchor a claim.
"""

from __future__ import annotations

import httpx

DEFAULT_URL = "http://localhost:8070"

#: GROBID is slow by nature -- full-text parsing of a long PDF takes over a
#: minute -- so the timeout is generous rather than optimistic.
DEFAULT_TIMEOUT = httpx.Timeout(300.0, connect=10.0)


class GrobidError(RuntimeError):
    pass


class GrobidClient:
    def __init__(self, base_url: str = DEFAULT_URL, timeout: httpx.Timeout | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout or DEFAULT_TIMEOUT

    def alive(self) -> bool:
        try:
            response = httpx.get(f"{self.base_url}/api/isalive", timeout=10.0)
        except httpx.HTTPError:
            return False
        return response.status_code == 200

    def process_fulltext(self, pdf: bytes) -> str:
        """Parse a PDF into TEI XML."""
        try:
            response = httpx.post(
                f"{self.base_url}/api/processFulltextDocument",
                files={"input": ("document.pdf", pdf, "application/pdf")},
                data={
                    # Page numbers come from coordinates; without this the TEI
                    # has no page information to recover.
                    "teiCoordinates": "s",
                    "segmentSentences": "1",
                    "consolidateHeader": "0",
                },
                timeout=self.timeout,
            )
        except httpx.HTTPError as e:
            raise GrobidError(f"grobid request failed: {e}") from e

        if response.status_code != 200:
            raise GrobidError(f"grobid returned HTTP {response.status_code}")

        return response.text
