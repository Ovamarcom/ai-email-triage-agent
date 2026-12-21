# ai-email-triage-agent

Architecture notes and standalone examples for an **email triage agent**: it
polls an IMAP inbox, classifies each new message with an LLM, and delivers a
concise notification to a chat channel.

This repository documents the *engineering patterns*. It contains none of the
real source code, prompts-in-production, or credentials. Every example runs on
placeholder configuration.

---

## What

A small always-on agent with a three-stage pipeline:

```mermaid
flowchart LR
    A[IMAP inbox] -->|poll, dedup by Message-ID| B[New messages]
    B --> C[LLM triage classifier<br/>Claude Haiku]
    C -->|category + summary| D[Notification delivery<br/>WhatsApp via Baileys bridge]
```

Verified characteristics:

- **IMAP inbox → LLM triage → notification delivery.**
- Classifier uses **Claude Haiku**.
- Delivery to **WhatsApp via a Baileys bridge**.
- It **evolved** from a simple polling notifier into a triage agent.
- The delivery channel was chosen after a **Telegram-vs-WhatsApp ToS tradeoff
  analysis**.

## The evolution story

It started as the dumbest useful thing: a **polling notifier** that watched an
inbox and pinged a chat when anything new arrived. That immediately produced the
next problem — *notification fatigue*. Everything pinged, so nothing was worth
reading.

The fix was to put a **triage step** between "new mail" and "notify": classify
each message (category + short summary + urgency), and let the delivery layer
decide what actually deserves a ping. That single insertion is what turned a
notifier into an **agent** — the system now makes a decision, not just a relay.

`Claude Haiku` was chosen for the classifier because triage is a high-volume,
latency-sensitive, cheap-per-call task: exactly where a small fast model earns
its place over a larger one.

## The WhatsApp / Baileys ToS tradeoff (honest section)

Delivery could have gone to Telegram (first-class bot API, clearly within ToS)
or WhatsApp. WhatsApp has no official personal-account automation API for this
use case; the **Baileys** library talks to WhatsApp's web protocol, which is
**not an officially sanctioned integration path** and can violate WhatsApp's
Terms of Service.

The tradeoff, stated plainly:

- **Why it was accepted:** the recipient's attention actually lives in WhatsApp,
  not Telegram. A triage agent whose notifications land where they'll be read is
  worth more than one delivering to an unwatched channel. This is a **personal,
  low-volume** notifier for a single recipient's own inbox — not bulk messaging.
- **What the risk is:** unofficial-client access can result in account action by
  WhatsApp, and the integration can break whenever the underlying protocol
  changes. There is no SLA and no support path.
- **The honest conclusion:** this is a **deliberate, informed** ToS tradeoff for
  a personal tool, not a pattern to recommend for anything at scale or on behalf
  of third parties. For anything client-facing, the officially-supported channel
  (e.g. Telegram, or the WhatsApp Business API) is the correct choice.

## Examples in this repo

| File | Pattern demonstrated |
| --- | --- |
| [`examples/imap_poller.py`](examples/imap_poller.py) | Minimal IMAP polling loop with dedup by `Message-ID` |
| [`examples/triage_classifier.py`](examples/triage_classifier.py) | Anthropic API call with strict JSON parsing and retry on malformed output |

See [`docs/triage-prompt-design.md`](docs/triage-prompt-design.md) for how the
classification prompt is structured.

> `triage_classifier.py` requires `ANTHROPIC_API_KEY` in the environment to make
> a real call. It is written as a **pattern demonstration**; without a key it
> shows the request/parse/retry structure but cannot reach the API.

## Key decisions

- **Dedup by `Message-ID`.** IMAP re-polls the same messages; the stable dedup
  key is the RFC 5322 `Message-ID`, persisted so restarts don't re-notify.
- **Strict JSON contract with the model.** The classifier prompt fixes an output
  schema; the parser validates it and **retries once** on malformed output
  before falling back to a safe default category.
- **Small model on purpose.** Haiku for triage; the task is classification, not
  composition.

## What I'd do differently

- Move from **polling to IMAP IDLE** where the server supports it, to cut latency
  and load.
- Add a **feedback loop**: let the recipient correct a category, and fold those
  corrections into few-shot examples, so triage improves over time.
- Put the delivery channel behind an interface so **Telegram / WhatsApp / email
  digest** are swappable per recipient without touching the classifier.

## Disclaimer

Engineering demonstration only. The WhatsApp/Baileys discussion documents a
real, informed tradeoff for a personal tool; it is **not** an endorsement of ToS
violations, and it is not suitable for bulk or third-party messaging.

## À propos

Ce dépôt documente uniquement l'**architecture** d'un agent de tri d'e-mails —
aucun code réel, aucun prompt de production, aucun secret. Réalisé dans le cadre
de mon travail chez OVA MARCOM — [ovamarcom.tech](https://ovamarcom.tech).

*Conçu et maintenu par Abderrahman Ettalhaoui — Founder @ OVA MARCOM · [LinkedIn](https://www.linkedin.com/in/abderrahman-ettalhaoui-2a9891238)*

Contact: contact@ovamarcom.tech · https://ovamarcom.tech

<!-- TODO: screenshot -->
