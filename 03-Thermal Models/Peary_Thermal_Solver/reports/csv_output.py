"""Write CSV evidence in the existing spreadsheet-friendly format."""

import csv
from pathlib import Path


def write_csv(path: Path,rows) -> None:
    iterator=iter(rows)
    first=next(iterator,None)
    if first is None:
        raise ValueError(f"No rows to export to {path}.")
    with path.open("w",encoding="utf-8-sig",newline="") as file:
        writer=csv.DictWriter(file,fieldnames=list(first))
        writer.writeheader()
        writer.writerow(first)
        writer.writerows(iterator)
