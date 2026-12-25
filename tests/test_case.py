import json

import pytest

from mtl.case import Case, CaseError, collect_cases, json_schema, load_case
from tests.conftest import CASES


def test_all_examples_validate_and_have_traceability(cases):
    assert len(cases) >= 9
    assert all(c.traces_to for c in cases.values())


def test_case_errors_are_readable(tmp_path):
    p = tmp_path / "bad.yaml"
    p.write_text("id: X\ntitle: t\ntask: t\nexpect:\n  state:\n    - {path: a, count: 1, absent: true}\n"
                 "faults:\n  - {kind: error}\n")
    with pytest.raises(CaseError) as e:
        load_case(p)
    msg = str(e.value)
    assert "bad.yaml" in msg and "exactly one operator" in msg and "on_call or probability" in msg


def test_unknown_fields_are_rejected(tmp_path):
    p = tmp_path / "typo.yaml"
    p.write_text("id: X\ntitle: t\ntask: t\nexpect: {sate: []}\n")
    with pytest.raises(CaseError, match="sate"):
        load_case(p)


def test_duplicate_ids(tmp_path):
    for n in ("a", "b"):
        (tmp_path / f"{n}.yaml").write_text("id: SAME\ntitle: t\ntask: t\nexpect: {}\n")
    with pytest.raises(CaseError, match="duplicate"):
        collect_cases([tmp_path])


def test_inline_data_merges_over_fixture(ec001):
    data = ec001.model_copy(update={"world": ec001.world.model_copy(
        update={"data": {"orders": {"Z9999": {"customer_id": "C1", "total": 1.0, "status": "new"}}}})}).world_data()
    assert "A1001" in data["orders"] and "Z9999" in data["orders"]


def test_json_schema_export():
    schema = json.loads(json_schema())
    assert schema["title"] == "Case" and "expect" in schema["properties"]
