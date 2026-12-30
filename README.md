# claimledger

[![CI](https://github.com/nomuman/claimledger/actions/workflows/ci.yml/badge.svg)](https://github.com/nomuman/claimledger/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

An agent verifies “$10/month”, cites the pricing page, moves on.
Someone edits the ledger to “$12/month” a week later. The citation still
looks fine. Nothing complains.

claimledger ties each factual claim in Markdown to a ledger entry with a
quoted source. Edit the claim after binding and CI goes red until you
re-read the source and re-bind on purpose.

```console
$ claimledger check report.md --ledger claims.json
claims 2/2 referenced · fails 0 · warns 0
PASS

$ claimledger check report.md --ledger claims.json   # after the $10 → $12 edit
FAIL acme-price [hash-mismatch] claim text changed since marker was bound; re-verify, then re-bind
claims 2/2 referenced · fails 1 · warns 0
FAIL
```

## Install / try it

Python ≥ 3.10, zero dependencies. PyPI is not up yet; install from git.

```bash
pip install git+https://github.com/nomuman/claimledger
git clone https://github.com/nomuman/claimledger && cd claimledger
claimledger check examples/report.md --ledger examples/claims.json   # PASS
# change a number in examples/claims.json, run again: FAIL
```

## Use

Mark the sentence in your Markdown:

```markdown
Acme Cloud costs $10 per month on the starter plan. [[claim:acme-price]]
```

Record it in `claims.json` (`claimledger init` writes a starter file):

```json
{"claims": [{
  "id": "acme-price",
  "text": "Acme Cloud costs $10 per month on the starter plan.",
  "sources": [{"url": "https://example.com/acme/pricing",
               "quote": "Starter plan: $10/month, billed annually.",
               "retrieved_at": "2026-12-29"}],
  "counter": [{"url": "https://example.net/promo",
               "note": "promotional pricing may differ"}],
  "confidence": 0.9, "expires_at": "2028-06-30", "verdict": "supported"
}]}
```

```bash
claimledger bind report.md --ledger claims.json   # [[claim:acme-price@99658367]]
claimledger check report.md --ledger claims.json  # exit 1 on hard failures
```

`bind` rewrites the Markdown in place. Re-binding a changed claim needs
`--accept-changes`; that flag is you saying you actually re-checked.
The hash is 8 hex chars of SHA-256 over the normalized claim text, so
case/whitespace edits pass and word changes break.

`claimledger report` prints a Markdown audit. `claimledger audit` lists
numeric sentences with no marker; heuristic, never gates.

## What fails, what warns

Hard fail (exit 1): marker with no ledger entry, hash mismatch, no source,
empty quote, expired claim still published, refuted claim still published,
duplicate ids, schema violations.

Warning (exit 0; `--strict` makes it 1): unbound marker, source older than
90 days (`--max-age-days`), missing expiry, confidence ≥ 0.8 with no
counter-evidence, every source on one domain, `unverified`/`contested`
verdict, unused ledger entries, future retrieval dates.
 Markers in code fences, inline code, and HTML comments are ignored.

## Limits

No network. No LLM judge. A fabricated quote sails through if it is
recorded neatly; claimledger catches missing quotes, silent edits, expired
evidence, refuted claims left in the text. Truth still needs a human or a
verifier reading the source. Verdicts (`supported`, `contested`,
`unverified`, `refuted`) are your recorded judgment, kept in git next to
the text they cover.

## 日本語要約

主張に `[[claim:id]]` を付け、出典の引用文を台帳に残す。
検証後に主張文を書き換えたらCIが落ちる。出典なし、期限切れ、
反証済みの掲載も落ちる。引用文の真偽までは見ない。

Design notes: [docs/DESIGN.md](docs/DESIGN.md) ·
[CONTRIBUTING.md](CONTRIBUTING.md) · [CHANGELOG.md](CHANGELOG.md) · MIT
