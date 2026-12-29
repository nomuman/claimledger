import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from claimledger.cli import main

LEDGER = {
    "claims": [
        {
            "id": "price",
            "text": "It costs $10 per month.",
            "sources": [
                {
                    "url": "https://example.com/pricing",
                    "quote": "$10/month",
                    "retrieved_at": "2999-01-01",
                }
            ],
            "counter": [
                {"url": "https://example.net/note", "note": "promo may differ"}
            ],
            "confidence": 0.9,
            "expires_at": "2999-12-31",
            "verdict": "supported",
        }
    ]
}


def _setup(tmp_path):
    doc = tmp_path / "report.md"
    doc.write_text("It costs $10 per month. [[claim:price]]\n", encoding="utf-8")
    ledger = tmp_path / "claims.json"
    ledger.write_text(json.dumps(LEDGER), encoding="utf-8")
    return str(doc), str(ledger)


def test_init_refuses_overwrite(tmp_path, capsys):
    target = str(tmp_path / "claims.json")
    assert main(["init", target]) == 0
    assert main(["init", target]) == 2
    assert main(["init", target, "--force"]) == 0


def test_bind_then_check_passes(tmp_path, capsys):
    doc, ledger = _setup(tmp_path)
    assert main(["bind", doc, "--ledger", ledger]) == 0
    assert "@" in Path(doc).read_text(encoding="utf-8")
    # retrieved_at is far future -> warning only, gate still passes
    assert main(["check", doc, "--ledger", ledger]) == 0
    assert "PASS" in capsys.readouterr().out


def test_strict_turns_warnings_into_failure(tmp_path):
    doc, ledger = _setup(tmp_path)
    main(["bind", doc, "--ledger", ledger])
    assert main(["check", doc, "--ledger", ledger, "--strict"]) == 1


def test_check_json_format(tmp_path, capsys):
    doc, ledger = _setup(tmp_path)
    main(["bind", doc, "--ledger", ledger])
    capsys.readouterr()
    assert main(["check", doc, "--ledger", ledger, "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["passed"] is True and payload["claims_total"] == 1


def test_missing_files_are_clean_errors(tmp_path, capsys):
    assert main(["check", str(tmp_path / "nope.md")]) == 2
    doc, _ = _setup(tmp_path)
    assert main(["check", doc, "--ledger", str(tmp_path / "nope.json")]) == 2
    assert "error:" in capsys.readouterr().err


def test_invalid_json_is_clean_error(tmp_path, capsys):
    doc, ledger = _setup(tmp_path)
    Path(ledger).write_text("{not json", encoding="utf-8")
    assert main(["check", doc, "--ledger", ledger]) == 2
    assert "not valid JSON" in capsys.readouterr().err


def test_report_and_audit(tmp_path, capsys):
    doc, ledger = _setup(tmp_path)
    main(["bind", doc, "--ledger", ledger])
    capsys.readouterr()
    assert main(["report", doc, "--ledger", ledger]) == 0
    assert "Claim ledger audit" in capsys.readouterr().out
    Path(doc).write_text("Sales grew 42%.\n", encoding="utf-8")
    assert main(["audit", doc]) == 0
    assert "UNMARKED" in capsys.readouterr().out
