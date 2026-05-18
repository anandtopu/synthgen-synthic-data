"""Fixed-width writer — required for mainframe / COBOL copybook ingestion.

Column widths come from either:
  - `output.options.widths`: {column_name: int}
  - per-column `params.width` in the table config
A column with no declared width raises a config error at write time so the
operator notices before producing junk records.

`output.options`:
  pad      : pad character (default ' ')
  align    : 'left' (default) or 'right'
  truncate : if true (default), values longer than width are truncated;
             otherwise raises.
  newline  : line terminator (default '\\n'; some mainframe loaders want '\\r\\n')
"""

from __future__ import annotations

import datetime as _dt
import logging
from decimal import Decimal
from typing import Any, Iterable

from synthetic_data.config.schema import TableConfig
from synthetic_data.writers.base import Writer, _batched

log = logging.getLogger("synthgen.writer.fixed_width")


def _stringify(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, (_dt.datetime, _dt.date)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return str(v)
    return str(v)


class FixedWidthWriter(Writer):
    extension = ".dat"

    def write_table(self, table: TableConfig, rows: Iterable[dict]) -> list[str]:
        opts = self.output.options
        pad = str(opts.get("pad", " "))
        if len(pad) != 1:
            raise ValueError("fixed_width pad must be a single character")
        align = str(opts.get("align", "left")).lower()
        truncate = bool(opts.get("truncate", True))
        newline = str(opts.get("newline", "\n"))
        widths_cfg = dict(opts.get("widths") or {})

        # resolve per-column widths
        widths: dict[str, int] = {}
        for col in table.columns:
            w = widths_cfg.get(col.name)
            if w is None:
                w = col.params.get("width")
            if w is None:
                raise ValueError(
                    f"fixed_width writer requires a width for column '{col.name}'. "
                    f"Set output.options.widths.{col.name} or column.params.width."
                )
            widths[col.name] = int(w)

        partition = self.output.partition_size
        written: list[str] = []
        for part_idx, batch in enumerate(_batched(rows, partition)):
            path = self._filename(table, part_idx if partition else None)
            if path.exists() and not self.output.overwrite:
                raise FileExistsError(f"{path} already exists and overwrite=false")
            with path.open("w", encoding="utf-8") as fh:
                for row in batch:
                    parts = []
                    for col in table.columns:
                        w = widths[col.name]
                        s = _stringify(row.get(col.name))
                        if len(s) > w:
                            if not truncate:
                                raise ValueError(
                                    f"Value for '{col.name}' is {len(s)} chars but width is {w}"
                                )
                            s = s[:w]
                        s = s.ljust(w, pad) if align != "right" else s.rjust(w, pad)
                        parts.append(s)
                    fh.write("".join(parts) + newline)
            log.debug("wrote %s rows=%d", path, len(batch))
            written.append(str(path))
        return written
