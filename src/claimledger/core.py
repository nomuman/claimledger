"""Deterministic claim-ledger checking. No network, no LLM.

A ledger is JSON: {"claims": [ {id, text, sources:[{url, quote, retrieved_at}],
counter:[{url, note}], confidence: 0..1, expires_at, verdict} ]}
A document marks claims inline: [[claim:<id>]] or [[claim:<id>@<hash8>]]
where hash8 binds the marker to the ledger text (first 8 hex chars of the
SHA-256 of the normalized claim text). Editing the claim text without
re-binding fails the gate.

claimledger checks evidence *discipline*, not truth: that every published
claim carries a quoted source, counter-evidence, an expiry, and a verdict,
and that none of it has silently rotted since it was bound.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from typing import Any
from urllib.parse import urlparse

MARKER = re.compile(r"\[\[claim:([A-Za-z0-9][A-Za-z0-9._-]*)(?:@([0-9a-f]{8}))?\]\]")
LOOSE_MARKER = re.compile(r"\[\[claim:[^\]]*\]\]")
ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
VERDICTS = frozenset({"supported", "contested", "refuted", "unverified"})

# Fenced code blocks (``` or ~~~, optionally indented), inline code spans,
# and HTML comments: markers quoted as examples, or hidden in comments,
# must not count as published claims.
_FENCE_OPEN = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_INLINE_CODE = re.compile(r"`[^`\n]*`")
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def _protected_spans(document: str) -> list[tuple[int, int]]:
    """Character spans of fenced code blocks and HTML comments."""
    spans: list[tuple[int, int]] = []
    offset = 0
    fence_char = ""
    fence_len = 0
    fence_start = 0
    for line in document.splitlines(keepends=True):
        match = _FENCE_OPEN.match(line)
        if not fence_char and match:
            fence_char, fence_len, fence_start = (
                match.group(1)[0],
                len(match.group(1)),
                offset,
            )
        elif (
            fence_char
            and match
            and match.group(1)[0] == fence_char
            and len(match.group(1)) >= fence_len
        ):
            spans.append((fence_start, offset + len(line)))
            fence_char = ""
        offset += len(line)
    if fence_char:
        spans.append((fence_start, len(document)))
    spans += [(m.start(), m.end()) for m in _HTML_COMMENT.finditer(document)]
    return sorted(spans)


def _strip_code(document: str) -> str:
    parts: list[str] = []
    pos = 0
    for start, end in _protected_spans(document):
        if start > pos:
            parts.append(document[pos:start])
        pos = max(pos, end)
    parts.append(document[pos:])
    return _INLINE_CODE.sub("", "".join(parts))


def claim_hash(text: str) -> str:
    """First 8 hex chars of SHA-256 over the normalized claim text.

    Normalization: Unicode NFC, whitespace collapsed, lowercased. Case-only
    or whitespace-only edits therefore do not break the binding; any word
    change does.
    """
    norm = " ".join(unicodedata.normalize("NFC", text).split()).lower()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:8]


@dataclass(frozen=True)
class Issue:
    level: str  # "fail" | "warn"
    code: str
    claim_id: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {
            "level": self.level,
            "code": self.code,
            "claim_id": self.claim_id,
            "message": self.message,
        }


@dataclass
class Result:
    issues: list[Issue] = field(default_factory=list)
    claims_total: int = 0
    claims_referenced: int = 0

    @property
    def fails(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "fail"]

    @property
    def warns(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "warn"]

    @property
    def ok(self) -> bool:
        return not self.fails

    def badge(self) -> str:
        return (
            f"claims {self.claims_referenced}/{self.claims_total} referenced · "
            f"fails {len(self.fails)} · warns {len(self.warns)}"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "claims_total": self.claims_total,
            "claims_referenced": self.claims_referenced,
            "issues": [i.to_dict() for i in self.issues],
        }


def _parse_date(value: Any) -> date | None:
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}([T ].*)?", value
    ):
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_ledger(ledger: Any) -> list[Issue]:
    """Schema-level validation. Never raises on malformed input."""
    if not isinstance(ledger, dict) or not isinstance(ledger.get("claims"), list):
        return [
            Issue(
                "fail", "schema", "-", "ledger must be an object with a 'claims' list"
            )
        ]
    issues: list[Issue] = []
    seen: set[str] = set()
    for claim in ledger["claims"]:
        if not isinstance(claim, dict):
            issues.append(Issue("fail", "schema", "-", "each claim must be an object"))
            continue
        raw_id = claim.get("id")
        cid: str = raw_id if isinstance(raw_id, str) else "-"
        for key in ("id", "text", "sources"):
            if key not in claim:
                issues.append(
                    Issue("fail", "schema", cid, f"missing required field '{key}'")
                )
        if "id" in claim and not (
            isinstance(claim["id"], str) and ID_PATTERN.match(claim["id"])
        ):
            issues.append(
                Issue("fail", "schema", cid, "id must match [A-Za-z0-9][A-Za-z0-9._-]*")
            )
        if "text" in claim and not (
            isinstance(claim["text"], str) and claim["text"].strip()
        ):
            issues.append(
                Issue("fail", "schema", cid, "text must be a non-empty string")
            )
        if "sources" in claim and not isinstance(claim["sources"], list):
            issues.append(Issue("fail", "schema", cid, "sources must be a list"))
        if "counter" in claim and not isinstance(claim["counter"], list):
            issues.append(Issue("fail", "schema", cid, "counter must be a list"))
        if cid != "-":
            if cid in seen:
                issues.append(Issue("fail", "duplicate-id", cid, "duplicate claim id"))
            seen.add(cid)
        conf = claim.get("confidence")
        if conf is not None and not (_is_number(conf) and 0 <= conf <= 1):
            issues.append(
                Issue("fail", "schema", cid, "confidence must be a number in [0, 1]")
            )
        counter = claim.get("counter")
        if isinstance(counter, list):
            for entry in counter:
                if not isinstance(entry, dict) or not (
                    (isinstance(entry.get("url"), str) and entry["url"])
                    or (isinstance(entry.get("note"), str) and entry["note"])
                ):
                    issues.append(
                        Issue(
                            "fail",
                            "schema",
                            cid,
                            "counter entries need a url or a note",
                        )
                    )
        verdict = claim.get("verdict", "unverified")
        if not (isinstance(verdict, str) and verdict in VERDICTS):
            issues.append(
                Issue(
                    "fail", "schema", cid, f"verdict must be one of {sorted(VERDICTS)}"
                )
            )
    return issues


def _claims_by_id(ledger: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(ledger, dict) or not isinstance(ledger.get("claims"), list):
        return {}
    claims: dict[str, dict[str, Any]] = {}
    for claim in ledger["claims"]:
        if isinstance(claim, dict) and isinstance(claim.get("id"), str):
            claims.setdefault(claim["id"], claim)  # duplicates fail validation
    return claims


def check(
    ledger: Any, document: str, today: date | None = None, max_age_days: int = 90
) -> Result:
    """Run the gate. Hard failures mean: do not publish."""
    today = today or date.today()
    result = Result(issues=validate_ledger(ledger))
    claims = _claims_by_id(ledger)
    result.claims_total = len(claims)

    prose = _strip_code(document)
    for loose in LOOSE_MARKER.findall(prose):
        if not MARKER.fullmatch(loose):
            result.issues.append(
                Issue(
                    "fail", "malformed-marker", "-", f"malformed claim marker: {loose}"
                )
            )
    markers = MARKER.findall(prose)
    referenced: set[str] = set()
    for cid, bound_hash in markers:
        referenced.add(cid)
        if cid not in claims:
            result.issues.append(
                Issue("fail", "unknown-marker", cid, "marker has no ledger entry")
            )
        elif bound_hash and bound_hash != claim_hash(str(claims[cid].get("text", ""))):
            result.issues.append(
                Issue(
                    "fail",
                    "hash-mismatch",
                    cid,
                    (
                        "claim text changed since marker was bound; "
                        "re-verify, then re-bind"
                    ),
                )
            )
        elif not bound_hash:
            result.issues.append(
                Issue(
                    "warn",
                    "unbound-marker",
                    cid,
                    "marker has no @hash binding; run `claimledger bind`",
                )
            )
    result.claims_referenced = len(referenced & set(claims))
    if claims and not referenced:
        result.issues.append(
            Issue(
                "warn",
                "no-markers",
                "-",
                "document references no claims; gate is vacuous",
            )
        )

    for cid, claim in claims.items():
        published = cid in referenced
        if not published:
            result.issues.append(
                Issue("warn", "unreferenced", cid, "ledger claim not used in document")
            )
        raw_sources = claim.get("sources")
        sources: list[Any] = raw_sources if isinstance(raw_sources, list) else []
        if not sources:
            result.issues.append(
                Issue("fail", "no-source", cid, "claim has no sources")
            )
        domains: set[str] = set()
        for source in sources:
            if (
                not isinstance(source, dict)
                or not isinstance(source.get("url"), str)
                or not source["url"]
            ):
                result.issues.append(Issue("fail", "schema", cid, "source missing url"))
                continue
            url = source["url"]
            parsed = urlparse(url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                result.issues.append(
                    Issue("fail", "schema", cid, f"source url is not http(s): {url}")
                )
            else:
                domains.add(parsed.netloc.lower().removeprefix("www."))
            quote = source.get("quote")
            # A quote of only whitespace / zero-width characters is no quote.
            if not isinstance(quote, str) or not re.sub(
                r"[\s\u200b\u200c\u200d\ufeff\u00a0\u2060]", "", quote
            ):
                result.issues.append(
                    Issue(
                        "fail",
                        "empty-quote",
                        cid,
                        f"source {url} has no supporting quote",
                    )
                )
            retrieved_raw = source.get("retrieved_at")
            retrieved = _parse_date(retrieved_raw)
            if retrieved_raw is not None and retrieved is None:
                result.issues.append(
                    Issue(
                        "warn",
                        "invalid-date",
                        cid,
                        f"source {url} retrieved_at is not an ISO date",
                    )
                )
            elif retrieved is None:
                result.issues.append(
                    Issue(
                        "warn",
                        "no-retrieved-date",
                        cid,
                        f"source {url} has no retrieved_at",
                    )
                )
            elif retrieved > today:
                result.issues.append(
                    Issue(
                        "warn",
                        "future-date",
                        cid,
                        f"source {url} retrieved_at is in the future",
                    )
                )
            elif (today - retrieved).days > max_age_days:
                result.issues.append(
                    Issue(
                        "warn",
                        "stale-source",
                        cid,
                        f"source {url} retrieved {(today - retrieved).days}d ago "
                        f"(> {max_age_days}d)",
                    )
                )
        if len(sources) >= 2 and len(domains) == 1:
            result.issues.append(
                Issue(
                    "warn",
                    "single-domain",
                    cid,
                    "all sources share one domain; corroboration is weak",
                )
            )
        if published and not claim.get("expires_at"):
            result.issues.append(
                Issue(
                    "warn",
                    "no-expiry",
                    cid,
                    "published claim has no expires_at; it can rot silently",
                )
            )
        expires_raw = claim.get("expires_at")
        expires = _parse_date(expires_raw)
        if expires_raw is not None and expires is None:
            result.issues.append(
                Issue("fail", "schema", cid, "expires_at is not an ISO date")
            )
        elif expires is not None and expires < today:
            level = "fail" if published else "warn"
            result.issues.append(
                Issue(level, "expired", cid, f"claim expired {expires.isoformat()}")
            )
        conf = claim.get("confidence")
        if (
            isinstance(conf, (int, float))
            and not isinstance(conf, bool)
            and conf >= 0.8
            and not claim.get("counter")
        ):
            result.issues.append(
                Issue(
                    "warn",
                    "no-counter",
                    cid,
                    "confidence >= 0.8 but no counter-evidence recorded",
                )
            )
        verdict = claim.get("verdict", "unverified")
        if published and verdict == "refuted":
            result.issues.append(
                Issue(
                    "fail",
                    "refuted-published",
                    cid,
                    "refuted claim is still published in the document",
                )
            )
        elif published and verdict == "unverified":
            result.issues.append(
                Issue(
                    "warn", "unverified", cid, "published claim verdict is unverified"
                )
            )
        elif published and verdict == "contested":
            result.issues.append(
                Issue(
                    "warn",
                    "contested",
                    cid,
                    "published claim verdict is contested; make sure the text says so",
                )
            )
    return result


def bind(document: str, ledger: Any, accept_changes: bool = False) -> str:
    """Bind unbound markers to the current claim-text hash.

    Markers that are already bound to a *different* hash are left untouched
    unless ``accept_changes`` is true: re-binding is the moment a human or
    agent asserts "I re-verified this claim", so it must be explicit.
    Markers in fenced code, inline code, or HTML comments are untouched.
    Unknown ids are left as-is (the gate will fail on them).
    """
    claims = _claims_by_id(ledger)

    def repl(match: re.Match[str]) -> str:
        cid, bound_hash = match.group(1), match.group(2)
        if cid not in claims:
            return match.group(0)
        current = claim_hash(str(claims[cid].get("text", "")))
        if bound_hash and bound_hash != current and not accept_changes:
            return match.group(0)
        return f"[[claim:{cid}@{current}]]"

    parts: list[str] = []
    pos = 0
    for start, end in _protected_spans(document):
        if start > pos:
            parts.append(_bind_prose(document[pos:start], repl))
        parts.append(document[max(pos, start) : end])
        pos = max(pos, end)
    parts.append(_bind_prose(document[pos:], repl))
    return "".join(parts)


def _bind_prose(text: str, repl: Any) -> str:
    parts: list[str] = []
    pos = 0
    for code in _INLINE_CODE.finditer(text):
        parts.append(MARKER.sub(repl, text[pos : code.start()]))
        parts.append(code.group(0))
        pos = code.end()
    parts.append(MARKER.sub(repl, text[pos:]))
    return "".join(parts)


_NUMERIC = re.compile(
    r"(\$\s?\d|\d[\d,.]*\s*(%|percent|円|ドル|倍|人|件|日|年|月|時間|分|秒|"
    r"GB|MB|TB|tokens?|users?|requests?|days?|years?|months?|hours?|million|billion|x\b))",
    re.IGNORECASE,
)


def audit_unmarked(document: str) -> list[str]:
    """Heuristic only: sentences with numbers but no claim marker. Never a gate."""
    out: list[str] = []
    for line in _strip_code(document).splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "|", ">", "- [")):
            continue
        for sentence in re.split(r"(?<=[。.!?])\s+(?!\[\[claim:)", line):
            if _NUMERIC.search(sentence) and "[[claim:" not in sentence:
                out.append(sentence.strip())
    return out


def _md_escape(text: Any) -> str:
    return str(text).replace("\n", " ").replace("|", "\\|")


def render_report(result: Result, ledger: Any) -> str:
    lines = ["# Claim ledger audit", "", f"`{result.badge()}`", ""]
    lines.append(
        "Gate: **PASS** (no hard failures)."
        if result.ok
        else "Gate: **FAIL** — fix hard failures before publishing."
    )
    lines.append("")
    for level, title in (("fail", "Hard failures"), ("warn", "Warnings")):
        items = [i for i in result.issues if i.level == level]
        lines.append(f"## {title} ({len(items)})")
        lines += [
            f"- `{i.claim_id}` [{i.code}] {_md_escape(i.message)}" for i in items
        ] or ["- none"]
        lines.append("")
    lines.append("## Claims")
    claims = ledger.get("claims", []) if isinstance(ledger, dict) else []
    for claim in claims:
        if not isinstance(claim, dict):
            continue
        raw_sources = claim.get("sources")
        sources: list[Any] = raw_sources if isinstance(raw_sources, list) else []
        src = (
            ", ".join(
                _md_escape(s.get("url", "?")) for s in sources if isinstance(s, dict)
            )
            or "—"
        )
        lines.append(
            f"- `{_md_escape(claim.get('id'))}` "
            f"({_md_escape(claim.get('verdict', 'unverified'))}, "
            f"confidence {_md_escape(claim.get('confidence', '?'))}): "
            f"{_md_escape(claim.get('text', ''))}  \n  sources: {src}"
        )
    lines += [
        "",
        (
            "_claimledger checks evidence discipline, not truth. "
            "Verdicts remain a human/agent judgment recorded in the ledger._"
        ),
    ]
    return "\n".join(lines) + "\n"
