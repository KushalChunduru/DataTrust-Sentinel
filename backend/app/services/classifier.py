"""Three-layer sensitive data classification with a weighted ensemble.

Layer 1 reads the column name, layer 2 matches PII regular expressions and
layer 3 looks at column statistics. No layer needs raw values on the platform:
layer 2 receives only the share of values that matched, counted where the data
lives, and layer 3 receives aggregates from the profile.
"""

import re
from dataclasses import dataclass

# data type -> (sensitivity category, applicable regulations)
# Sensitivity follows SRS 7.2: PII is Confidential; PHI, PCI and credentials are Restricted.
# Government identifiers and financial data are PII that is treated as Restricted.
DATA_TYPES: dict[str, tuple[str, list[str]]] = {
    "email": ("Confidential", ["GDPR", "DPDP Act 2023"]),
    "phone": ("Confidential", ["GDPR", "DPDP Act 2023"]),
    "name": ("Confidential", ["GDPR", "DPDP Act 2023"]),
    "dob": ("Confidential", ["GDPR", "DPDP Act 2023", "HIPAA"]),
    "address": ("Confidential", ["GDPR", "DPDP Act 2023"]),
    "ip_address": ("Confidential", ["GDPR"]),
    "ssn": ("Restricted", ["GDPR", "HIPAA"]),
    "aadhaar": ("Restricted", ["DPDP Act 2023"]),
    "pan": ("Restricted", ["DPDP Act 2023"]),
    "financial": ("Restricted", ["DPDP Act 2023"]),
    "health": ("Restricted", ["HIPAA", "GDPR", "DPDP Act 2023"]),
    "card_number": ("Restricted", ["PCI DSS"]),
    "credential": ("Restricted", ["GDPR", "DPDP Act 2023"]),
}

HANDLING_REQUIREMENTS: dict[str, list[str]] = {
    "GDPR": [
        "Record a lawful basis for processing",
        "Honour access, rectification and erasure requests",
        "Report breaches to the supervisory authority within 72 hours",
    ],
    "DPDP Act 2023": [
        "Process only with consent or a legitimate use",
        "Erase data once its purpose is served",
        "Notify the Data Protection Board and affected people of breaches",
    ],
    "HIPAA": [
        "Encrypt protected health information at rest and in transit",
        "Limit access to the minimum necessary",
        "Keep access audit logs for six years",
    ],
    "PCI DSS": [
        "Never store card verification codes",
        "Mask the card number when displayed",
        "Encrypt stored card data and restrict access on need to know",
    ],
}

# Matched against whole underscore-separated words, first hit wins, so that
# "company" is not read as PAN and "discard" is not read as a card.
_NAME_RULES = [
    ("ip_address", r"ip_address|ip"),
    ("email", r"email|email_address|email_id"),
    ("phone", r"phone|mobile|telephone|contact_number"),
    ("ssn", r"ssn|social_security"),
    ("aadhaar", r"aadhaar|aadhar"),
    ("pan", r"pan"),
    ("card_number", r"card_number|card_no|credit_card|debit_card|payment_method"),
    ("dob", r"date_of_birth|dob|birth_date|birthdate"),
    ("address", r"address(_line\d+)?"),
    ("financial", r"salary|bank_account|account_number|iban"),
    ("health", r"diagnosis|medical_record|health_condition|prescription|blood_group"),
    ("credential", r"password|passwd|secret|api_key|access_token"),
    ("name", r"(first|last|full|middle|customer|contact|employee|patient)_name|surname"),
]

# Anchored, and written so Python and PostgreSQL read them the same way.
VALUE_PATTERNS: dict[str, str] = {
    "ssn": r"^\d{3}-\d{2}-\d{4}$",
    "aadhaar": r"^\d{12}$",
    "pan": r"^[A-Z]{5}\d{4}[A-Z]$",
    "email": r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$",
    "phone": r"^(\+\d{1,3}[ -]?)?(\d{10}|\d{5}[ -]\d{5}|\(\d{3}\)[ -]?\d{3}[ -]?\d{4}|\d{3}[ -]\d{3}[ -]\d{4})$",
    "card_number": r"^\d{4}[ -]?\d{4}[ -]?\d{4}[ -]?\d{4}$",
}

LAYER_WEIGHTS = {"name": 0.5, "regex": 0.4, "stats": 0.1}
NAME_VOTE = 0.85
MIN_MATCH_RATIO = 0.5
TEXT_TYPES = ("char", "text", "string", "object", "uuid")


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


def _stats_vote(data_type: str | None, stats: dict | None) -> float | None:
    """High-cardinality text looks like an identifier, a few repeated values like an enumeration."""
    if not stats:
        return None
    non_null = stats.get("row_count", 0) - stats.get("null_count", 0)
    if non_null < 20:
        return None
    distinct = stats.get("unique_count", 0)
    if distinct <= 5:
        return 0.1
    kind = str(data_type or stats.get("data_type", "")).lower()
    if any(t in kind for t in TEXT_TYPES) and distinct / non_null >= 0.9:
        return 1.0
    return 0.5


def classify_column(
    column_name: str,
    data_type: str | None = None,
    stats: dict | None = None,
    match_ratios: dict[str, float] | None = None,
) -> Detection | None:
    """Combine the layers. ``match_ratios`` maps a data type to the share of values matching its pattern."""
    name_type = detect_from_name(column_name)
    value_type, ratio = max((match_ratios or {}).items(), key=lambda kv: kv[1], default=(None, 0.0))
    if ratio < MIN_MATCH_RATIO:
        value_type = None
    detected = value_type or name_type
    if not detected:
        return None

    votes: dict[str, float] = {}
    if name_type == detected:
        votes["name"] = NAME_VOTE
    if match_ratios and detected in match_ratios:
        votes["regex"] = match_ratios[detected]
    stats_vote = _stats_vote(data_type, stats)
    if stats_vote is not None:
        votes["stats"] = stats_vote

    confidence = sum(LAYER_WEIGHTS[k] * v for k, v in votes.items()) / sum(LAYER_WEIGHTS[k] for k in votes)
    if "name" in votes and value_type == detected:
        confidence = min(confidence + 0.05, 0.99)  # two independent signals agree
    return Detection(
        data_type=detected,
        category=DATA_TYPES[detected][0],
        confidence=round(min(confidence, 0.99), 2),
        engine=f"{'+'.join(votes)}:{detected}",
    )
