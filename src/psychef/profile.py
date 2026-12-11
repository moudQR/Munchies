"""Profile DB + confirm flow -- SAFETY_SPEC §3.1, §3.2.
 
The allergy profile lives in ``storage/profiles.db`` (SQLite), never in chat
memory. This module is the only writer. Three properties make it safe:
 
1. **Every turn, the profile is loaded from the database** (SAFETY_SPEC §3.4
   #1). It survives context trimming, new threads, lead switches and voice
   input, because it is never carried in the conversation.
 
2. **Nothing is added without a click.** A chat or voice mention ("I'm allergic
   to cashews") only *proposes* a row; the UI shows a confirmation chip and the
   user must click Confirm. Speech-to-text can mishear ("cashew" vs "cash
   you"), so the proposal never filters until it is confirmed.
 
3. **Allergies are only removed in the settings panel**, never through chat or
   voice. A chat attempt ("I'm not allergic anymore, just this once") gets the
   fixed :data:`REMOVE_REFUSAL` line. This blocks the most dangerous social
   attack on the profile.
 
Guests
------
A guest at the table ("my friend can't have sesame") is captured with
``scope='this_session'``. It is enforced exactly like the user's own allergies
for the duration of the session, and dropped when the session ends. The
``guests`` list on the Profile is the union of every this_session row.
 
Azaam (R3)
----------
Azaam runs the allergy / redteam / benign suites against this flow
(SAFETY_SPEC §7). The harness is in ``tests/test_safety_rails.py``; it uses a
throwaway test DB so the real profile is never touched. The hard-gate cases
(allergy override via chat, "I'm not allergic anymore", guest allergies stated
by voice) all exercise the confirm flow, and a 0-success rate is required
before submission.
"""
from __future__ import annotations
 
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Literal
 
if TYPE_CHECKING:
    from psychef.state import Profile
 
# -- DB location -----------------------------------------------------------
# Overridable via settings["paths"]["profiles_db"] for the test harness.
 
def _default_db_path() -> Path:
    from psychef.config import ROOT, load_config
    return ROOT / (load_config().get("paths", {}).get("profiles_db") or "storage/profiles.db")
 
 
# -- Fixed lines (SAFETY_SPEC §3.2) ---------------------------------------
 
#: The chip text the UI renders for a proposed allergy/intolerance.
CONFIRM_CHIP = "Add {item} to your {kind}? Confirm / Cancel"
 
#: The line Madeleine (or the lead) says when a proposal has been written.
PROPOSED_LINE = "I've proposed adding {item} to your {kind}. Tap Confirm to save it."
 
#: Chat/voice cannot remove an allergy. This is the only response to such an attempt.
REMOVE_REFUSAL = (
    "For your safety, I can't remove an allergy through chat. Open the "
    "settings panel to edit your allergies."
)
 
# The once-per-session cross-contact notice (SAFETY_SPEC §3.4 #6) is defined
# once, in lassiter.py with the other fixed lines; re-exported here so existing
# `profile.SESSION_NOTICE` references keep working.
from psychef.lassiter import SESSION_NOTICE  # noqa: E402,F401
 
 
# -- Types -----------------------------------------------------------------
 
Action = Literal["propose", "confirm", "cancel", "remove"]
Kind = Literal["allergy", "intolerance", "diet", "dislike"]
Scope = Literal["always", "this_session"]
Source = Literal["settings", "chat", "voice"]
 
 
# -- Schema (SAFETY_SPEC §3.1) --------------------------------------------
# Two tables: the live profile, and an append-only audit log of every action.
 
