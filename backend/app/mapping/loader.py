"""YAML mapping loader and validator. Legacy names live only in mapping files and adapters."""
import hashlib
from pathlib import Path

import yaml
from pydantic import BaseModel, ValidationError

# Standard fields every mapping must provide for each standard table.
STANDARD_FIELDS: dict[str, list[str]] = {
    "supplier": ["name"],
    "item": ["name", "supplier_source_id", "min_qty", "sell_price", "barcode"],
    "batch": ["item_source_id", "batch_no", "expiry_date", "quantity", "unit_cost"],
    "stock_level": ["item_source_id", "quantity"],
    "sale_line": [
        "invoice_no", "item_source_id", "batch_source_id", "quantity", "unit_price", "sold_at",
    ],
    "purchase_line": [
        "purchase_no", "item_source_id", "batch_source_id", "supplier_source_id",
        "quantity", "unit_cost", "purchased_at",
    ],
}

# A source may lack these. What depends on them is switched off or shown as unknown (app/features.py).
OPTIONAL_TABLES = {"supplier", "batch", "sale_line", "purchase_line"}
OPTIONAL_FIELDS: dict[str, set[str]] = {
    "item": {"supplier_source_id", "min_qty", "sell_price", "barcode"},
    "batch": {"batch_no", "unit_cost"},
    "sale_line": {"batch_source_id"},
    "purchase_line": {"batch_source_id", "supplier_source_id"},
}

# Tables that are re-checked by date in the nightly reconciliation.
DATE_FIELD = {"sale_line": "sold_at", "purchase_line": "purchased_at"}


class MappingError(Exception):
    """The mapping file is missing, unreadable or invalid. The message lists every problem."""


class TableMapping(BaseModel):
    source: str
    key: str
    modified: str
    columns: dict[str, str]


class Mapping(BaseModel):
    name: str
    tables: dict[str, TableMapping]


def _problems(mapping: Mapping) -> list[str]:
    problems = []
    for table in STANDARD_FIELDS:
        if table not in mapping.tables and table not in OPTIONAL_TABLES:
            problems.append(f"table '{table}' is not mapped")
    for table, tm in mapping.tables.items():
        if table not in STANDARD_FIELDS:
            problems.append(f"unknown standard table '{table}'")
            continue
        required = set(STANDARD_FIELDS[table])
        given = set(tm.columns)
        for field in sorted(required - given - OPTIONAL_FIELDS.get(table, set())):
            problems.append(f"{table}: standard field '{field}' is not mapped")
        for field in sorted(given - required):
            problems.append(f"{table}: unknown standard field '{field}'")
    return problems


def load_mapping(path: str | Path) -> tuple[Mapping, str]:
    """Load and validate a mapping file. Returns (mapping, sha256 of the file)."""
    path = Path(path)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise MappingError(f"cannot read mapping file {path}: {exc}") from exc
    try:
        data = yaml.safe_load(raw)
        mapping = Mapping.model_validate(data)
    except yaml.YAMLError as exc:
        raise MappingError(f"{path}: invalid YAML: {exc}") from exc
    except ValidationError as exc:
        details = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        raise MappingError(f"{path}: invalid structure: {details}") from exc
    problems = _problems(mapping)
    if problems:
        raise MappingError(f"{path}: " + "; ".join(problems))
    return mapping, hashlib.sha256(raw).hexdigest()
