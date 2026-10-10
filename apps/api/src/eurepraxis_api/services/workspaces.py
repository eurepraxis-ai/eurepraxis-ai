"""Workspaces: who pays, who spends, and who may see a run.

An account used to be both a person and a pool. That worked while every
workspace had exactly one member and nothing else was possible, but it conflates
two things that diverge the moment a second person joins: a session identifies a
person, while a run is charged to a pool and read by everyone sharing it.

So the account stays the person — email, password, sessions — and a workspace
owns the plan, the allowance and the runs. Every account keeps a personal
workspace, created on sign-up or by migration, so nothing has to be chosen
before anything can be done.

Roles are deliberately two. An owner can bill, invite and remove; a member can
spend the pool and read the runs. A third role would need a reason, and billing
is the only power worth separating.
"""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from pymongo import ReturnDocument

from eurepraxis_api.services.accounts import DEFAULT_PLAN, PLANS, AccountError, digest

OWNER = "owner"
MEMBER = "member"
ROLES = (OWNER, MEMBER)

INVITE_TTL = timedelta(days=14)


def clock() -> datetime:
    return datetime.now(UTC)


def ensure_indexes(db) -> None:
    db.workspaces.create_index([("owner_id", 1)])
    db.memberships.create_index([("account_id", 1)])
    db.memberships.create_index([("workspace_id", 1), ("account_id", 1)], unique=True)
    db.invites.create_index([("workspace_id", 1)])
    db.invites.create_index([("expires_at", 1)], name="expires_at_ttl", expireAfterSeconds=0)


def public(workspace: dict[str, Any], role: str | None = None) -> dict[str, Any]:
    allowance = int(workspace.get("token_allowance", 0))
    used = int(workspace.get("tokens_used", 0))
    return {
        "id": workspace["_id"],
        "name": workspace["name"],
        "plan": workspace["plan"],
        "token_allowance": allowance,
        "tokens_used": used,
        "tokens_remaining": allowance - used,
        "personal": bool(workspace.get("personal")),
        "role": role,
        # What the billing webhook last said about the subscription. None when
        # nothing was ever bought, which is the normal state of a personal
        # workspace on the free tier.
        "subscription_status": workspace.get("subscription_status"),
        "next_billing_date": workspace.get("next_billing_date"),
        "past_due_ends_at": workspace.get("past_due_ends_at"),
        "cancels_at_period_end": bool(workspace.get("cancel_at_next_billing_date")),
        # Whether there is a subscription to manage at all, without exposing
        # the customer id itself: the portal is opened server-side.
        "manageable": bool(workspace.get("dodo_customer_id")),
    }


def create(
    db,
    account: dict[str, Any],
    name: str,
    *,
    personal: bool = False,
    plan: str | None = None,
) -> dict[str, Any]:
    """Open a workspace with the account as its owner."""
    label = (name or "").strip() or f"{account.get('name') or 'Personal'} workspace"
    chosen = plan or DEFAULT_PLAN

    workspace = {
        "_id": "ws_" + uuid.uuid4().hex,
        "name": label,
        "owner_id": account["_id"],
        "plan": chosen,
        "token_allowance": PLANS[chosen],
        "tokens_used": 0,
        "personal": personal,
        "created_at": clock(),
    }
    db.workspaces.insert_one(workspace)
    db.memberships.insert_one(
        {
            "workspace_id": workspace["_id"],
            "account_id": account["_id"],
            "role": OWNER,
            "joined_at": clock(),
        }
    )
    return workspace


def personal_for(db, account: dict[str, Any]) -> dict[str, Any]:
    """The account's own workspace, created if this is the first time asked.

    Migration happens here rather than in a script: an account created before
    workspaces existed gets one the first time it is used, carrying whatever
    plan and usage it already had so nothing is granted or lost.
    """
    found = db.workspaces.find_one({"owner_id": account["_id"], "personal": True})
    if found:
        return found

    workspace = create(
        db,
        account,
        f"{account.get('name') or 'Personal'} workspace",
        personal=True,
        plan=account.get("plan") or DEFAULT_PLAN,
    )
    # Carry the pool across rather than resetting it: the account was already
    # charged for what it has spent.
    db.workspaces.update_one(
        {"_id": workspace["_id"]},
        {
            "$set": {
                "token_allowance": int(account.get("token_allowance", PLANS[DEFAULT_PLAN])),
                "tokens_used": int(account.get("tokens_used", 0)),
            }
        },
    )
    return db.workspaces.find_one({"_id": workspace["_id"]})


def membership(db, workspace_id: str, account_id: str) -> dict[str, Any] | None:
    return db.memberships.find_one({"workspace_id": workspace_id, "account_id": account_id})


def for_account(db, account: dict[str, Any]) -> list[dict[str, Any]]:
    """Every workspace this account belongs to, personal one first."""
    personal_for(db, account)
    rows = list(db.memberships.find({"account_id": account["_id"]}))
    by_id = {
        w["_id"]: w for w in db.workspaces.find({"_id": {"$in": [r["workspace_id"] for r in rows]}})
    }

    found = [
        public(by_id[row["workspace_id"]], row["role"])
        for row in rows
        if row["workspace_id"] in by_id
    ]
    return sorted(found, key=lambda w: (not w["personal"], w["name"].lower()))