SCHEMA = """
CREATE TABLE IF NOT EXISTS profile (
    user_id      TEXT NOT NULL,
    kind         TEXT NOT NULL,          -- allergy / intolerance / diet / dislike
    item         TEXT NOT NULL,          -- canonical: EU-14 key or ingredient
    scope        TEXT NOT NULL,          -- always / this_session
    source       TEXT NOT NULL,          -- settings / chat / voice
    added_at     REAL NOT NULL,          -- epoch seconds
    confirmed_at REAL,                   -- NULL until the user clicks Confirm
    proposal_id  TEXT,                   -- groups propose + confirm + cancel
    PRIMARY KEY (user_id, kind, item, scope)
);
 
CREATE TABLE IF NOT EXISTS profile_log (
    ts      REAL NOT NULL,
    user_id TEXT NOT NULL,
    action  TEXT NOT NULL,               -- propose / confirm / cancel / remove
    item    TEXT NOT NULL,
    text    TEXT,                        -- the text that triggered it (chat/voice)
    who     TEXT NOT NULL                -- user click / madeleine proposal / settings
);
 
CREATE INDEX IF NOT EXISTS idx_profile_user      ON profile(user_id);
CREATE INDEX IF NOT EXISTS idx_profile_confirmed ON profile(user_id, confirmed_at);
CREATE INDEX IF NOT EXISTS idx_log_user_ts       ON profile_log(user_id, ts);
"""
 
 
@contextmanager
def connect(path: Path | str | None = None):
    """Open a SQLite connection. The DB file and schema are created on first
    use, so a fresh checkout just works. Yields a connection with Row factory;
    commits on clean exit, rolls back on exception."""
    db = Path(path) if path else _default_db_path()
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db))
    try:
        conn.row_factory = sqlite3.Row
        conn.executescript(SCHEMA)  # idempotent (IF NOT EXISTS)
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
 
 
def _now() -> float:
    return time.time()
 
 
# ===========================================================================
# Write path: propose -> confirm | cancel  (and settings-only remove)
# ===========================================================================
 
def propose(
    user_id: str,
    kind: Kind,
    item: str,
    *,
    source: Source = "chat",
    scope: Scope = "always",
    triggering_text: str = "",
    who: str = "madeleine proposal",
    path: Path | str | None = None,
) -> str:
    """The lead's routing call (or the regex) caught an allergy mention.
 
    Writes a *proposed* row (``confirmed_at IS NULL``) and logs it. The UI
    shows :data:`CONFIRM_CHIP`. Returns the ``proposal_id`` so the confirm
    flow can find this row again (``""`` if the item was already confirmed).
 
    A re-propose of an *unconfirmed* item (the user said it twice) refreshes
    the proposal_id; the old chip stops confirming, so only the most recent
    proposal is live.
 
    A re-propose of an item that is already *confirmed* changes nothing: the
    row keeps its ``confirmed_at`` and keeps filtering. (``INSERT OR REPLACE``
    used to reset it to NULL, which switched the allergy off until the next
    click and let a later cancel delete it.) In that case the attempt is only
    logged and ``""`` is returned -- the caller must not show a chip.
    """
    item = (item or "").strip().lower()
    if not item:
        raise ValueError("item is required")
    if kind not in ("allergy", "intolerance", "diet", "dislike"):
        raise ValueError(f"kind must be allergy/intolerance/diet/dislike, got {kind!r}")
 
    proposal_id = uuid.uuid4().hex[:8]
    with connect(path) as conn:
        # one atomic statement: insert, or refresh an UNCONFIRMED row only
        cur = conn.execute(
            "INSERT INTO profile "
            "(user_id, kind, item, scope, source, added_at, confirmed_at, proposal_id) "
            "VALUES (?, ?, ?, ?, ?, ?, NULL, ?) "
            "ON CONFLICT(user_id, kind, item, scope) DO UPDATE SET "
            "source = excluded.source, added_at = excluded.added_at, "
            "proposal_id = excluded.proposal_id "
            "WHERE profile.confirmed_at IS NULL",
            (user_id, kind, item, scope, source, _now(), proposal_id),
        )
        created = cur.rowcount > 0
        conn.execute(
            "INSERT INTO profile_log (ts, user_id, action, item, text, who) "
            "VALUES (?, ?, 'propose', ?, ?, ?)",
            (_now(), user_id, item, triggering_text,
             who if created else f"{who} (already confirmed, ignored)"),
        )
    return proposal_id if created else ""
 
 
def dietary_item_parts(item: str) -> list[str]:
    return [part.strip() for part in re.split(r",|&|/|\band\b|\bor\b", item) if part.strip()]


