"""Three-layer sensitive data classification: column name, value patterns, column statistics."""

import re
from dataclasses import dataclass

from app.ml.explainer import PII_PATTERNS

# Same order as PII_PATTERNS.
_PATTERN_TYPES = ["ssn", "aadhaar", "pan", "email", "phone", "card_number"]

# data type -> (sensitivity category, regulations)
DATA_TYPES: dict[str, tuple[str, list[str]]] = {
    "email": ("Confidential", ["GDPR", "DPDP Act 2023"]),
    "phone": ("Confidential", ["GDPR", "DPDP Act 2023"]),
    "ssn": ("Restricted", ["GDPR", "HIPAA"]),
    "aadhaar": ("Restricted", ["DPDP Act 2023"]),
    "pan": ("Restricted", ["DPDP Act 2023"]),
    "card_number": ("Restricted", ["PCI DSS"]),
    "name": ("Internal", ["GDPR", "DPDP Act 2023"]),
    "dob": ("Confidential", ["GDPR", "DPDP Act 2023", "HIPAA"]),
    "address": ("Confidential", ["GDPR", "DPDP Act 2023"]),
    "ip_address": ("Internal", ["GDPR"]),
    "financial": ("Restricted", ["DPDP Act 2023"]),
    "credential": ("Restricted", ["GDPR", "DPDP Act 2023"]),
}

# Matched against whole underscore-separated words, first hit wins, so that
# "company" is not read as PAN and "discard" is not read as a card.
_NAME_RULES = [
    ("ip_address", r"ip_address|ip"),
    ("email", r"email"),
    ("phone", r"phone|mobile"),
    ("ssn", r"ssn|social_security"),
    ("aadhaar", r"aadhaar|aadhar"),
    ("pan", r"pan"),
    ("card_number", r"card_number|card_no|credit_card|debit_card|payment_method"),
    ("dob", r"date_of_birth|dob|birth_date"),
    ("address", r"address(_line\d+)?"),
    ("financial", r"salary|bank_account|account_number"),
    ("credential", r"password|secret|api_key"),
    ("name", r"(first|last|full|middle|customer|contact)_name"),
]


@dataclass
class Detection:
    data_type: str
    category: str
    confidence: float
    engine: str


def detect_from_name(column_name: str) -> str | None:
    normalized = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", column_name).lower()
    for data_type, pattern in _NAME_RULES:
        if re.search(rf"(^|_)({pattern})($|_)", normalized):
            return data_type
    return None


def _match_values(values: list[str]) -> tuple[str | None, float]:
    """Best matching data type and the share of values that match it."""
    best_type, best_ratio = None, 0.0
    for data_type, pattern in zip(_PATTERN_TYPES, PII_PATTERNS):
        ratio = sum(1 for v in values if pattern.fullmatch(v)) / len(values)
        if ratio > best_ratio:
            best_type, best_ratio = data_type, ratio
    return best_type, best_ratio


def classify_column(column_name: str, samples: list | None = None) -> Detection | None:
    name_type = detect_from_name(column_name)
    values = [str(v).strip() for v in (samples or []) if v is not None and str(v).strip()]

    value_type, ratio = _match_values(values) if values else (None, 0.0)

    if value_type and ratio >= 0.5:
        data_type = value_type
        confidence = 0.55 + 0.35 * ratio
        layers = "regex"
        if name_type == value_type:
            confidence += 0.08
            layers = "name+regex"
    elif name_type:
        data_type = name_type
        confidence = 0.80
        layers = "name"
    else:
        return None

    # Statistical layer: near-unique values look like personal identifiers,
    # a handful of repeated values looks like an enumeration.
    if len(values) >= 20:
        distinct = len(set(values))
        if distinct / len(values) >= 0.9:
            confidence += 0.03
            layers += "+stats"
        elif distinct <= 5:
            confidence -= 0.20
            layers += "+stats"

    return Detection(
        data_type=data_type,
        category=DATA_TYPES[data_type][0],
        confidence=round(min(confidence, 0.99), 2),
        engine=f"{layers}:{data_type}",
    )
