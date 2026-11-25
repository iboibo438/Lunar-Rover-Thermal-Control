"""Input paths and workbook value readers."""

from datetime import datetime, timezone
import json
from math import isfinite
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INPUTS = ROOT / "inputs"


def read_json(path):
    return json.loads(path.read_text(encoding="utf8"))


def project_input(filename, section):
    """Find an input in the standalone package or the organized repository."""
    packaged = INPUTS / filename
    if packaged.is_file():
        return packaged
    organized = ROOT.parent.parent / section / filename
    if organized.is_file():
        return organized
    raise FileNotFoundError(f"Required input {filename!r} was not found at {packaged} or {organized}.")


def illumination_path():
    return project_input("Copy of Environment and illumination DATAA.xlsx", "02-Luner Environment")


def number(value, label: str) -> float:
    if not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError(f"Expected a finite numeric value in {label}, found {value!r}.")
    return float(value)


def cell(sheet, ref: str) -> float:
    return number(sheet[ref].value, f"{sheet.title}!{ref}")


def time_utc(value) -> datetime:
    dt = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