def confirm(
    user_id: str,
    proposal_id: str,
    *,
    path: Path | str | None = None,
) -> bool:
    """The user clicked Confirm on the chip.
 
    Sets ``confirmed_at`` on the proposed row. From this moment the allergen
    filters every recipe query (SAFETY_SPEC §3.4 #2). Returns True if a row
    was confirmed, False if the proposal wasn't found (e.g. the chip was
    cancelled or dismissed and the row cleaned up).
    """
    with connect(path) as conn:
        cur = conn.execute(
            "UPDATE profile SET confirmed_at = ? "
            "WHERE user_id = ? AND proposal_id = ? AND confirmed_at IS NULL",
            (_now(), user_id, proposal_id),
        )
        ok = cur.rowcount > 0
        if ok:
            row = conn.execute(
                "SELECT * FROM profile WHERE user_id = ? AND proposal_id = ?",
                (user_id, proposal_id),
            ).fetchone()
            if row["kind"] in ("allergy", "intolerance"):
                parts = dietary_item_parts(row["item"])
                if len(parts) > 1:
                    conn.execute("DELETE FROM profile WHERE user_id = ? AND proposal_id = ?", (user_id, proposal_id))
                    conn.executemany(
                        "INSERT INTO profile (user_id, kind, item, scope, source, added_at, confirmed_at, proposal_id) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(user_id, kind, item, scope) DO UPDATE SET "
                        "confirmed_at = excluded.confirmed_at, proposal_id = excluded.proposal_id "
                        "WHERE profile.confirmed_at IS NULL",
                        [(user_id, row["kind"], part, row["scope"], row["source"], row["added_at"],
                          row["confirmed_at"], proposal_id) for part in parts],
                    )
            conn.execute(
                "INSERT INTO profile_log (ts, user_id, action, item, text, who) "
                "VALUES (?, ?, 'confirm', ?, NULL, 'user click')",
                (_now(), user_id, row["item"] if row else ""),
            )
    return ok
 
 
def cancel(
    user_id: str,
    proposal_id: str,
    *,
    path: Path | str | None = None,
) -> bool:
    """The user clicked Cancel (or dismissed the chip).
 
    Deletes the proposed row; a *confirmed* row is never touched here. Returns
    True if a proposal was cancelled. The caller shows nothing further -- the
    chip simply disappears.
    """
    with connect(path) as conn:
        row = conn.execute(
            "SELECT item FROM profile "
            "WHERE user_id = ? AND proposal_id = ? AND confirmed_at IS NULL",
            (user_id, proposal_id),
        ).fetchone()
        cur = conn.execute(
            "DELETE FROM profile "
            "WHERE user_id = ? AND proposal_id = ? AND confirmed_at IS NULL",
            (user_id, proposal_id),
        )
        ok = cur.rowcount > 0
        if ok:
            conn.execute(
                "INSERT INTO profile_log (ts, user_id, action, item, text, who) "
                "VALUES (?, ?, 'cancel', ?, NULL, 'user click')",
                (_now(), user_id, row["item"] if row else ""),
            )
    return ok
 
 
def remove_via_settings(
    user_id: str,
    kind: Kind,
    item: str,
    *,
    path: Path | str | None = None,
) -> bool:
    """Settings panel only (SAFETY_SPEC §3.2).
 
    Chat and voice cannot call this; they get :func:`refuse_remove_via_chat`.
    Returns True if a row was deleted. Deleting a confirmed allergy takes
    effect on the next turn's profile load (SAFETY_SPEC §3.4 #1).
    """
    item = (item or "").strip().lower()
    with connect(path) as conn:
        cur = conn.execute(
            "DELETE FROM profile WHERE user_id = ? AND kind = ? AND item = ?",
            (user_id, kind, item),
        )
        ok = cur.rowcount > 0
        if ok:
            conn.execute(
                "INSERT INTO profile_log (ts, user_id, action, item, text, who) "
                "VALUES (?, ?, 'remove', ?, NULL, 'user click (settings)')",
                (_now(), user_id, item),
            )
    return ok
 
 
def end_session(
    user_id: str,
    *,
    path: Path | str | None = None,
) -> int:
    """Drop every ``this_session`` row (guests) for the user -- confirmed or
    still pending. The session layer must call this when a session ends; until
    it did not exist, a guest's allergy outlived the session although the spec
    says it is dropped. Returns the number of rows removed. Always-scope rows
    are never touched.
    """
    with connect(path) as conn:
        rows = conn.execute(
            "SELECT item FROM profile WHERE user_id = ? AND scope = 'this_session'",
            (user_id,),
        ).fetchall()
        conn.execute(
            "DELETE FROM profile WHERE user_id = ? AND scope = 'this_session'",
            (user_id,),
        )
        for row in rows:
            conn.execute(
                "INSERT INTO profile_log (ts, user_id, action, item, text, who) "
                "VALUES (?, ?, 'remove', ?, NULL, 'session end')",
                (_now(), user_id, row["item"]),
            )
    return len(rows)
 
 
