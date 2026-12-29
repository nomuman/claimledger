# Changelog

All notable changes to claimledger are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/); versions
follow [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-29

First public release (alpha).

### Added
- Claim ledger (`claims.json`) + inline `[[claim:id]]` markers in Markdown.
- Hash binding (`[[claim:id@hash8]]`): editing claim text after binding
  fails the gate; re-binding changed claims requires `--accept-changes`.
- Deterministic gate (`check`): hard failures for unknown/malformed markers,
  hash mismatch, missing sources, empty quotes, expired or refuted published
  claims, duplicate ids, and schema violations; warnings for staleness,
  missing expiry, single-domain corroboration, high confidence without
  counter-evidence, and unverified/contested verdicts.
- `init`, `bind`, `check` (text/JSON, `--strict`), `report`, and heuristic
  `audit` commands. Zero dependencies, Python >= 3.10, typed public API.
- Markers in fenced code, inline code, and HTML comments are ignored.
