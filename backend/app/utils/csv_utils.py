import csv
import io
from collections.abc import Iterable, Sequence
from typing import Any

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
MAX_CSV_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_CSV_ROWS = 5000


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection when exporting CSV cells."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in FORMULA_PREFIXES:
        return f"'{text}"
    return text


def generate_sanitized_csv(headers: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
    """Serialize tabular data into a formula-injection-safe CSV string."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([sanitize_csv_cell(h) for h in headers])
    for row in rows:
        writer.writerow([sanitize_csv_cell(cell) for cell in row])
    return buffer.getvalue()


def parse_csv_bytes(raw_bytes: bytes) -> list[dict[str, str]]:
    """Validate CSV size/row limits and parse rows as normalized dictionaries."""
    if len(raw_bytes) > MAX_CSV_BYTES:
        raise ValueError("CSV file exceeds the 5 MB upload limit.")
    try:
        decoded = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV file must be UTF-8 encoded.") from exc

    reader = csv.DictReader(io.StringIO(decoded))
    if not reader.fieldnames:
        raise ValueError("CSV file is missing a header row.")

    rows: list[dict[str, str]] = []
    for idx, row in enumerate(reader, start=1):
        if idx > MAX_CSV_ROWS:
            raise ValueError(f"CSV file exceeds maximum of {MAX_CSV_ROWS} rows per import.")
        normalized = {
            (k.strip() if k else ""): (v.strip() if isinstance(v, str) else "")
            for k, v in row.items()
        }
        rows.append(normalized)
    return rows
