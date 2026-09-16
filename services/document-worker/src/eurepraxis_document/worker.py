"""Worker entrypoint: GROBID/PyMuPDF parsing into passages with section and page provenance.

Subscribes to domain events rather than being called directly.
See docs/DOMAIN-MODEL.md section 7.
"""

from __future__ import annotations


async def main() -> None:
    raise NotImplementedError("Phase 1 scaffold: see docs/ROADMAP.md")


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
