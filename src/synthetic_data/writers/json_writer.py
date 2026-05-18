from __future__ import annotations

import datetime as _dt
import json
import logging
from decimal import Decimal
from typing import Any, Iterable

from synthetic_data.config.schema import TableConfig
from synthetic_data.writers.base import Writer, _batched

log = logging.getLogger("synthgen.writer.json")


class _Encoder(json.JSONEncoder):
    def default(self, o: Any) -> Any:
        if isinstance(o, (_dt.datetime, _dt.date)):
            return o.isoformat()
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


class JsonWriter(Writer):
    """Writes newline-delimited JSON (one record per line) — the format
    Databricks ingestion pipelines typically read."""

    extension = ".json"

    def write_table(self, table: TableConfig, rows: Iterable[dict]) -> list[str]:
        partition = self.output.partition_size
        written: list[str] = []

        for part_idx, batch in enumerate(_batched(rows, partition)):
            path = self._filename(table, part_idx if partition else None)
            if path.exists() and not self.output.overwrite:
                raise FileExistsError(f"{path} already exists and overwrite=false")
            with path.open("w", encoding="utf-8") as fh:
                for row in batch:
                    fh.write(json.dumps(row, cls=_Encoder))
                    fh.write("\n")
            log.debug("wrote %s rows=%d", path, len(batch))
            written.append(str(path))
        return written


class JsonArrayWriter(Writer):
    """Writes a single JSON array per file — handy for APIs and simple
    JSON consumers that expect `[{...}, {...}]` instead of NDJSON."""

    extension = ".json"

    def write_table(self, table: TableConfig, rows: Iterable[dict]) -> list[str]:
        partition = self.output.partition_size
        indent = self.output.options.get("indent")
        written: list[str] = []

        for part_idx, batch in enumerate(_batched(rows, partition)):
            path = self._filename(table, part_idx if partition else None)
            if path.exists() and not self.output.overwrite:
                raise FileExistsError(f"{path} already exists and overwrite=false")
            with path.open("w", encoding="utf-8") as fh:
                json.dump(batch, fh, cls=_Encoder, indent=indent)
            log.debug("wrote %s rows=%d", path, len(batch))
            written.append(str(path))
        return written
