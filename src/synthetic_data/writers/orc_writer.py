"""ORC writer — columnar format common in Hive / legacy Hadoop migrations.

Uses pyarrow.orc (no extra dependency beyond pyarrow).
"""

from __future__ import annotations

import logging
from typing import Any, Iterable

from synthetic_data.config.schema import TableConfig
from synthetic_data.writers.base import Writer, _batched

log = logging.getLogger("synthgen.writer.orc")


class OrcWriter(Writer):
    extension = ".orc"

    def __init__(self, output) -> None:
        super().__init__(output)
        try:
            import pyarrow  # noqa: F401
            import pyarrow.orc  # noqa: F401
        except ImportError as e:
            raise RuntimeError(
                "ORC output requires pyarrow with ORC support. "
                "Install with `pip install synthetic-data[parquet]`."
            ) from e

    def write_table(self, table: TableConfig, rows: Iterable[dict]) -> list[str]:
        import pyarrow as pa
        import pyarrow.orc as orc

        partition = self.output.partition_size
        column_order = [c.name for c in table.columns]
        written: list[str] = []

        for part_idx, batch in enumerate(_batched(rows, partition)):
            path = self._filename(table, part_idx if partition else None)
            if path.exists() and not self.output.overwrite:
                raise FileExistsError(f"{path} already exists and overwrite=false")
            columns: dict[str, list[Any]] = {c: [] for c in column_order}
            for r in batch:
                for c in column_order:
                    columns[c].append(r.get(c))
            tbl = pa.table({c: pa.array(columns[c]) for c in column_order})
            orc.write_table(
                tbl, str(path),
                compression=(self.output.compression or "zlib").upper(),
            )
            log.debug("wrote %s rows=%d", path, len(batch))
            written.append(str(path))
        return written