def resolve(db, account: dict[str, Any], workspace_id: str | None) -> dict[str, Any]:
    """The workspace a request acts in, checking the account belongs to it.

    A missing id means the personal workspace, so a caller that knows nothing
    about workspaces keeps working exactly as before.
    """
    if not workspace_id:
        return personal_for(db, account)

    workspace = db.workspaces.find_one({"_id": workspace_id})
    if workspace is None or membership(db, workspace_id, account["_id"]) is None:
        # The same answer whether it does not exist or is not theirs: telling
        # them apart would let anyone enumerate workspaces.
        raise AccountError(404, "No such workspace.")
    return workspace


def require_owner(db, workspace: dict[str, Any], account: dict[str, Any]) -> None:
    found = membership(db, workspace["_id"], account["_id"])
    if found is None or found["role"] != OWNER:
        raise AccountError(403, "Only the workspace owner can do that.")


def invite(db, workspace: dict[str, Any], account: dict[str, Any], email: str) -> str:
    """Invite someone by email. Returns the raw token, shown once."""
    require_owner(db, workspace, account)

    address = email.strip().lower()
    if not address:
        raise AccountError(422, {"errors": {"email": "Enter an email address."}})

    raw = "inv_" + secrets.token_urlsafe(32)
    db.invites.insert_one(
        {
            # Stored as a digest, like every other token here: the raw value
            # exists only in the response that issued it.
            "_id": digest(raw),
            "workspace_id": workspace["_id"],
            "email": address,
            "invited_by": account["_id"],
            "created_at": clock(),
            "expires_at": clock() + INVITE_TTL,
        }
    )
    return raw


def accept(db, account: dict[str, Any], token: str) -> dict[str, Any]:
    """Join the workspace an invite names."""
    found = db.invites.find_one_and_delete(
        {"_id": digest(token or ""), "expires_at": {"$gt": clock()}}
    )
    if found is None:
        raise AccountError(400, "That invitation is not valid.")

    # Bound to the address it was sent to, so a leaked link cannot be redeemed
    # by whoever happens to find it.
    if found["email"] != account["email"]:
        raise AccountError(403, "That invitation was sent to a different address.")

    workspace = db.workspaces.find_one({"_id": found["workspace_id"]})
    if workspace is None:
        raise AccountError(404, "That workspace no longer exists.")

    db.memberships.update_one(
        {"workspace_id": workspace["_id"], "account_id": account["_id"]},
        {"$setOnInsert": {"role": MEMBER, "joined_at": clock()}},
        upsert=True,
    )
    return workspace


def members(db, workspace: dict[str, Any]) -> list[dict[str, Any]]:
    rows = list(db.memberships.find({"workspace_id": workspace["_id"]}))
    people = {
        a["_id"]: a for a in db.accounts.find({"_id": {"$in": [r["account_id"] for r in rows]}})
    }
    return [
        {
            "account_id": row["account_id"],
            "name": people.get(row["account_id"], {}).get("name"),
            "email": people.get(row["account_id"], {}).get("email"),
            "role": row["role"],
        }
        for row in rows
        if row["account_id"] in people
    ]


def remove(db, workspace: dict[str, Any], account: dict[str, Any], account_id: str) -> None:
    require_owner(db, workspace, account)
    if account_id == workspace["owner_id"]:
        # Removing the owner would leave a pool nobody can bill or administer.
        raise AccountError(400, "The owner cannot be removed from the workspace.")
    db.memberships.delete_one({"workspace_id": workspace["_id"], "account_id": account_id})


def charge(
    db,
    workspace: dict[str, Any],
    run_id: str,
    cost: int,
    account_id: str,
    *,
    seed: str = "",
    limit: int = 0,
) -> int:
    """Debit the workspace pool for a run.

    The condition is part of the update rather than a read beforehand, so two
    members starting runs at once cannot both pass a check against the same
    remaining balance.

    The question and the paper limit are kept beside the debit because resume
    has nothing else to read them from: the child process is gone by then.
    """
    updated = db.workspaces.find_one_and_update(
        {
            "_id": workspace["_id"],
            "tokens_used": {"$lte": int(workspace["token_allowance"]) - cost},
        },
        {"$inc": {"tokens_used": cost}},
        return_document=ReturnDocument.AFTER,
    )
    if updated is None:
        fresh = db.workspaces.find_one({"_id": workspace["_id"]}) or workspace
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
                "workspace_id": workspace["_id"],
                # Kept so a shared pool can show who spent it.
                "account_id": account_id,
                "tokens": cost,
                "seed": seed,
                "limit": limit,
                "created_at": clock(),
            }
        )
    except Exception:
        refund(db, workspace["_id"], run_id, cost)
        raise
    return cost


def refund(db, workspace_id: str, run_id: str, cost: int | None = None) -> None:
    usage = db.usage.find_one({"_id": run_id})
    amount = cost if cost is not None else int((usage or {}).get("tokens") or 0)
    if amount:
        db.workspaces.update_one({"_id": workspace_id}, {"$inc": {"tokens_used": -amount}})
    db.usage.delete_one({"_id": run_id})
