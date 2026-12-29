# Contributing

Thanks for helping make evidence discipline boring and automatic.

## Development setup

```bash
git clone https://github.com/nomuman/claimledger
cd claimledger
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
```

## Checks (all must pass)

```bash
pytest -q
ruff check src tests
ruff format --check src tests
mypy src/claimledger --strict
claimledger check examples/report.md --ledger examples/claims.json
```

## Ground rules

- **Zero runtime dependencies.** Standard library only. Dev tools are fine.
- **Deterministic and offline.** No network calls, no LLM judges in the gate.
  claimledger checks evidence discipline, not truth — features that blur
  that line need a design discussion first (see docs/DESIGN.md).
- **Never crash on malformed input.** Bad ledgers produce issues, not
  tracebacks. Add a regression test for every malformed shape you fix.
- New gate rules need: a test, a README gate-list entry, and a CHANGELOG line.
- Keep examples fictional (example.com) so the repo never publishes
  unverified real-world claims about real products.
