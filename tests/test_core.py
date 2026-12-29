import copy
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from claimledger.core import audit_unmarked, bind, check, claim_hash, render_report

TODAY = date(2026, 12, 29)

LEDGER = {
    "claims": [
        {
            "id": "go-price",
            "text": "OpenCode Go costs $10 per month.",
            "sources": [
                {
                    "url": "https://opencode.ai/docs/console/go",
                    "quote": "Go is $10/month",
                    "retrieved_at": "2026-12-29",
                },
                {
                    "url": "https://example.org/review",
                    "quote": "priced at ten dollars monthly",
                    "retrieved_at": "2026-12-28",
                },
            ],
            "counter": [
                {"url": "https://example.net/note", "note": "promo pricing may differ"}
            ],
            "confidence": 0.9,
            "expires_at": "2027-06-30",
            "verdict": "supported",
        }
    ]
}


def doc(ledger=LEDGER):
    h = claim_hash(ledger["claims"][0]["text"])
    return f"# Report\n\nThe plan costs $10 per month. [[claim:go-price@{h}]]\n"


def codes(result, level=None):
    return {i.code for i in result.issues if level is None or i.level == level}


def test_clean_passes():
    r = check(LEDGER, doc(), today=TODAY)
    assert r.ok and not r.issues, r.issues
    assert "1/1" in r.badge()


def test_unknown_marker_fails():
    r = check(LEDGER, "Text [[claim:nope@12345678]]", today=TODAY)
    assert "unknown-marker" in codes(r, "fail") and not r.ok


def test_hash_mismatch_fails():
    changed = copy.deepcopy(LEDGER)
    changed["claims"][0]["text"] = "OpenCode Go costs $12 per month."
    r = check(changed, doc(), today=TODAY)
    assert "hash-mismatch" in codes(r, "fail")


def test_no_source_and_empty_quote_fail():
    bad = copy.deepcopy(LEDGER)
    bad["claims"][0]["sources"] = []
    assert "no-source" in codes(check(bad, doc(), today=TODAY), "fail")
    bad2 = copy.deepcopy(LEDGER)
    bad2["claims"][0]["sources"][0]["quote"] = "  "
    assert "empty-quote" in codes(check(bad2, doc(), today=TODAY), "fail")


def test_expired_and_refuted_fail():
    bad = copy.deepcopy(LEDGER)
    bad["claims"][0]["expires_at"] = "2026-01-01"
    assert "expired" in codes(check(bad, doc(), today=TODAY), "fail")
    bad2 = copy.deepcopy(LEDGER)
    bad2["claims"][0]["verdict"] = "refuted"
    assert "refuted-published" in codes(check(bad2, doc(), today=TODAY), "fail")


def test_warnings_do_not_fail_gate():
    led = copy.deepcopy(LEDGER)
    led["claims"][0]["counter"] = []
    led["claims"][0]["sources"] = led["claims"][0]["sources"][:1]
    led["claims"][0]["sources"][0]["retrieved_at"] = "2026-01-01"
    r = check(led, "Costs $10. [[claim:go-price]]", today=TODAY)
    assert r.ok
    assert {"no-counter", "stale-source", "unbound-marker"} <= codes(r, "warn")


def test_duplicate_id_and_schema_fail():
    led = {"claims": [LEDGER["claims"][0], LEDGER["claims"][0]]}
    assert "duplicate-id" in codes(check(led, doc(), today=TODAY), "fail")
    assert "schema" in codes(check({}, "x", today=TODAY), "fail")


def test_bind_roundtrip():
    bound = bind("Costs $10. [[claim:go-price]]", LEDGER)
    assert f"@ {claim_hash(LEDGER['claims'][0]['text'])}".replace(
        " ", ""
    ) in bound.replace(" ", "")
    assert check(LEDGER, bound, today=TODAY).ok


def test_code_fence_markers_ignored():
    r = check(LEDGER, doc() + "\n```\n[[claim:ghost@00000000]]\n```\n", today=TODAY)
    assert r.ok


def test_audit_unmarked_numeric():
    found = audit_unmarked(
        "Sales grew 42% last year.\nNo numbers here.\n"
        "It costs $10 per month. [[claim:go-price@abcd1234]]\n"
    )
    assert len(found) == 1 and "42%" in found[0]


def test_report_renders():
    text = render_report(check(LEDGER, doc(), today=TODAY), LEDGER)
    assert "PASS" in text and "go-price" in text


def test_zero_width_quote_is_empty():
    bad = copy.deepcopy(LEDGER)
    bad["claims"][0]["sources"][0]["quote"] = "\u200b\u200b\u00a0"
    assert "empty-quote" in codes(check(bad, doc(), today=TODAY), "fail")


def test_malformed_ledger_never_raises():
    for bad in (
        None,
        [],
        "x",
        {"claims": "x"},
        {"claims": [None, 3]},
        {"claims": [{"id": 1, "text": None, "sources": "x"}]},
        {"claims": [{"id": "a", "text": "t", "sources": [None, {"url": 5}]}]},
    ):
        r = check(bad, "text [[claim:a]]", today=TODAY)
        assert not r.ok


