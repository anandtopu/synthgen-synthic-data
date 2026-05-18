"""Excel (.xlsx) writer — useful for handing fixtures to business teams.

Each partition becomes a separate file (`<table>_part_NNNNN.xlsx`). Per-sheet
size limits in Excel cap a worksheet at ~1.04M rows, so larger tables should
use `partition_size`.

`output.options`:
  sheet_name : name of the worksheet (default = table name)
  freeze_header : freeze the top row (default true)
"""

from __future__ import annotations

import datetime as _dt
import logging
from decimal import Decimal
from typing import Any, Iterable

from synthetic_data.config.schema import TableConfig
from synthetic_data.writers.base import Writer, _batched

log = logging.getLogger("synthgen.writer.excel")


def _coerce(v: Any) -> Any:
    # openpyxl handles dates/numbers/strings; coerce Decimal to float.
    if isinstance(v, Decimal):
        return float(v)
    return v


class ExcelWriter(Writer):
    extension = ".xlsx"

    def __init__(self, output) -> None:
        super().__init__(output)
        try:
            import openpyxl  # noqa: F401
        except ImportError as e:
            raise RuntimeError(
                "Excel output requires openpyxl. "
                "Install with `pip install synthetic-data[excel]` or `pip install openpyxl`."
            ) from e

    def write_table(self, table: TableConfig, rows: Iterable[dict]) -> list[str]:
        from openpyxl import Workbook

        opts = self.output.options
        sheet_name = str(opts.get("sheet_name", table.name))[:31]  # Excel sheet name limit
        freeze_header = bool(opts.get("freeze_header", True))
        partition = self.output.partition_size
        fieldnames = [c.name for c in table.columns]
        written: list[str] = []

        for part_idx, batch in enumerate(_batched(rows, partition)):
            path = self._filename(table, part_idx if partition else None)
            if path.exists() and not self.output.overwrite:
                raise FileExistsError(f"{path} already exists and overwrite=false")
            wb = Workbook(write_only=True)
            ws = wb.create_sheet(title=sheet_name)
            if self.output.include_headers:
                ws.append(fieldnames)
            for row in batch:
                ws.append([_coerce(row.get(c)) for c in fieldnames])
            if freeze_header and self.output.include_headers:
                ws.freeze_panes = "A2"
            wb.save(str(path))
            log.debug("wrote %s rows=%d", path, len(batch))
            written.append(str(path))
        return written
