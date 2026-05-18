"""Delta Lake writer — the native Databricks Lakehouse table format.

Writes each `TableConfig` as a Delta table directory at `<output.path>/<table>`.
Unlike single-file writers, Delta owns the directory layout (parquet parts +
`_delta_log/`); we therefore ignore `partition_size` and rely on Delta's own
file management. `partition_by` can be supplied via options.

`output.options`:
  mode          : 'overwrite' (default) or 'append'
  partition_by  : list of column names to partition the Delta table by
  storage_options : dict passed to deltalake for cloud auth (S3, ADLS, GCS)
"""

from __future__ import annotations

import datetime as _dt
import logging
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable

from synthetic_data.config.schema import TableConfig
from synthetic_data.writers.base import Writer

log = logging.getLogger("synthgen.writer.delta")


def _coerce(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    return v


class DeltaWriter(Writer):
    extension = ""  # Delta is a directory, not a single file

    def __init__(self, output) -> None:
        super().__init__(output)
        try:
            import deltalake  # noqa: F401
            import pyarrow  # noqa: F401
        except ImportError as e:
            raise RuntimeError(
                "Delta output requires deltalake and pyarrow. "
                "Install with `pip install synthetic-data[delta]`."
            ) from e

    def write_table(self, table: TableConfig, rows: Iterable[dict]) -> list[str]:
        import pyarrow as pa
        from deltalake import write_deltalake

        opts = self.output.options
        mode = str(opts.get("mode", "overwrite"))
        partition_by = list(opts.get("partition_by") or []) or None
        storage_options = opts.get("storage_options") or None

        # Delta needs the whole table materialised in memory (or as an Arrow
        # RecordBatchReader). For very large tables, point synthgen at multiple
        # smaller runs with `mode=append`.
        rows_list = list(rows)
        column_order = [c.name for c in table.columns]
        columns: dict[str, list[Any]] = {c: [] for c in column_order}
        for r in rows_list:
            for c in column_order:
                columns[c].append(_coerce(r.get(c)))
        arrow_table = pa.table({c: pa.array(columns[c]) for c in column_order})

        target_dir = Path(self.output.path) / table.name
        target_dir.mkdir(parents=True, exist_ok=True)
        write_deltalake(
            str(target_dir),
            arrow_table,
            mode=mode,
            partition_by=partition_by,
            storage_options=storage_options,
        )
        # report every file we just created/replaced
        files = sorted(str(p) for p in target_dir.rglob("*") if p.is_file())
        log.debug("wrote delta table %s rows=%d files=%d", target_dir, len(rows_list), len(files))
        return files
