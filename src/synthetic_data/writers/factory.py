from __future__ import annotations

from synthetic_data.config.schema import OutputConfig
from synthetic_data.writers.base import Writer
from synthetic_data.writers.csv_writer import CsvWriter
from synthetic_data.writers.json_writer import JsonWriter


def build_writer(output: OutputConfig) -> Writer:
    fmt = (output.format or "parquet").lower()
    if fmt == "csv":
        return CsvWriter(output)
    if fmt in {"json", "jsonl", "ndjson"}:
        return JsonWriter(output)
    if fmt == "parquet":
        from synthetic_data.writers.parquet_writer import ParquetWriter
        return ParquetWriter(output)
    raise ValueError(f"Unsupported output format: {output.format}")
