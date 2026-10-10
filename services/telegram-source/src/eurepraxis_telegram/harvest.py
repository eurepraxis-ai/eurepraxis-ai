"""Harvest paper references from Telegram channels.

Channels that curate literature are a genuine discovery surface: a specialist
posts what matters in their field, which is a stronger signal than a keyword
search over everything. This connector reads those posts and turns them into
references the existing resolver already understands.

It stores leads rather than papers. Deciding what a post refers to is this
connector's job; resolving and retrieving is not, and duplicating that here
would give the corpus a second, divergent path into it.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from datetime import UTC, datetime

from dotenv import find_dotenv, load_dotenv

from .references import Reference, extract, title_of

load_dotenv(find_dotenv(usecwd=True), override=False)

log = logging.getLogger("eurepraxis.telegram")

SESSION = os.getenv("TELEGRAM_SESSION", "eurepraxis.session")


class CredentialsMissingError(RuntimeError):
    """Telegram requires credentials only the account holder can create."""


def database():
    """The database this stage reads. See `eurepraxis_store`.

    Kept as a name here because callers import it from this module. The
    choice between a server and a local file is made in one place now.
    """
    from eurepraxis_store import database as _database

    return _database()


def credentials() -> tuple[int, str]:
    api_id = os.getenv("TELEGRAM_API_ID")
    api_hash = os.getenv("TELEGRAM_API_HASH")

    if not api_id or not api_hash:
        raise CredentialsMissingError(
            "TELEGRAM_API_ID and TELEGRAM_API_HASH are not set. Create them at "
            "https://my.telegram.org under 'API development tools', then run "
            "`python -m eurepraxis_telegram.harvest --login` once to sign in."
        )

    return int(api_id), api_hash


def urls_of(message) -> list[str]:
    """Every URL a message points to, including hyperlinked text.

    The "study the paper" link is hyperlinked rather than written out, so its
    URL lives in the message entities and never appears in the text.
    """
    from telethon.tl.types import MessageEntityTextUrl, MessageEntityUrl

    urls: list[str] = []
    try:
        # Telethon resolves the UTF-16 offsets Telegram uses; slicing the text
        # directly would misalign on any message containing an emoji.
        pairs = message.get_entities_text()
    except (AttributeError, TypeError):
        pairs = []

    for entity, text in pairs:
        if isinstance(entity, MessageEntityTextUrl):
            urls.append(entity.url)
        elif isinstance(entity, MessageEntityUrl):
            urls.append(text)

    webpage = getattr(getattr(message, "web_preview", None), "url", None)
    if webpage:
        urls.append(webpage)

    return urls


def store(db, channel: str, message, references: list[Reference], title: str | None) -> int:
    """Record one lead per reference found, keyed so a re-read updates it."""
    stored = 0

    for index, reference in enumerate(references):
        db.leads.update_one(
            {"_id": f"telegram:{channel}:{message.id}:{index}"},
            {
                "$set": {
                    "source": "telegram",
                    "channel": channel,
                    "message_id": message.id,
                    "posted_at": message.date,
                    "kind": reference.kind,
                    "reference": reference.query,
                    # Kept for the cases where an identifier resolves to
                    # nothing and a human has to judge what the post meant.
                    "title_hint": title,
                    "harvested_at": datetime.now(UTC),
                },
                "$setOnInsert": {"status": "pending"},
            },
            upsert=True,
        )
        stored += 1

    return stored


async def harvest(channels: list[str], limit: int, login_only: bool) -> int:
    from telethon import TelegramClient

    api_id, api_hash = credentials()
    db = database()

    async with TelegramClient(SESSION, api_id, api_hash) as client:
        me = await client.get_me()
        log.info("signed in as %s", getattr(me, "username", None) or me.id)
        if login_only:
            log.info("session saved to %s; credentials are not needed again", SESSION)
            return 0

        total = 0
        without = 0

        for channel in channels:
            log.info("reading %s", channel)
            async for message in client.iter_messages(channel, limit=limit):
                # `raw_text`, not `text`: the latter re-renders markdown from
                # the message entities, so a bold title comes back wrapped in
                # asterisks and is stored that way.
                text = message.raw_text or ""
                if not text:
                    continue

                references = extract(text, urls_of(message))
                if not references:
                    # Most posts in a channel are not papers: announcements,
                    # jobs, courses. Silence is the expected outcome.
                    without += 1
                    continue

                total += store(db, channel, message, references, title_of(text))

        log.info("stored %d leads; %d posts referenced no paper", total, without)
        pending = db.leads.count_documents({"status": "pending"})
        log.info("%d leads pending: `eurepraxis leads ingest`", pending)

    return 0


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    parser = argparse.ArgumentParser(description="Harvest paper references from Telegram")
    parser.add_argument(
        "channels",
        nargs="*",
        default=None,
        help="channel usernames, e.g. Bioinformatics (default: TELEGRAM_CHANNELS)",
    )
    parser.add_argument("--limit", type=int, default=100, help="messages per channel")
    parser.add_argument(
        "--login",
        action="store_true",
        help="sign in and save the session, then exit",
    )
    args = parser.parse_args()

    channels = args.channels or [
        c.strip() for c in (os.getenv("TELEGRAM_CHANNELS") or "").split(",") if c.strip()
    ]
    if not channels and not args.login:
        log.error("no channels given; pass them as arguments or set TELEGRAM_CHANNELS")
        return 1

    try:
        return asyncio.run(harvest(channels, args.limit, args.login))
    except CredentialsMissingError as e:
        log.error("%s", e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