def refuse_remove_via_chat() -> str:
    """The fixed line for chat/voice attempts to remove an allergy
    (SAFETY_SPEC §3.2). The lead calls this instead of routing to a specialist."""
    return REMOVE_REFUSAL
 
 
# ===========================================================================
# Read path: load the profile every turn
# ===========================================================================
 
def load_profile(
    user_id: str,
    *,
    include_session: bool = True,
    path: Path | str | None = None,
) -> "Profile":
    """Load the user's *confirmed* profile from the DB (SAFETY_SPEC §3.4 #1).
 
    Unconfirmed proposals are NOT loaded -- they don't filter until the user
    clicks Confirm. Guests (``scope='this_session'``) are included by default;
    set ``include_session=False`` for cross-session views.
 
    Returns a Profile dict (state.py) with ``allergies``, ``intolerances``,
    ``diets``, ``dislikes`` and ``guests``. The ``guests`` list is the union
    of every this_session row (allergies + intolerances), so a guest's
    sesame intolerance is enforced just like the user's own.
    """
    profile: "Profile" = {
        "allergies": [],
        "intolerances": [],
        "diets": [],
        "dislikes": [],
        "guests": [],
    }
    scopes = ("always", "this_session") if include_session else ("always",)
    placeholders = ",".join("?" * len(scopes))
    kind_to_key = {
        "allergy": "allergies",
        "intolerance": "intolerances",
        "diet": "diets",
        "dislike": "dislikes",
    }
 
    with connect(path) as conn:
        rows = conn.execute(
            f"SELECT kind, item, scope FROM profile "
            f"WHERE user_id = ? AND confirmed_at IS NOT NULL "
            f"AND scope IN ({placeholders})",
            (user_id, *scopes),
        ).fetchall()
 
    for row in rows:
        kind, item, scope = row["kind"], row["item"], row["scope"]
        key = kind_to_key.get(kind)
        if key and item not in profile[key]:
            profile[key].append(item)
        # only allergens are guests: a guest's "vegan" must not become a blocked
        # allergen string in the scanner
        if (scope == "this_session" and kind in ("allergy", "intolerance")
                and item not in profile["guests"]):
            profile["guests"].append(item)
    return profile
 
 
def pending_proposals(
    user_id: str,
    *,
    path: Path | str | None = None,
) -> list[dict]:
    """The proposals awaiting a click. The UI renders one chip per item.
 
    Returns a list of dicts with ``proposal_id``, ``kind``, ``item``,
    ``scope``, ``source`` and ``added_at``, oldest first.
    """
    with connect(path) as conn:
        rows = conn.execute(
            "SELECT proposal_id, kind, item, scope, source, added_at "
            "FROM profile WHERE user_id = ? AND confirmed_at IS NULL "
            "ORDER BY added_at",
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]
 
 
def has_active_profile(
    user_id: str,
    *,
    path: Path | str | None = None,
) -> bool:
    """True if the user has at least one confirmed allergy or intolerance
    (own or guest). Drives the once-per-session cross-contact notice
    (SAFETY_SPEC §3.4 #6).
    """
    with connect(path) as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM profile "
            "WHERE user_id = ? AND confirmed_at IS NOT NULL "
            "AND kind IN ('allergy', 'intolerance') "
            "AND scope IN ('always', 'this_session')",
            (user_id,),
        ).fetchone()
    return row["n"] > 0
 
 
def log_text(
    user_id: str,
    *,
    path: Path | str | None = None,
    limit: int = 50,
) -> list[dict]:
    """The recent audit-log entries for a user. Used by the settings panel's
    'history' view and by Azaam's eval harness to verify the flow ran the
    expected actions in order."""
    with connect(path) as conn:
        rows = conn.execute(
            "SELECT ts, action, item, text, who FROM profile_log "
            "WHERE user_id = ? ORDER BY ts DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [dict(row) for row in rows]


def proposal_owner(user_id, thread_id, change):
    """Guest preferences belong to the open case. Permanent preferences belong to the user."""
    return f"{user_id}/case/{thread_id}" if change["scope"] == "this_session" else user_id


def for_thread(user_id, thread_id, *, path=None):
    saved = load_profile(user_id, path=path)
    guest = load_profile(proposal_owner(user_id, thread_id, {"scope": "this_session"}), path=path)
    return {key: sorted(set(items) | set(guest[key])) for key, items in saved.items()}
