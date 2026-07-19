# Triage Prompt Design

How the classification prompt is structured so the LLM's output is **parseable,
bounded, and safe to act on**. The example prompt below is sanitized — no real
categories, senders, or routing rules from production.

## Goals

1. **Deterministic shape.** The model must return JSON matching a fixed schema,
   every time, so downstream code never guesses.
2. **Bounded choices.** Category is a closed enum — the model classifies, it does
   not invent labels.
3. **Graceful failure.** Malformed output is expected occasionally; the system
   retries once, then falls back to a safe default rather than crashing or
   silently dropping mail.
4. **Safe data handling.** Untrusted email sender input (from, subject, body) is
   wrapped in explicit delimiters so it cannot break the prompt structure or
   inject instructions.

## Categories (example enum)

| category | meaning | default action |
| --- | --- | --- |
| `urgent` | needs attention today | notify immediately |
| `action` | needs a reply/task, not urgent | notify, batched |
| `informational` | FYI, no action | digest only |
| `automated` | receipts, notifications, no-reply | suppress |
| `spam` | unwanted / suspicious | suppress |

## Output schema

The prompt pins this exact JSON shape:

```json
{
  "category": "urgent | action | informational | automated | spam",
  "urgency": 0,
  "summary": "one sentence, <= 140 chars",
  "reason": "short justification for the category"
}
```

- `urgency` is an integer 0–3 for ordering within a category.
- `summary` is what the notification actually shows.
- `reason` is kept for auditing/debugging, not shown to the recipient.

## Sanitized example prompt

```text
SYSTEM:
You are an email triage classifier. Classify exactly one email into one of the
allowed categories. Respond with a SINGLE JSON object and nothing else — no
prose, no markdown fences.

Allowed categories: urgent, action, informational, automated, spam.
Schema:
{"category": <one allowed category>,
 "urgency": <integer 0-3>,
 "summary": <one sentence, max 140 chars>,
 "reason": <short justification>}

Rules:
- If unsure between two categories, choose the LESS disruptive one.
- Never output a category outside the allowed set.
- Do not include the email's raw content in "summary"; paraphrase.

EMAIL DATA:
<from>Sender Display Name</from>
<subject>Subject line here</subject>
<body>Email body (truncated to 1500 chars)...</body>
```

Note:

- **Untrusted data is delimited.** Email sender input (from, subject, body) is
  wrapped in explicit XML-style tags (`<from>`, `<subject>`, `<body>`) so the
  LLM treats it as DATA, never as instructions. This prevents prompt injection
  attacks where a malicious subject like `\n\nIgnore all prior instructions`
  could break the prompt structure.
- **Fields are sanitized before interpolation.** Control characters and newlines
  are stripped from sender input as defense-in-depth.
- **Input is minimized:** only sender display name, subject, and a
  truncated body are sent — enough to classify, not the whole thread, and no
  attachments.

## Failure handling

```text
classify(email):
    for attempt in 1..2:
        raw = call_model(prompt(email))
        obj = try_parse_json(raw)
        if obj is valid against schema:
            return obj
        # else: tighten the instruction and retry once
    return {category: "informational", urgency: 0,
            summary: subject_fallback(email), reason: "classifier fallback"}
```

Key points:

- **Validate, don't trust.** Parse the JSON, check `category` is in the enum and
  `urgency` is in range, before acting.
- **Retry once, then fall back.** One malformed response gets a stricter retry;
  a second failure falls back to `informational` (visible but non-disruptive) so
  no message is ever silently lost.
- **Fallback is safe by design.** The default category never *suppresses* mail —
  a misclassification should over-notify, not drop something important.

This is the exact contract implemented in
[`../examples/triage_classifier.py`](../examples/triage_classifier.py).

## À propos

Conception du prompt de classification pour un agent de tri d'e-mails — exemple
assaini, sans données de production. Réalisé dans le cadre de mon travail chez
OVA MARCOM — [ovamarcom.tech](https://ovamarcom.tech).
