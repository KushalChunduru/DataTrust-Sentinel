"""Validation of uploaded data files before they are parsed."""

# Browsers and operating systems report CSV files under several content types.
_TEXT_TYPES = {"text/csv", "text/plain", "application/csv", "application/vnd.ms-excel", "application/octet-stream"}

ALLOWED_TYPES = {
    ".csv": _TEXT_TYPES,
    ".tsv": _TEXT_TYPES | {"text/tab-separated-values"},
    ".parquet": {"application/vnd.apache.parquet", "application/x-parquet", "application/octet-stream"},
}


def check_upload(suffix: str, content_type: str | None, content: bytes) -> str | None:
    """Return why the file must be rejected, or None. The declared type and the content must both fit."""
    mime = (content_type or "application/octet-stream").split(";")[0].strip().lower()
    if mime not in ALLOWED_TYPES[suffix]:
        return f"Content type '{mime}' is not allowed for {suffix} files"
    if suffix == ".parquet":
        if not (content.startswith(b"PAR1") and content.endswith(b"PAR1")):
            return "File is not a Parquet file"
    elif b"\x00" in content:
        return "File is not a text file"
    return None
