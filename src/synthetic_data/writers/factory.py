"""Format -> Writer dispatch.

Stdlib-only writers (csv/tsv/json/jsonl/json_array/xml/fixed_width) are always
available. Heavier formats are imported lazily so missing optional deps only
fail when the user actually selects that format.
"""

from __future__ import annotations

from typing import Callable

from synthetic_data.config.schema import OutputConfig
from synthetic_data.writers.base import Writer
from synthetic_data.writers.csv_writer import CsvWriter, TsvWriter
from synthetic_data.writers.fixed_width_writer import FixedWidthWriter
from synthetic_data.writers.json_writer import JsonArrayWriter, JsonWriter
from synthetic_data.writers.xml_writer import XmlWriter


def _parquet(output: OutputConfig) -> Writer:
    from synthetic_data.writers.parquet_writer import ParquetWriter
    return ParquetWriter(output)


def _orc(output: OutputConfig) -> Writer:
    from synthetic_data.writers.orc_writer import OrcWriter
    return OrcWriter(output)


def _feather(output: OutputConfig) -> Writer:
    from synthetic_data.writers.feather_writer import FeatherWriter
    return FeatherWriter(output)


def _avro(output: OutputConfig) -> Writer:
    from synthetic_data.writers.avro_writer import AvroWriter
    return AvroWriter(output)


def _delta(output: OutputConfig) -> Writer:
    from synthetic_data.writers.delta_writer import DeltaWriter
    return DeltaWriter(output)


def _excel(output: OutputConfig) -> Writer:
    from synthetic_data.writers.excel_writer import ExcelWriter
    return ExcelWriter(output)


_FORMATS: dict[str, Callable[[OutputConfig], Writer]] = {
    # stdlib
    "csv":          CsvWriter,
    "tsv":          TsvWriter,
    "psv":          lambda o: CsvWriter(_with_options(o, {"delimiter": "|"})),
    "json":         JsonWriter,        # NDJSON (newline-delimited)
    "jsonl":        JsonWriter,
    "ndjson":       JsonWriter,
    "json_array":   JsonArrayWriter,
    "xml":          XmlWriter,
    "fixed_width":  FixedWidthWriter,
    "fixedwidth":   FixedWidthWriter,
    "fixed":        FixedWidthWriter,
    # pyarrow-backed
    "parquet":      _parquet,
    "orc":          _orc,
    "feather":      _feather,
    "arrow":        _feather,
    "ipc":          _feather,
    # optional extras
    "avro":         _avro,
    "delta":        _delta,
    "deltalake":    _delta,
    "excel":        _excel,
    "xlsx":         _excel,
}


def _with_options(o: OutputConfig, extra: dict) -> OutputConfig:
    """Shallow-clone an OutputConfig overlaying additional options."""
    merged = dict(o.options or {})
    merged.update(extra)
    return OutputConfig(
        format=o.format, path=o.path, partition_size=o.partition_size,
        compression=o.compression, include_headers=o.include_headers,
        overwrite=o.overwrite, options=merged,
    )


def supported_formats() -> list[str]:
    """Names of every format synthgen understands (aliases included)."""
    return sorted(_FORMATS)


def build_writer(output: OutputConfig) -> Writer:
    fmt = (output.format or "parquet").lower()
    if fmt not in _FORMATS:
        raise ValueError(
            f"Unsupported output format: {output.format!r}. "
            f"Supported: {', '.join(supported_formats())}"
        )
    return _FORMATS[fmt](output)
