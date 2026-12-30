import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.main import create_app
from app.schemas.playbook import Playbook
from app.tools.playbook import DEFAULT_DIR, PlaybookStore, retrieve_rules

BOOK = PlaybookStore.load().get("zycus-standard")
assert BOOK
RAW = json.loads((DEFAULT_DIR / "zycus-standard.json").read_text(encoding="utf-8"))


def test_official_rules_and_separate_product_defaults() -> None:
    assert [r.id for r in BOOK.rules] == [f"PB-00{i}" for i in range(1, 8)]
    by_id = {r.id: r for r in BOOK.rules}
    cap = by_id["PB-001"].conditions[0]
    assert (cap.operator, cap.value, cap.unit) == ("lte", 12, "months_of_fees")
    assert "must not exceed 12 months" in by_id["PB-001"].official.description
    assert [r.id for r in BOOK.rules if r.official.escalation_required] == ["PB-006"]
    assert all(r.official.rationale and r.product_defaults.severity for r in BOOK.rules)


@pytest.mark.parametrize("change", [
    lambda b: b["rules"].append(b["rules"][0]),
    lambda b: b["rules"][0]["conditions"][0].update(operator="approximately"),
    lambda b: b["rules"][0]["conditions"][0].update(value=-1),
    lambda b: b["rules"][0].update(evaluation_type="semantic"),
    lambda b: b["rules"][0].update(typo=True),
    lambda b: b["rules"][3]["conditions"][0]["rejected"].append("organization"),
    lambda b: b.update(version="one"),
    lambda b: b.update(rules=[]),
])
def test_invalid_playbooks_are_rejected(change) -> None:
    raw = json.loads(json.dumps(RAW))
    change(raw)
    with pytest.raises(ValidationError):
        Playbook.model_validate(raw)


def test_store_supports_more_playbooks_and_rejects_bad_directories(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="No playbooks"):
        PlaybookStore.load(tmp_path)
    for name in ("a", "b"):
        (tmp_path / f"{name}.json").write_text(json.dumps({**RAW, "id": name}), encoding="utf-8")
    assert [s.id for s in PlaybookStore.load(tmp_path).summaries()] == ["a", "b"]
    (tmp_path / "c.json").write_text(json.dumps({**RAW, "id": "a"}), encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate"):
        PlaybookStore.load(tmp_path)


def test_retrieval_by_id_and_multiple_categories() -> None:
    found = retrieve_rules(BOOK, rule_ids=["PB-006", "PB-999"],
                           categories=["termination", "auto_renewal", "payment", "unknown"])
    assert [r.id for r in found.rules] == ["PB-002", "PB-003", "PB-006"]
    assert (found.unmatched_rule_ids, found.unmatched_categories) == (["PB-999"], ["unknown"])
    assert retrieve_rules(BOOK).rules == []


def test_playbook_api() -> None:
    client = TestClient(create_app(Settings(_env_file=None)))
    summary = client.get("/api/v1/playbooks").json()
    assert [(p["id"], p["rule_count"], len(p["categories"])) for p in summary] == [("zycus-standard", 7, 7)]
    detail = client.get("/api/v1/playbooks/zycus-standard")
    assert detail.status_code == 200
    assert Playbook.model_validate(detail.json()) == BOOK
    missing = client.get("/api/v1/playbooks/none")
    assert (missing.status_code, missing.json()) == (404, {"error": {"code": "playbook_not_found"}})
