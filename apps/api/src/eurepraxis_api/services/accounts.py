"""Workspaces, access tokens, and the hosted-token pool a run spends.

Passwords are stored as PBKDF2-SHA256. Access tokens and reset tokens are
stored as SHA-256 digests, so the raw value exists only in the response that
issued it. A new workspace opens on the Reader pool because checkout is not
open. Bench stays the zero-token local CLI plan.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import unicodedata
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from eurepraxis_report.runs import database
from pymongo import ReturnDocument

PBKDF2_ROUNDS = 210_000
ACCESS_TTL = timedelta(days=14)
RESET_TTL = timedelta(hours=1)
TOKENS_PER_PAPER = 10_000

# Published monthly pools. Institute overage is a checkout concern and is not
# granted here: a run that would pass the pool is refused.
PLANS: dict[str, int] = {
    "Bench": 0,
    "Reader": 1_000_000,
    "Lab": 6_000_000,
    "Institute": 20_000_000,
}
DEFAULT_PLAN = "Reader"

_indexes_ready = False
_dummy_hashes: dict[int, str] = {}


class AccountError(Exception):
    def __init__(self, status: int, detail: str | dict[str, Any]):
        self.status = status
        self.detail = detail
        super().__init__(detail if isinstance(detail, str) else "account error")


def clock() -> datetime:
    return datetime.now(UTC)


def password_rounds() -> int:
    raw = os.getenv("EUREPRAXIS_PASSWORD_ROUNDS")
    if raw:
        return int(raw)
    return PBKDF2_ROUNDS


def expose_reset_tokens() -> bool:
    """Return the raw reset token when mail is not configured.

    Left off in a normal deployment so the forgot-password response is the
    same whether or not the address has a workspace. Set
    EUREPRAXIS_EXPOSE_RESET_TOKEN=1 on a local API so the web companion can
    show the reset link.
    """
    return os.getenv("EUREPRAXIS_EXPOSE_RESET_TOKEN", "") == "1"


def store():
    """The Mongo database, with account indexes created once."""
    global _indexes_ready
    db = database()
    if not _indexes_ready:
        ensure_indexes(db)
        _indexes_ready = True
    return db


def ensure_indexes(db) -> None:
    db.accounts.create_index([("email", 1)], unique=True)
    db.sessions.create_index([("account_id", 1)])
    db.usage.create_index([("account_id", 1)])
    db.chats.create_index([("account_id", 1)])

    # Expiry is enforced on read, so a stale session is never honoured. These
    # make the rows go away as well: without them every session and every reset
    # token ever issued is retained indefinitely, which is a growing store of
    # credential material that no longer has any purpose.
    _expiring_index(db.sessions, "expires_at")
    _expiring_index(db.password_resets, "expires_at")


def _expiring_index(collection, field: str) -> None:
    """Create a TTL index, replacing a plain one on the same field.

    MongoDB refuses a second index with the same key and different options, and
    earlier deployments created these without expiry, so the old one is dropped
    rather than leaving the collection without a TTL.
    """
    name = f"{field}_ttl"
    try:
        collection.create_index([(field, 1)], name=name, expireAfterSeconds=0)
        return
    except Exception as exc:
        if exc.__class__.__name__ not in ("OperationFailure", "IndexOptionsConflict"):
            raise

    for existing in collection.list_indexes():
        keys = list(existing.get("key", {}))
        if keys == [field] and existing.get("name") != name:
            collection.drop_index(existing["name"])

    collection.create_index([(field, 1)], name=name, expireAfterSeconds=0)


def run_cost(limit: int) -> int:
    """Hosted tokens one investigation draws.

    Each paper in the requested limit takes a fixed extract allotment. The
    charge is recorded before the child process starts.
    """
    return limit * TOKENS_PER_PAPER


def normalize_email(email: str) -> str:
    return email.strip().lower()


def validate_name(name: str) -> str | None:
    trimmed = name.strip()
    if not trimmed:
        return "Enter your name."
    if not _name_ok(trimmed):
        return "Use letters, spaces, hyphens, or apostrophes."
    return None


def validate_email(email: str) -> str | None:
    trimmed = email.strip()
    if not trimmed:
        return "Enter an email address."
    if not _email_ok(trimmed):
        return "Enter a valid email address."
    return None


def validate_password(password: str) -> str | None:
    if not password:
        return "Enter a password."
    if len(password) < 8:
        return "Use at least 8 characters."
    if len(password) > 72:
        return "Use at most 72 characters."
    return None


def validate_sign_up(name: str, email: str, password: str) -> dict[str, str]:
    errors: dict[str, str] = {}
    name_error = validate_name(name)
    email_error = validate_email(email)
    password_error = validate_password(password)
    if name_error:
        errors["name"] = name_error
    if email_error:
        errors["email"] = email_error
    if password_error:
        errors["password"] = password_error
    return errors


def validate_sign_in(email: str, password: str) -> dict[str, str]:
    errors: dict[str, str] = {}
    email_error = validate_email(email)
    password_error = validate_password(password)
    if email_error:
        errors["email"] = email_error
    if password_error:
        errors["password"] = password_error
    return errors


def hash_password(password: str, *, rounds: int | None = None) -> str:
    count = password_rounds() if rounds is None else rounds
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, count)
    return "$".join(
        [
            "pbkdf2_sha256",
            str(count),
            base64.b64encode(salt).decode(),
            base64.b64encode(derived).decode(),
        ]
    )


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, rounds_text, salt_b64, hash_b64 = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        derived = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode(),
            base64.b64decode(salt_b64),
            int(rounds_text),
        )
        expected = base64.b64decode(hash_b64)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(derived, expected)


def digest(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def public_account(doc: dict[str, Any]) -> dict[str, Any]:
    allowance = int(doc["token_allowance"])
    used = int(doc["tokens_used"])
    return {
        "id": doc["_id"],
        "name": doc["name"],
        "email": doc["email"],
        "plan": doc["plan"],
        "token_allowance": allowance,
        "tokens_used": used,
        "tokens_remaining": allowance - used,
    }


def register(
    db, name: str, email: str, password: str, now: datetime | None = None
) -> dict[str, Any]:
    errors = validate_sign_up(name, email, password)
    if errors:
        raise AccountError(422, {"errors": errors})
    moment = now or clock()
    address = normalize_email(email)
    if db.accounts.find_one({"email": address}):
        raise AccountError(409, "A workspace already uses that email.")
    account = {
        "_id": "acct_" + uuid.uuid4().hex,
        "email": address,
        "name": name.strip(),
        "password_hash": hash_password(password),
        "plan": DEFAULT_PLAN,
        "token_allowance": PLANS[DEFAULT_PLAN],
        "tokens_used": 0,
        "created_at": moment,
    }
    try:
        db.accounts.insert_one(account)
    except Exception as exc:
        if exc.__class__.__name__ == "DuplicateKeyError":
            raise AccountError(409, "A workspace already uses that email.") from exc
        raise
    raw, expires = _issue_session(db, account["_id"], moment)
    return {"account": account, "access_token": raw, "expires_at": expires}


def authenticate(db, email: str, password: str, now: datetime | None = None) -> dict[str, Any]:
    errors = validate_sign_in(email, password)
    if errors:
        raise AccountError(422, {"errors": errors})
    account = db.accounts.find_one({"email": normalize_email(email)})
    stored = account["password_hash"] if account else _dummy_password_hash()
    password_matches = verify_password(password, stored)
    if account is None or not password_matches:
        raise AccountError(401, "No workspace matches that email.")
    raw, expires = _issue_session(db, account["_id"], now or clock())
    return {"account": account, "access_token": raw, "expires_at": expires}


def prepare_reset(
    db, email: str, now: datetime | None = None, *, expose: bool = False
) -> str | None:
    error = validate_email(email)
    if error:
        raise AccountError(422, {"errors": {"email": error}})
    account = db.accounts.find_one({"email": normalize_email(email)})
    if account is None:
        return None
    moment = now or clock()
    raw = "epr_" + secrets.token_urlsafe(32)
    db.password_resets.insert_one(
        {
            "_id": digest(raw),
            "account_id": account["_id"],
            "created_at": moment,
            "expires_at": moment + RESET_TTL,
        }
    )
    return raw if expose else None


def reset_password(db, token: str, password: str, now: datetime | None = None) -> dict[str, Any]:
    error = validate_password(password)
    if error:
        raise AccountError(422, {"errors": {"password": error}})
    if not token:
        raise AccountError(400, "That reset link is not valid.")
    moment = now or clock()
    found = db.password_resets.find_one_and_delete(
        {"_id": digest(token), "expires_at": {"$gt": moment}}
    )
    if found is None:
        raise AccountError(400, "That reset link is not valid.")
    db.accounts.update_one(
        {"_id": found["account_id"]},
        {"$set": {"password_hash": hash_password(password)}},
    )
    db.sessions.delete_many({"account_id": found["account_id"]})
    account = db.accounts.find_one({"_id": found["account_id"]})
    raw, expires = _issue_session(db, found["account_id"], moment)
    return {"account": account, "access_token": raw, "expires_at": expires}


def authorize(db, header: str | None, now: datetime | None = None) -> dict[str, Any]:
    raw = _bearer(header)
    if raw is None:
        raise AccountError(401, "Sign in to start a hosted run.")
    moment = now or clock()
    session = db.sessions.find_one({"_id": digest(raw), "expires_at": {"$gt": moment}})
    if session is None:
        raise AccountError(401, "Sign in to start a hosted run.")
    account = db.accounts.find_one({"_id": session["account_id"]})
    if account is None:
        raise AccountError(401, "Sign in to start a hosted run.")
    return account


def revoke(db, header: str | None) -> None:
    raw = _bearer(header)
    if raw is not None:
        db.sessions.delete_one({"_id": digest(raw)})


def charge_run(
    db,
    account: dict[str, Any],
    run_id: str,
    limit: int,
    seed: str = "",
    now: datetime | None = None,
) -> int:
    cost = run_cost(limit)
    updated = db.accounts.find_one_and_update(
        {
            "_id": account["_id"],
            "tokens_used": {"$lte": int(account["token_allowance"]) - cost},
        },
        {"$inc": {"tokens_used": cost}},
        return_document=ReturnDocument.AFTER,
    )
    if updated is None:
        fresh = db.accounts.find_one({"_id": account["_id"]}) or account
        remaining = int(fresh["token_allowance"]) - int(fresh["tokens_used"])
        raise AccountError(
            402,
            (
                f"This run needs {cost:,} hosted tokens. "
                f"{remaining:,} remain on the {fresh['plan']} pool."
            ),
        )
    try:
        db.usage.insert_one(
            {
                "_id": run_id,
                "account_id": account["_id"],
                "tokens": cost,
                "limit": limit,
                "seed": seed,
                "created_at": now or clock(),
            }
        )
    except Exception:
        refund_run(db, account["_id"], run_id, cost)
        raise
    return cost


def refund_run(db, account_id: str, run_id: str, cost: int | None = None) -> None:
    usage = db.usage.find_one({"_id": run_id})
    amount = cost if cost is not None else int((usage or {}).get("tokens") or 0)
    if amount:
        db.accounts.update_one({"_id": account_id}, {"$inc": {"tokens_used": -amount}})
    db.usage.delete_one({"_id": run_id})


def _issue_session(db, account_id: str, now: datetime) -> tuple[str, datetime]:
    raw = "ep_" + secrets.token_urlsafe(32)
    expires = now + ACCESS_TTL
    db.sessions.insert_one(
        {
            "_id": digest(raw),
            "account_id": account_id,
            "created_at": now,
            "expires_at": expires,
        }
    )
    return raw, expires


def _bearer(header: str | None) -> str | None:
    if not header:
        return None
    scheme, _, raw = header.partition(" ")
    if scheme.lower() != "bearer" or not raw.strip():
        return None
    return raw.strip()


def _dummy_password_hash() -> str:
    rounds = password_rounds()
    cached = _dummy_hashes.get(rounds)
    if cached is None:
        cached = hash_password("dummy-password", rounds=rounds)
        _dummy_hashes[rounds] = cached
    return cached


def _name_ok(trimmed: str) -> bool:
    if len(trimmed) < 2 or len(trimmed) > 80:
        return False
    if not trimmed[0].isalpha():
        return False
    for char in trimmed:
        if char.isalpha() or char in " .'-":
            continue
        if unicodedata.category(char).startswith("M"):
            continue
        return False
    return True


def _email_ok(trimmed: str) -> bool:
    if any(char.isspace() for char in trimmed):
        return False
    local, separator, domain = trimmed.partition("@")
    if not separator or not local or not domain or "@" in domain:
        return False
    name, dot, suffix = domain.partition(".")
    return bool(name and dot and suffix)
