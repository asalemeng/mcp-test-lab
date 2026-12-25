from mtl.world import World


def test_diff_reports_added_removed_changed():
    before = {"orders": {"A": {"status": "new", "total": 1}, "B": {"x": 1}}}
    after = {"orders": {"A": {"status": "paid", "total": 1}, "C": {"x": 2}}}
    changes = {c.key: (c.kind, c.fields) for c in World.diff(before, after)}
    assert changes == {"orders.A": ("changed", ("status",)), "orders.B": ("removed", ()),
                       "orders.C": ("added", ())}


def test_ids_and_clock_are_seeded():
    a, b = World({}, seed=7, start="2026-12-01T00:00:00Z"), World({}, seed=7, start="2026-12-01T00:00:00Z")
    assert [a.new_id("R") for _ in range(3)] == [b.new_id("R") for _ in range(3)]
    assert World({}, seed=8, start="2026-12-01T00:00:00Z").new_id("R") != World({}, 7, "2026-12-01T00:00:00Z").new_id("R")
    a.clock.advance(90)
    assert a.clock.iso() == "2026-12-01T00:01:30Z"


def test_get_path():
    data = {"orders": {"A": {"status": "x"}}}
    assert World.get_path(data, "orders.A.status") == "x"
    try:
        World.get_path(data, "orders.B")
    except KeyError:
        pass
    else:
        raise AssertionError("expected KeyError")
