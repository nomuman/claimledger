# claimledger

[![CI](https://github.com/nomuman/claimledger/actions/workflows/ci.yml/badge.svg)](https://github.com/nomuman/claimledger/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python >= 3.10](https://img.shields.io/badge/python-%3E%3D3.10-blue.svg)](pyproject.toml)
[![Dependencies: 0](https://img.shields.io/badge/dependencies-0-brightgreen.svg)](pyproject.toml)
[![Status: alpha](https://img.shields.io/badge/status-alpha-orange.svg)](CHANGELOG.md)

**A type checker for evidence.** AI agents write research faster than anyone
can check it. Citations look reassuring, but nothing enforces them: claims
drift after editing, sources go stale, refuted findings stay published.

claimledger makes evidence a build artifact. Every factual claim in your
Markdown gets a ledger entry — sources with supporting quotes,
counter-evidence, confidence, an expiry date, and a verdict — and a
deterministic gate fails CI when the discipline breaks.

```console
$ claimledger check report.md --ledger claims.json
claims 2/2 referenced · fails 0 · warns 0
PASS

# ...someone edits the claim text in the ledger without re-verifying...
$ claimledger check report.md --ledger claims.json
FAIL acme-price [hash-mismatch] claim text changed since marker was bound; re-verify, then re-bind
claims 2/2 referenced · fails 1 · warns 0
FAIL
```

That second failure is the point. Prose citations cannot do it.

## 30-second demo

```bash
pip install git+https://github.com/nomuman/claimledger
git clone https://github.com/nomuman/claimledger && cd claimledger
claimledger check examples/report.md --ledger examples/claims.json   # PASS
# edit a number in examples/claims.json, then:
claimledger check examples/report.md --ledger examples/claims.json   # FAIL
```

## Quickstart

1. Mark claims inline, one atomic checkable claim per marker:

   ```markdown
   Acme Cloud costs $10 per month on the starter plan. [[claim:acme-price]]
   ```

2. Record each claim in `claims.json` (`claimledger init` writes a starter):

   ```json
   {
     "claims": [{
       "id": "acme-price",
       "text": "Acme Cloud costs $10 per month on the starter plan.",
       "sources": [{"url": "https://example.com/acme/pricing",
                    "quote": "Starter plan: $10/month, billed annually.",
                    "retrieved_at": "2026-12-29"}],
       "counter": [{"url": "https://example.net/promo",
                    "note": "promotional pricing may differ"}],
       "confidence": 0.9,
       "expires_at": "2028-06-30",
       "verdict": "supported"
     }]
   }
   ```

3. Bind markers to claim text, then gate in CI:

   ```bash
   claimledger bind report.md --ledger claims.json   # [[claim:acme-price@99658367]]
   claimledger check report.md --ledger claims.json  # exit 1 on hard failures
   ```

`bind` rewrites the Markdown in place (atomically). It only binds unbound
markers by default; re-binding a changed claim requires `--accept-changes`,
because that is the moment you assert "I re-verified this."

## The gate

**Hard failures** (exit 1): marker with no ledger entry · malformed marker ·
claim-text hash mismatch · no sources · empty supporting quote · expired
published claim · refuted claim still published · duplicate ids · schema
violations (bad ids, non-http(s) source URLs, malformed counter entries…).

**Warnings** (exit 0, or 1 with `--strict`): unbound marker · stale source
(>90 days, `--max-age-days`) · no expiry date · high confidence (≥0.8) with
no counter-evidence · all sources on one domain · unverified/contested
verdict · unused ledger entries · future/invalid retrieval dates.

Other commands: `claimledger report` prints a Markdown audit;
`claimledger audit` lists numeric sentences with no marker (heuristic only —
it skips tables and blockquotes, and never gates);
`claimledger check --format json` for tooling.

Markers inside fenced code, inline code, and HTML comments are ignored, so
documentation can quote the syntax and hidden markers cannot fake coverage.

## Semantics

| Field | Meaning |
|---|---|
| `id` | Stable slug: `[A-Za-z0-9][A-Za-z0-9._-]*` |
| `text` | One atomic, checkable claim. The hash binds this text. |
| `sources[].quote` | The exact supporting sentence, copied from the source. |
| `sources[].retrieved_at` | ISO date you actually read the source. |
| `counter[]` | Counter-evidence: `{url, note}`. Required in spirit; warned when confidence ≥ 0.8 and absent. |
| `confidence` | Your calibrated 0–1. The gate only checks the range and the counter-evidence rule. |
| `expires_at` | Date after which the claim must be re-verified. Published + expired = hard fail. |
| `verdict` | `supported` · `contested` (warns) · `unverified` (warns) · `refuted` (hard fail if published). |

The binding hash is the first 8 hex chars of SHA-256 over the normalized
claim text (Unicode NFC, whitespace collapsed, lowercased). Case- or
whitespace-only edits do not break it; any word change does.

## What it deliberately does not do

No network, no LLM judge. claimledger checks **evidence discipline, not
truth** — the same way a type checker checks shape, not correctness. An
agent can still fabricate a quote; what it cannot do silently is publish a
claim with no quote, let it expire unnoticed, edit it after verification, or
keep a refuted claim in the text. Verdicts stay a recorded human/agent
judgment in the ledger, versioned in git next to the text.

| | Citations | Link checkers | FActScore / SAFE / RAGAS | claimledger |
|---|---|---|---|---|
| Shows sources | ✓ | — | ✓ | ✓ |
| Detects dead links | — | ✓ | — | — |
| Scores claim support | — | — | ✓ (LLM) | — |
| Binds claim ↔ quote, detects edit drift | — | — | — | ✓ |
| Expiry / staleness / refuted gates in CI | — | — | — | ✓ |
| Deterministic, offline, zero dependencies | — | ✓ | — | ✓ |

## Who it's for

- **Agent-written research** that a human signs off on.
- **Research blogs / newsletters** whose numbers rot between posts.
- **Consulting and internal deliverables** that need an audit trail of what
  was actually verified, and when.

## For agents

Tell your research agent:

> Every factual claim gets a `[[claim:id]]` marker and a ledger entry with a
> quoted source, counter-evidence, and an expiry. Run `claimledger bind`
> then `claimledger check`; do not deliver on FAIL. Never re-bind a changed
> claim without re-reading the source.

The ledger becomes the audit trail of what the agent actually verified.

## Install

```bash
pip install git+https://github.com/nomuman/claimledger   # zero dependencies, Python >= 3.10
```

PyPI release is planned; until then, install from git. GitHub Actions:

```yaml
- uses: actions/setup-python@v5
  with: { python-version: "3.12" }
- run: pip install git+https://github.com/nomuman/claimledger
- run: claimledger check report.md --ledger claims.json
```

Python API:

```python
from claimledger import check

result = check(ledger_dict, markdown_text)
if not result.ok:
    raise SystemExit("evidence gate failed")
```

## FAQ

**The agent fabricated the quote. What did the gate check?**
That a quote was recorded, attributed, dated, and bound to the claim text —
so fabrication is visible in review and in git history, instead of invisible
in prose. Pair with spot-checks or a verifier for truth.

**Expiry turns CI red on a timer. Isn't that annoying?**
That is the feature: stale evidence should interrupt you, not accumulate.
Use `--strict` only when you want warnings to interrupt too.

**What exactly is "the claim"?**
The `text` field: one atomic sentence. The marker in prose points at it.
Keep markers next to the sentence they support.

## 日本語要約

claimledger は、AIが書いた調査レポートの「根拠」をCIで守る道具です。
主張ごとに台帳（出典・引用文・反証・確信度・期限・判定）を記録し、
本文のマーカーと主張文をハッシュで束縛します。出典なし・期限切れ・
反証済みの掲載・検証後の書き換えは、公開前にCIが止めます。
「正しさ」ではなく「証拠の規律」を守る、型チェッカーのような存在です。

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Design rationale:
[docs/DESIGN.md](docs/DESIGN.md). Changes: [CHANGELOG.md](CHANGELOG.md).

## License

MIT
