"""claimledger — evidence-gated publishing for AI-written research.

Public API::

    from claimledger import check, bind, audit_unmarked, render_report

    result = check(ledger_dict, markdown_text)
    if not result.ok:
        raise SystemExit("evidence gate failed")
"""

from .core import Issue, Result, audit_unmarked, bind, check, claim_hash, render_report

__version__ = "0.1.0"
__all__ = [
    "Issue",
    "Result",
    "__version__",
    "audit_unmarked",
    "bind",
    "check",
    "claim_hash",
    "render_report",
]
