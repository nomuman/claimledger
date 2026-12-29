"""claimledger CLI: init / bind / check / audit / report."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from . import __version__
from .core import audit_unmarked, bind, check, render_report

TEMPLATE: dict[str, Any] = {
    "claims": [
        {
            "id": "example-claim",
            "text": "Replace with one atomic, checkable claim.",
            "sources": [
                {
                    "url": "https://example.com/source",
                    "quote": "The exact supporting sentence from the source.",
                    "retrieved_at": "2026-01-01",
                }
            ],
            "counter": [],
            "confidence": 0.7,
            "expires_at": "2026-12-31",
            "verdict": "unverified",
        }
    ]
}


class CliError(Exception):
    """User-facing error: message on stderr, exit 2, no traceback."""


def _read_document(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise CliError(f"document not found: {path}") from None
    except (OSError, UnicodeDecodeError) as exc:
        raise CliError(f"cannot read {path}: {exc}") from None


def _write_atomic(path: Path, text: str) -> None:
    """Write via temp file + rename so a crash cannot truncate the target."""
    try:
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
                handle.write(text)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
    except OSError as exc:
        raise CliError(f"cannot write {path}: {exc}") from None


def _load_ledger(path: str) -> Any:
    try:
        raw = Path(path).read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise CliError(
            f"ledger not found: {path} (run `claimledger init` to create one)"
        ) from None
    except (OSError, UnicodeDecodeError) as exc:
        raise CliError(f"cannot read {path}: {exc}") from None
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CliError(f"{path} is not valid JSON: {exc}") from None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="claimledger",
        description="Evidence-gated publishing for AI-written research: "
        "a claim ledger + deterministic CI gate.",
    )
    parser.add_argument(
        "--version", action="version", version=f"claimledger {__version__}"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="write a starter claims.json")
    p_init.add_argument("path", nargs="?", default="claims.json")
    p_init.add_argument(
        "--force", action="store_true", help="overwrite an existing file"
    )

    helptexts = {
        "bind": "bind markers to claim-text hashes (rewrites document in place)",
        "check": "run the gate; exit 1 on hard failures",
        "report": "print a Markdown audit report; exit 1 on hard failures",
        "audit": "list numeric sentences with no claim marker (heuristic)",
    }
    for name, helptext in helptexts.items():
        sp = sub.add_parser(name, help=helptext)
        sp.add_argument("document")
        if name == "bind":
            sp.add_argument(
                "--accept-changes",
                action="store_true",
                help="also re-bind markers whose claim text changed "
                "(asserts you re-verified them)",
            )
        sp.add_argument(
            "--ledger",
            default="claims.json",
            help="path to claims ledger JSON (default: claims.json)",
        )
        sp.add_argument(
            "--max-age-days",
            type=int,
            default=90,
            help="warn when a source was retrieved more than "
            "this many days ago (default: 90)",
        )
        if name in ("check", "report"):
            sp.add_argument(
                "--strict", action="store_true", help="treat warnings as failures too"
            )
        if name == "check":
            sp.add_argument(
                "--format",
                choices=("text", "json"),
                default="text",
                help="output format (default: text)",
            )

    args = parser.parse_args(argv)
    try:
        return _run(args)
    except CliError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def _run(args: argparse.Namespace) -> int:
    if args.cmd == "init":
        path = Path(args.path)
        if path.exists() and not args.force:
            print(f"refusing to overwrite {path} (use --force)", file=sys.stderr)
            return 2
        _write_atomic(path, json.dumps(TEMPLATE, indent=2, ensure_ascii=False) + "\n")
        print(f"wrote {path}")
        return 0

    document = _read_document(args.document)

    if args.cmd == "audit":
        found = audit_unmarked(document)
        for sentence in found:
            print(f"UNMARKED: {sentence}")
        print(f"{len(found)} numeric sentence(s) without a claim marker")
        return 0

    ledger = _load_ledger(args.ledger)

    if args.cmd == "bind":
        bound = bind(document, ledger, accept_changes=args.accept_changes)
        if bound == document:
            print(f"no markers needed binding in {args.document}")
        else:
            _write_atomic(Path(args.document), bound)
            print(f"bound markers in {args.document}")
        return 0

    result = check(ledger, document, max_age_days=args.max_age_days)
    failed = not result.ok or (args.strict and bool(result.warns))

    if args.cmd == "report":
        print(render_report(result, ledger), end="")
        return 1 if failed else 0

    if args.format == "json":
        payload = result.to_dict()
        payload["strict"] = args.strict
        payload["passed"] = not failed
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        for issue in result.issues:
            print(
                f"{issue.level.upper()} {issue.claim_id} [{issue.code}] {issue.message}"
            )
        print(result.badge())
        print("FAIL" if failed else "PASS")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
