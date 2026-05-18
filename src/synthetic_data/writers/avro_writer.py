"""Avro writer — row-oriented binary format used widely for Kafka / streaming
ingestion and Confluent Schema Registry workflows.

Schema is inferred from `column.type` so a YAML config produces a valid Avro
schema with no extra wiring. Nullable columns become Avro unions with null.

`output.options`:
  schema_name : record name (default = capitalised table name)
  namespace   : record namespace (default `synthgen`)
  codec       : avro codec (default 'deflate'; alternatives: 'null', 'snappy')
"""

from __future__ import annotations

import datetime as _dt
import logging
from decimal import Decimal
from typing import Any, Iterable

from synthetic_data.config.schema import ColumnConfig, TableConfig
from synthetic_data.writers.base import Writer, _batched

log = logging.getLogger("synthgen.writer.avro")


_TYPE_TO_AVRO: dict[str, Any] = {
    "string":    "string",
    "integer":   "long",
    "decimal":   "double",
    "float":     "double",
    "double":    "double",
    "boolean":   "boolean",
    "date":      {"type": "int",  "logicalType": "date"},
    "timestamp": {"type": "long", "logicalType": "timestamp-millis"},
}


def _avro_field(col: ColumnConfig) -> dict[str, Any]:
    base = _TYPE_TO_AVRO.get(col.type, "string")
    type_def = ["null", base] if col.nullable else base
    field: dict[str, Any] = {"name": col.name, "type": type_def}
    if col.nullable:
        field["default"] = None
    if col.description:
        field["doc"] = col.description
    return field


def _coerce(v: Any, col_type: str) -> Any:
    if v is None:
        return None
    if col_type == "timestamp" and isinstance(v, _dt.datetime):
        # fastavro accepts datetime directly for timestamp-millis logical type.
        return v
    if col_type == "date" and isinstance(v, _dt.date) and not isinstance(v, _dt.datetime):
        return v
    if col_type in {"decimal", "float", "double"} and isinstance(v, Decimal):
        return float(v)
    return v


class AvroWriter(Writer):
    extension = ".avro"

    def __init__(self, output) -> None:
        super().__init__(output)
        try:
            import fastavro  # noqa: F401
        except ImportError as e:
            raise RuntimeError(
                "Avro output requires fastavro. "
                "Install with `pip install synthetic-data[avro]` or `pip install fastavro`."
            ) from e

    def _schema(self, table: TableConfig) -> dict[str, Any]:
        opts = self.output.options
        return {
            "type": "record",
            "name": str(opts.get("schema_name", table.name.title().replace("_", ""))),
            "namespace": str(opts.get("namespace", "synthgen")),
            "doc": table.description or f"Synthetic data for table '{table.name}'",
            "fields": [_avro_field(c) for c in table.columns],
        }

    def write_table(self, table: TableConfig, rows: Iterable[dict]) -> list[str]:
        import fastavro

        schema = self._schema(table)
        # Don't inherit output.compression — parquet uses 'snappy' by default but
        # avro's snappy codec needs an extra wheel (cramjam). Default to 'deflate'
        # which ships with the stdlib; users can override explicitly via codec.
        codec = str(self.output.options.get("codec", "deflate"))
        partition = self.output.partition_size
        column_types = {c.name: c.type for c in table.columns}
        written: list[str] = []

        for part_idx, batch in enumerate(_batched(rows, partition)):
            path = self._filename(table, part_idx if partition else None)
            if path.exists() and not self.output.overwrite:
                raise FileExistsError(f"{path} already exists and overwrite=false")
            records = [
                {k: _coerce(v, column_types.get(k, "string")) for k, v in row.items()}
                for row in batch
            ]
            with path.open("wb") as fh:
                fastavro.writer(fh, schema, records, codec=codec)
            log.debug("wrote %s rows=%d", path, len(batch))
            written.append(str(path))
        return written
