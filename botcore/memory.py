"""Persistent memory: SQLite chat history + long-term facts + server roster.

Two layers:
  * shared_history — one rolling window (last HISTORY_LIMIT messages) shared
    across all channels, mirrored to SQLite so it survives restarts.
  * facts          — a key/value store, always shown to the model and UPSERTed
    (a new value overwrites the old one).
"""

import collections
import logging
import sqlite3
from contextlib import closing

from . import config

log = logging.getLogger(config.LOGGER_NAME)

# Recent shared history kept in memory for speed; also mirrored to the DB.
# Each entry is {"role": ..., "content": ..., "author": ...}.
shared_history: collections.deque = collections.deque(maxlen=config.HISTORY_LIMIT)


# --- database ---------------------------------------------------------------
def _execute(sql: str, params: tuple = ()) -> list[tuple]:
    """Run one statement, commit it, and return any rows."""
    with closing(sqlite3.connect(config.DB_PATH)) as con, con:
        return con.execute(sql, params).fetchall()


def init_db() -> None:
    """Create the messages + facts tables (and migrate old DBs)."""
    _execute(
        "CREATE TABLE IF NOT EXISTS messages ("
        "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
        "  role TEXT NOT NULL,"
        "  content TEXT NOT NULL,"
        "  author TEXT,"
        "  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP"
        ")"
    )
    _execute(
        "CREATE TABLE IF NOT EXISTS facts ("
        "  key TEXT PRIMARY KEY,"
        "  value TEXT NOT NULL,"
        "  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP"
        ")"
    )
    if "author" not in [row[1] for row in _execute("PRAGMA table_info(messages)")]:
        _execute("ALTER TABLE messages ADD COLUMN author TEXT")


# --- chat history -----------------------------------------------------------
def save_message(role: str, content: str, author: str | None) -> None:
    _execute(
        "INSERT INTO messages (role, content, author) VALUES (?, ?, ?)",
        (role, content, author),
    )


def load_recent(limit: int) -> list[dict]:
    rows = _execute(
        "SELECT role, content, author FROM messages ORDER BY id DESC LIMIT ?", (limit,)
    )
    return [{"role": r, "content": c, "author": a} for r, c, a in reversed(rows)]


def load_history() -> None:
    """Warm the in-memory history from the DB at startup."""
    for msg in load_recent(config.HISTORY_LIMIT):
        shared_history.append(msg)


def remember_turn(user_text: str, author: str, reply: str) -> None:
    """Record one user+assistant exchange in memory and the DB."""
    shared_history.append({"role": "user", "content": user_text, "author": author})
    shared_history.append({"role": "assistant", "content": reply, "author": None})
    save_message("user", user_text, author)
    save_message("assistant", reply, None)


def format_for_model(entry: dict) -> dict:
    """Convert a stored entry to an OpenAI message, prefixing the speaker name."""
    author = entry.get("author")
    if author:
        return {"role": entry["role"], "content": f"{author}: {entry['content']}"}
    return {"role": entry["role"], "content": entry["content"]}


# --- facts ------------------------------------------------------------------
def set_fact(key: str, value: str) -> None:
    """Insert or overwrite a fact (upsert on key)."""
    _execute(
        "INSERT INTO facts (key, value, updated_at) VALUES (?, ?, CURRENT_TIMESTAMP) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = CURRENT_TIMESTAMP",
        (key, value),
    )


def delete_fact(key: str) -> None:
    _execute("DELETE FROM facts WHERE key = ?", (key,))


def all_facts() -> list[tuple[str, str]]:
    return _execute("SELECT key, value FROM facts ORDER BY key")


def facts_block() -> str:
    """A text block of all facts, injected into the system prompt every call."""
    facts = all_facts()
    if not facts:
        return ""
    lines = "\n".join(f"- {k}: {v}" for k, v in facts)
    return "\n\nKnown facts you remember (authoritative, always up to date):\n" + lines


def apply_and_strip_facts(reply: str) -> str:
    """Apply any [[REMEMBER]]/[[FORGET]] tags to the DB, then remove them."""
    for key, value in config.REMEMBER_RE.findall(reply):
        set_fact(key.strip(), value.strip())
        log.info("Remembered fact: %s = %s", key.strip(), value.strip())
    for key in config.FORGET_RE.findall(reply):
        delete_fact(key.strip())
        log.info("Forgot fact: %s", key.strip())
    reply = config.REMEMBER_RE.sub("", reply)
    reply = config.FORGET_RE.sub("", reply)
    return reply.strip()


def extract_speech(reply: str) -> tuple[str, str | None]:
    """Split out the [[SAY: <japanese>]] spoken version.

    Returns (visible_text, japanese_to_speak). The visible text keeps the user's
    language; the Japanese part (or None if the model didn't add one) is spoken.
    """
    # Take the LAST match: if reasoning leaks through, the prompt's own
    # "[[SAY: ...]]" example may appear inside it, so the real spoken line is
    # the one the model actually emits at the end, not the example above it.
    matches = list(config.SAY_RE.finditer(reply))
    say = matches[-1].group(1).strip() if matches else None
    visible = config.SAY_RE.sub("", reply).strip()
    return visible, say


# --- server roster (members + roles) ---------------------------------------
# Keywords that suggest a message needs the roster; only then do we attach it,
# to avoid wasting hundreds of tokens on unrelated questions.
_ROSTER_KEYWORDS = (
    "ใคร", "role", "บทบาท", "สมาชิก", "member", "admin", "แอดมิน", "mod",
    "mention", "เมนชั่น", "แท็ก", "tag", "เรียก", "ยศ", "who",
)


def needs_roster(user_text: str) -> bool:
    """Heuristic: does this message likely need the member/role list?"""
    if "<@" in user_text:  # already contains a mention
        return True
    lowered = user_text.lower()
    return any(k in lowered for k in _ROSTER_KEYWORDS)


def server_roster(guild) -> str:
    """Roles + members (with mention tags and each member's roles) for the model."""
    if not config.ENABLE_MEMBERS or guild is None:
        return ""
    all_roles = [r for r in guild.roles if r.name != "@everyone"]
    role_txt = ", ".join(f"{r.name} (<@&{r.id}>)" for r in all_roles) or "(none)"
    members = [m for m in guild.members if not m.bot]
    shown = members[:50]
    lines = []
    for m in shown:
        member_roles = [r.name for r in m.roles if r.name != "@everyone"]
        lines.append(f"- {m.display_name} (<@{m.id}>): {', '.join(member_roles) or 'no roles'}")
    member_txt = "\n".join(lines) or "(none)"
    more = f"\n...and {len(members) - len(shown)} more" if len(members) > len(shown) else ""
    return (
        f"\n\nThis server is '{guild.name}'. To mention/ping someone, output their "
        f"exact tag (e.g. <@123>).\n"
        f"All roles: {role_txt}\n"
        f"Members and their roles:\n{member_txt}{more}"
    )
