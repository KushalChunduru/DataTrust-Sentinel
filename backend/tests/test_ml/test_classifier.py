"""SRS FR-CLS-01: email, phone and SSN detection with at least 90% recall and 85% precision."""

import re

import pytest

from app.services.classifier import VALUE_PATTERNS, classify_column

POSITIVE = {
    "email": [[f"user{i}@example.com", f"a.b+{i}@mail.co.in"] for i in range(10)],
    "phone": [[f"+91 98765 {43210 + i}", f"(555) 010-{1000 + i}"] for i in range(10)],
    "ssn": [[f"123-45-{6000 + i}", f"078-05-{1120 + i}"] for i in range(10)],
}
NEGATIVE = [
    ["12", "99"],
    ["2026-01-01", "2025-12-31"],
    ["ORD-000123", "ORD-000124"],
    ["hello world", "n/a"],
    ["1.25", "3.50"],
    ["192.168.0.1", "10.0.0.1"],
    ["ACTIVE", "CLOSED"],
    ["ab@", "@cd"],
]


def _detect(values: list[str]) -> str | None:
    ratios = {kind: sum(bool(re.search(p, v)) for v in values) / len(values) for kind, p in VALUE_PATTERNS.items()}
    # A neutral column name, so only the values can give it away.
    found = classify_column("field", "text", None, {k: r for k, r in ratios.items() if r})
    return found.data_type if found else None


@pytest.mark.parametrize("kind", POSITIVE)
def test_recall_and_precision(kind):
    hits = sum(_detect(values) == kind for values in POSITIVE[kind])
    others = [v for k, columns in POSITIVE.items() if k != kind for v in columns] + NEGATIVE
    false_hits = sum(_detect(values) == kind for values in others)
    assert hits / len(POSITIVE[kind]) >= 0.9
    assert hits / (hits + false_hits) >= 0.85


@pytest.mark.parametrize("name", ["email", "phone_number", "ssn", "first_name", "date_of_birth", "card_number"])
def test_column_names_alone_are_recognised(name):
    assert classify_column(name, "text")