def test_bool_confidence_and_bad_id_fail():
    bad = copy.deepcopy(LEDGER)
    bad["claims"][0]["confidence"] = True
    assert "schema" in codes(check(bad, doc(), today=TODAY), "fail")
    bad2 = copy.deepcopy(LEDGER)
    bad2["claims"][0]["id"] = "bad id!"
    assert "schema" in codes(check(bad2, doc(), today=TODAY), "fail")


def test_non_http_source_url_fails():
    bad = copy.deepcopy(LEDGER)
    bad["claims"][0]["sources"][0]["url"] = "javascript:alert(1)"
    assert "schema" in codes(check(bad, doc(), today=TODAY), "fail")


def test_inline_code_and_tilde_fence_markers_ignored():
    text = (
        doc() + "\nUse `[[claim:ghost@00000000]]` syntax.\n~~~\n[[claim:ghost]]\n~~~\n"
    )
    assert check(LEDGER, text, today=TODAY).ok
    bound = bind("`[[claim:go-price]]` and [[claim:go-price]]", LEDGER)
    assert bound.startswith("`[[claim:go-price]]` and [[claim:go-price@")


def test_bind_leaves_unknown_and_fences_untouched():
    text = "[[claim:unknown]]\n```\n[[claim:go-price]]\n```\n"
    assert bind(text, LEDGER) == text


def test_hash_normalization():
    assert claim_hash("Costs  $10\nper month.") == claim_hash("costs $10 per month.")
    assert claim_hash("Costs $10.") != claim_hash("Costs $12.")


def test_expired_unreferenced_warns_not_fails():
    bad = copy.deepcopy(LEDGER)
    bad["claims"][0]["expires_at"] = "2026-01-01"
    r = check(bad, "No markers here.", today=TODAY)
    assert "expired" in codes(r, "warn") and "expired" not in codes(r, "fail")


def test_contested_and_future_and_invalid_dates_warn():
    led = copy.deepcopy(LEDGER)
    led["claims"][0]["verdict"] = "contested"
    led["claims"][0]["sources"][0]["retrieved_at"] = "2027-01-01"
    led["claims"][0]["sources"][1]["retrieved_at"] = "not-a-date"
    r = check(led, doc(), today=TODAY)
    assert {"contested", "future-date", "invalid-date"} <= codes(r, "warn")
    assert r.ok


def test_single_domain_and_unverified_warn():
    led = copy.deepcopy(LEDGER)
    led["claims"][0]["verdict"] = "unverified"
    led["claims"][0]["sources"][1]["url"] = "https://www.opencode.ai/other"
    r = check(led, doc(), today=TODAY)
    assert {"single-domain", "unverified"} <= codes(r, "warn")


def test_audit_dollar_amounts_and_code_ignored():
    found = audit_unmarked("It costs $10 monthly.\n```\nGrowth was 99%\n```\n")
    assert len(found) == 1 and "$10" in found[0]


def test_result_to_dict_json_serializable():
    import json

    payload = check(LEDGER, doc(), today=TODAY).to_dict()
    assert json.loads(json.dumps(payload))["ok"] is True


def test_malformed_marker_fails_not_bypasses():
    r = check(LEDGER, "Costs $10. [[claim:go-price@ABCDEF12]]", today=TODAY)
    assert "malformed-marker" in codes(r, "fail") and not r.ok
    r2 = check(LEDGER, "Costs $10. [[claim:go-price@abc]]", today=TODAY)
    assert "malformed-marker" in codes(r2, "fail")


def test_unhashable_verdict_and_bad_counter_never_raise():
    bad = copy.deepcopy(LEDGER)
    bad["claims"][0]["verdict"] = []
    bad["claims"][0]["counter"] = [{}]
    r = check(bad, doc(), today=TODAY)
    assert "schema" in codes(r, "fail")


def test_html_comment_marker_not_published():
    bad = copy.deepcopy(LEDGER)
    bad["claims"][0]["verdict"] = "refuted"
    r = check(bad, "<!-- [[claim:go-price]] -->\nNo claim here.", today=TODAY)
    assert "refuted-published" not in codes(r)


def test_bind_does_not_rebind_changed_without_accept():
    bound = bind("Costs $10. [[claim:go-price@00000000]]", LEDGER)
    assert "@00000000" in bound
    rebound = bind(bound, LEDGER, accept_changes=True)
    assert "@00000000" not in rebound
    assert check(LEDGER, rebound, today=TODAY).ok


def test_missing_expiry_warns_when_published():
    led = copy.deepcopy(LEDGER)
    del led["claims"][0]["expires_at"]
    r = check(led, doc(), today=TODAY)
    assert "no-expiry" in codes(r, "warn") and r.ok


def test_strict_date_rejects_garbage():
    led = copy.deepcopy(LEDGER)
    led["claims"][0]["expires_at"] = "2027-06-30garbage"
    assert "schema" in codes(check(led, doc(), today=TODAY), "fail")
