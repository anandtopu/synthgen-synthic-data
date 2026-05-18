"""Writer base class — each table is written to one or more files.

Implementations must honour `partition_size` (rows per output file) when set
so very large tables don't OOM.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Iterable

from synthetic_data.config.schema import OutputConfig, TableConfig

log = logging.getLogger("synthgen.writer")


class Writer(ABC):
    extension: str = ""

    def __init__(self, output: OutputConfig) -> None:
        self.output = output
        self.base_path = Path(output.path)

    def _table_dir(self, table: TableConfig) -> Path:
        d = self.base_path / table.name
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _filename(self, table: TableConfig, part: int | None) -> Path:
        d = self._table_dir(table)
        if part is None:
            return d / f"{table.name}{self.extension}"
        return d / f"{table.name}_part_{part:05d}{self.extension}"

    @abstractmethod
    def write_table(self, table: TableConfig, rows: Iterable[dict]) -> list[str]:
        """Write the rows for `table`, returning paths of the files written."""


def _batched(rows: Iterable[dict], n: int | None) -> Iterable[list[dict]]:
    """Yield lists of length up to n. If n is None, yield a single list with everything."""
    if n is None or n <= 0:
        yield list(rows)
        return
    batch: list[dict] = []
    for row in rows:
        batch.append(row)
        if len(batch) >= n:
            yield batch
            batch = []
    if batch:
        yield batch
