"""Minimal IMAP polling loop with dedup by Message-ID.

Standalone, stdlib-only demonstration of the polling + dedup pattern at the front
of an email triage agent. It uses Python's built-in `imaplib`, reads all config
from environment placeholders, and — so it runs anywhere — ships with a tiny
fake IMAP source used by the self-test.

The real agent would run `poll_loop()` against a live server; the demo runs the
dedup logic against fake messages so you can see the pattern without a mailbox.

Run:  python3 imap_poller.py
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass
class SeenStore:
    """Persistent-ish dedup set keyed by RFC 5322 Message-ID.

    In production this is backed by a small DB/file so restarts don't re-notify;
    here it is an in-memory set for the demo.
    """
    seen: set[str] = field(default_factory=set)

    def is_new(self, message_id: str) -> bool:
        return message_id not in self.seen

    def mark(self, message_id: str) -> None:
        self.seen.add(message_id)


def imap_config() -> dict:
    """Read connection config from environment placeholders (never hardcode)."""
    return {
        "host": os.environ.get("IMAP_HOST", "imap.example.invalid"),
        "port": int(os.environ.get("IMAP_PORT", "993")),
        "user": os.environ.get("IMAP_USER", "user@example.invalid"),
        "password": os.environ.get("IMAP_PASSWORD", ""),  # placeholder only
        "mailbox": os.environ.get("IMAP_MAILBOX", "INBOX"),
    }


def poll_interval_seconds() -> int:
    """Poll interval from POLL_INTERVAL_SECONDS (documented in .env.example)."""
    return int(os.environ.get("POLL_INTERVAL_SECONDS", "60"))


def poll_once(fetch_headers, store: SeenStore) -> list[dict]:
    """Return only the messages not seen before, marking them as seen.

    `fetch_headers` is a callable returning an iterable of {message_id, subject,
    from} dicts. Injecting it keeps this function testable without a real server.
    """
    fresh = []
    for msg in fetch_headers():
        mid = msg.get("message_id")
        if not mid:
            # No Message-ID is a red flag; skip rather than risk duplicate/loss loops.
            continue
        if store.is_new(mid):
            store.mark(mid)
            fresh.append(msg)
    return fresh


# --- A real poll loop would look like this (not run in the demo) -------------
def poll_loop(interval_seconds: int | None = None) -> None:  # pragma: no cover
    import imaplib
    import time
    from email.parser import BytesHeaderParser

    if interval_seconds is None:
        interval_seconds = poll_interval_seconds()
    cfg = imap_config()
    store = SeenStore()
    while True:
        with imaplib.IMAP4_SSL(cfg["host"], cfg["port"]) as m:
            m.login(cfg["user"], cfg["password"])
            m.select(cfg["mailbox"])
            _typ, data = m.search(None, "UNSEEN")
            def fetch_headers():
                for num in data[0].split():
                    _t, raw = m.fetch(num, "(BODY.PEEK[HEADER])")
                    hdr = BytesHeaderParser().parsebytes(raw[0][1])
                    yield {"message_id": hdr.get("Message-ID"),
                           "subject": hdr.get("Subject", ""),
                           "from": hdr.get("From", "")}
            for msg in poll_once(fetch_headers, store):
                print("NEW:", msg["subject"])  # -> hand off to triage classifier
        time.sleep(interval_seconds)


def demo() -> None:
    print("imap_poller demo (fake source, dedup by Message-ID)")
    store = SeenStore()

    # Fake inbox contents across two polls; the second poll repeats a message.
    poll_1 = [
        {"message_id": "<a@x>", "subject": "Invoice #12", "from": "billing"},
        {"message_id": "<b@x>", "subject": "Lunch?", "from": "friend"},
        {"message_id": None, "subject": "no id", "from": "weird"},  # skipped
    ]
    poll_2 = [
        {"message_id": "<b@x>", "subject": "Lunch?", "from": "friend"},  # dupe
        {"message_id": "<c@x>", "subject": "Server alert", "from": "monitor"},
    ]

    fresh_1 = poll_once(lambda: poll_1, store)
    fresh_2 = poll_once(lambda: poll_2, store)

    print("  poll 1 new:", [m["subject"] for m in fresh_1])
    print("  poll 2 new:", [m["subject"] for m in fresh_2])

    assert [m["message_id"] for m in fresh_1] == ["<a@x>", "<b@x>"]  # None skipped
    assert [m["message_id"] for m in fresh_2] == ["<c@x>"]           # dupe filtered
    print("all asserts passed.")


if __name__ == "__main__":
    demo()
