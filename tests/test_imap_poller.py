"""Unit tests for the IMAP poller's dedup store and its polling step."""
from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples"))

import imap_poller as poller  # noqa: E402


def _msg(message_id, subject="s"):
    return {"message_id": message_id, "subject": subject, "from": "f"}


def test_seen_store_marks_and_reports():
    store = poller.SeenStore()
    assert store.is_new("<a@x>")
    store.mark("<a@x>")
    assert not store.is_new("<a@x>")


def test_poll_once_returns_every_new_message_in_order():
    store = poller.SeenStore()
    fresh = poller.poll_once(lambda: [_msg("<a@x>"), _msg("<b@x>")], store)
    assert [m["message_id"] for m in fresh] == ["<a@x>", "<b@x>"]


def test_poll_once_skips_messages_without_a_message_id():
    store = poller.SeenStore()
    fresh = poller.poll_once(lambda: [_msg(None), _msg("")], store)
    assert fresh == []


def test_poll_once_filters_repeats_across_polls():
    store = poller.SeenStore()
    first = poller.poll_once(lambda: [_msg("<a@x>"), _msg("<b@x>")], store)
    second = poller.poll_once(
        lambda: [_msg("<b@x>"), _msg("<c@x>")], store
    )
    assert [m["message_id"] for m in first] == ["<a@x>", "<b@x>"]
    assert [m["message_id"] for m in second] == ["<c@x>"]


def test_poll_once_marks_before_returning_so_a_second_call_is_empty():
    store = poller.SeenStore()
    poller.poll_once(lambda: [_msg("<a@x>")], store)
    assert poller.poll_once(lambda: [_msg("<a@x>")], store) == []


def test_imap_config_defaults_are_placeholders(monkeypatch):
    for key in ("IMAP_HOST", "IMAP_PORT", "IMAP_USER", "IMAP_PASSWORD", "IMAP_MAILBOX"):
        monkeypatch.delenv(key, raising=False)
    cfg = poller.imap_config()
    assert cfg["host"] == "imap.example.invalid"
    assert cfg["port"] == 993
    assert cfg["password"] == ""


def test_imap_config_reads_environment(monkeypatch):
    monkeypatch.setenv("IMAP_HOST", "imap.example.org")
    monkeypatch.setenv("IMAP_PORT", "1993")
    monkeypatch.setenv("IMAP_USER", "agent@example.org")
    cfg = poller.imap_config()
    assert cfg["host"] == "imap.example.org"
    assert cfg["port"] == 1993
    assert cfg["user"] == "agent@example.org"


def test_poll_interval_defaults_to_sixty_seconds(monkeypatch):
    monkeypatch.delenv("POLL_INTERVAL_SECONDS", raising=False)
    assert poller.poll_interval_seconds() == 60


def test_poll_interval_reads_the_environment(monkeypatch):
    # .env.example documents POLL_INTERVAL_SECONDS; the example must honour it.
    monkeypatch.setenv("POLL_INTERVAL_SECONDS", "15")
    assert poller.poll_interval_seconds() == 15


def test_poll_interval_rejects_a_non_numeric_value(monkeypatch):
    monkeypatch.setenv("POLL_INTERVAL_SECONDS", "soon")
    with pytest.raises(ValueError):
        poller.poll_interval_seconds()
