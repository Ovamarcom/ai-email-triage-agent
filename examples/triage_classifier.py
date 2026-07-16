"""LLM email triage classifier — strict JSON output, retry on malformed.

Standalone demonstration of the classifier stage: build a triage prompt, call
the Anthropic API (Claude Haiku), and parse the response against a fixed schema,
retrying once on malformed output before falling back to a safe default.

Running against the real API requires `ANTHROPIC_API_KEY` in the environment and
the `anthropic` package installed. Without them, this file still runs: the demo
swaps in a FAKE model that returns a malformed response first and a valid one
second, so you can see the parse/retry/fallback logic exercised end-to-end.

Model: claude-haiku-4-5 (small, fast — the right tier for high-volume triage).

Run:  python3 triage_classifier.py
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass

ALLOWED = {"urgent", "action", "informational", "automated", "spam"}
MODEL = "claude-haiku-4-5"


@dataclass
class Email:
    from_name: str
    subject: str
    body: str


def build_prompt(email: Email) -> str:
    body_excerpt = email.body[:1500]
    return (
        "You are an email triage classifier. Classify exactly one email into one "
        "of the allowed categories. Respond with a SINGLE JSON object and nothing "
        "else — no prose, no markdown fences.\n"
        f"Allowed categories: {', '.join(sorted(ALLOWED))}.\n"
        'Schema: {"category": <allowed>, "urgency": <int 0-3>, '
        '"summary": <sentence <=140 chars>, "reason": <short>}\n\n'
        f"From: {email.from_name}\nSubject: {email.subject}\n"
        f"Body (truncated):\n{body_excerpt}\n"
    )


def parse_and_validate(raw: str) -> dict | None:
    """Parse model output as JSON and validate against the schema.

    Returns the validated dict, or None if malformed/invalid.
    """
    try:
        obj = json.loads(raw.strip())
    except (json.JSONDecodeError, AttributeError):
        return None
    if not isinstance(obj, dict):
        return None
    cat = obj.get("category")
    urg = obj.get("urgency")
    if cat not in ALLOWED:
        return None
    if not isinstance(urg, int) or not (0 <= urg <= 3):
        return None
    if not isinstance(obj.get("summary"), str):
        return None
    return {
        "category": cat,
        "urgency": urg,
        "summary": obj["summary"][:140],
        "reason": str(obj.get("reason", "")),
    }


def safe_fallback(email: Email) -> dict:
    """Never suppress on failure — over-notify instead of dropping mail."""
    return {
        "category": "informational",
        "urgency": 0,
        "summary": email.subject[:140] or "(no subject)",
        "reason": "classifier fallback",
    }


def classify(email: Email, call_model) -> dict:
    """Classify with one retry, then a safe fallback. `call_model(prompt)->str`."""
    prompt = build_prompt(email)
    for attempt in (1, 2):
        raw = call_model(prompt)
        result = parse_and_validate(raw)
        if result is not None:
            result["_attempts"] = attempt
            return result
        # Tighten and retry once.
        prompt = ("Your previous response was not valid JSON matching the schema. "
                  "Respond with ONLY the JSON object.\n\n" + prompt)
    return safe_fallback(email)


def anthropic_call_model(prompt: str) -> str:  # pragma: no cover - needs key + SDK
    """Real API call. Requires ANTHROPIC_API_KEY and the `anthropic` package."""
    import anthropic  # imported lazily so the demo runs without it

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    resp = client.messages.create(
        model=MODEL,
        max_tokens=300,
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(block.text for block in resp.content if block.type == "text")


def demo() -> None:
    print("triage_classifier demo")
    have_key = bool(os.environ.get("ANTHROPIC_API_KEY"))
    print(f"  ANTHROPIC_API_KEY present: {have_key} "
          f"({'real API path available' if have_key else 'using fake model for demo'})")

    email = Email(
        from_name="Monitoring",
        subject="ALERT: disk 95% on prod-db",
        body="The primary database volume crossed 95% utilization at 03:12 UTC.",
    )

    # Fake model: first call returns garbage, second returns valid JSON.
    calls = {"n": 0}

    def fake_model(_prompt: str) -> str:
        calls["n"] += 1
        if calls["n"] == 1:
            return "Sure! Here's the classification: it's urgent."  # malformed
        return json.dumps({
            "category": "urgent", "urgency": 3,
            "summary": "Prod DB disk at 95% — needs attention now.",
            "reason": "capacity threshold breached on primary volume",
        })

    result = classify(email, fake_model)
    print("  result:", json.dumps(result, indent=2))

    assert result["category"] == "urgent"
    assert result["_attempts"] == 2  # succeeded on the retry
    assert calls["n"] == 2

    # A model that never returns valid JSON must hit the safe fallback.
    always_bad = classify(email, lambda _p: "nope, not json")
    assert always_bad["category"] == "informational"
    assert always_bad["reason"] == "classifier fallback"

    # Out-of-enum category is rejected by the validator.
    assert parse_and_validate('{"category":"critical","urgency":1,"summary":"x"}') is None
    print("all asserts passed.")


if __name__ == "__main__":
    demo()
