from mtl.schema_check import validate

S = {"type": "object", "additionalProperties": False, "required": ["id", "amount"],
     "properties": {"id": {"type": "string", "minLength": 1}, "amount": {"type": "number", "minimum": 0.01},
                    "mode": {"type": "string", "enum": ["a", "b"]}}}


def test_valid():
    assert validate({"id": "x", "amount": 2, "mode": "a"}, S) == []


def test_errors():
    errs = validate({"id": "", "amount": True, "mode": "c", "extra": 1}, S)
    assert any("minLength" in e or "at least" in e for e in errs)
    assert any("expected number" in e for e in errs)  # booleans are not numbers
    assert any("one of" in e for e in errs)
    assert any("unknown property" in e for e in errs)
    assert validate({}, S) == ["$.id: is required", "$.amount: is required"]
