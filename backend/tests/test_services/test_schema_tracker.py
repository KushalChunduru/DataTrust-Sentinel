from app.services.schema_tracker import compute_schema_hash, detect_schema_changes


def _cols(**types):
    return [{"column_name": name, "data_type": kind} for name, kind in types.items()]


def _changes(before, after):
    return {(c.change_type, c.column_name, c.severity) for c in detect_schema_changes(before, after).changes}


def test_addition_removal_type_change_and_rename():
    assert _changes(_cols(a="int"), _cols(a="int", b="text")) == {("addition", "b", "non_breaking")}
    assert _changes(_cols(a="int", b="text"), _cols(a="int")) == {("removal", "b", "breaking")}
    assert _changes(_cols(a="int"), _cols(a="text")) == {("type_change", "a", "breaking")}
    assert _changes(_cols(customer_id="int"), _cols(customerid="int")) == {("rename", "customerid", "breaking")}


def test_nullability_change():
    before = [{"column_name": "a", "data_type": "int", "is_nullable": True}]
    after = [{"column_name": "a", "data_type": "int", "is_nullable": False}]
    assert _changes(before, after) == {("nullability_change", "a", "breaking")}


def test_hash_ignores_order_and_unchanged_schema_reports_nothing():
    a, b = _cols(x="int", y="text"), _cols(y="text", x="int")
    assert compute_schema_hash(a) == compute_schema_hash(b)
    assert not detect_schema_changes(a, b, compute_schema_hash(a)).has_changes
