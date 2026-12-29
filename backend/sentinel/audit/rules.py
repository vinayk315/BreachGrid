"""Hash chain for the audit log. Each hash covers the entry and the hash before it."""

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass

GENESIS = "0" * 64


@dataclass(frozen=True)
class Entry:
    seq: int
    at: str
    actor: str
    action: str
    subject: str
    detail: str
    prev_hash: str
    hash: str


def entry_hash(prev_hash: str, at: str, actor: str, action: str, subject: str, detail: str) -> str:
    # A JSON list keeps the fields apart, so moving text from one field to the next changes the hash.
    content = json.dumps([prev_hash, at, actor, action, subject, detail], ensure_ascii=True)
    return hashlib.sha256(content.encode()).hexdigest()


def first_broken(entries: Iterable[Entry]) -> int | None:
    """The seq of the first entry that does not match the chain, or None when it is intact."""
    previous = GENESIS
    for entry in entries:
        expected = entry_hash(previous, entry.at, entry.actor, entry.action, entry.subject, entry.detail)
        if entry.prev_hash != previous or entry.hash != expected:
            return entry.seq
        previous = entry.hash
    return None
