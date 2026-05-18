from __future__ import annotations

import csv
import datetime as _dt
import logging
from pathlib import Path
from typing import Any, Iterable

from synthetic_data.config.schema import TableConfig
from synthetic_data.writers.base import Writer, _batched

log = logging.getLogger("synthgen.writer.csv")


def _serialise(v: Any) -> Any:
    if isinstance(v, (_dt.datetime, _dt.date)):
        return v.isoformat()
    return v


class CsvWriter(Writer):
    extension = ".csv"

    def write_table(self, table: TableConfig, rows: Iterable[dict]) -> list[str]:
        fieldnames = [c.name for c in table.columns]
        partition = self.output.partition_size
        written: list[str] = []

        for part_idx, batch in enumerate(_batched(rows, partition)):
            path = self._filename(table, part_idx if partition else None)
            if path.exists() and not self.output.overwrite:
                raise FileExistsError(f"{path} already exists and overwrite=false")
            with path.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=fieldnames)
                if self.output.include_headers:
                    writer.writeheader()
                for row in batch:
                    writer.writerow({k: _serialise(v) for k, v in row.items()})
            log.debug("wrote %s rows=%d", path, len(batch))
            written.append(str(path))
        return written
