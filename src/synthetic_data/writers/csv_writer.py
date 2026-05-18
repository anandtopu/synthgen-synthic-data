from __future__ import annotations

import csv
import datetime as _dt
import logging
from typing import Any, Iterable

from synthetic_data.config.schema import OutputConfig, TableConfig
from synthetic_data.writers.base import Writer, _batched

log = logging.getLogger("synthgen.writer.csv")


def _serialise(v: Any) -> Any:
    if isinstance(v, (_dt.datetime, _dt.date)):
        return v.isoformat()
    return v


class CsvWriter(Writer):
    """Delimited-text writer. Delimiter defaults to ',' but can be overridden
    via `output.options.delimiter` (TSV uses '\\t')."""

    extension = ".csv"
    default_delimiter = ","

    def __init__(self, output: OutputConfig) -> None:
        super().__init__(output)
        self.delimiter = str(output.options.get("delimiter", self.default_delimiter))
        self.quotechar = str(output.options.get("quotechar", '"'))
        quoting_name = str(output.options.get("quoting", "minimal")).lower()
        self.quoting = {
            "minimal": csv.QUOTE_MINIMAL,
            "all": csv.QUOTE_ALL,
            "none": csv.QUOTE_NONE,
            "nonnumeric": csv.QUOTE_NONNUMERIC,
        }.get(quoting_name, csv.QUOTE_MINIMAL)

    def write_table(self, table: TableConfig, rows: Iterable[dict]) -> list[str]:
        fieldnames = [c.name for c in table.columns]
        partition = self.output.partition_size
        written: list[str] = []

        for part_idx, batch in enumerate(_batched(rows, partition)):
            path = self._filename(table, part_idx if partition else None)
            if path.exists() and not self.output.overwrite:
                raise FileExistsError(f"{path} already exists and overwrite=false")
            with path.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(
                    fh, fieldnames=fieldnames,
                    delimiter=self.delimiter,
                    quotechar=self.quotechar,
                    quoting=self.quoting,
                )
                if self.output.include_headers:
                    writer.writeheader()
                for row in batch:
                    writer.writerow({k: _serialise(v) for k, v in row.items()})
            log.debug("wrote %s rows=%d", path, len(batch))
            written.append(str(path))
        return written


class TsvWriter(CsvWriter):
    """Tab-separated values — common for Hive, BigQuery loads, and legacy DWHs."""

    extension = ".tsv"
    default_delimiter = "\t"
