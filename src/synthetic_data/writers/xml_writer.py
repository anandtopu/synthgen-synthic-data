"""XML writer — used for legacy ingestion (EDI, SOAP feeds, mainframe drop files).

`output.options`:
  root_tag  : enclosing tag (default `rows`)
  row_tag   : per-row tag (default the table name, lowercased)
  encoding  : file encoding (default utf-8)
  pretty    : if true, indent the document (default false; tighter for ingestion)
"""

from __future__ import annotations

import datetime as _dt
import logging
import xml.etree.ElementTree as ET
from decimal import Decimal
from typing import Any, Iterable

from synthetic_data.config.schema import TableConfig
from synthetic_data.writers.base import Writer, _batched

log = logging.getLogger("synthgen.writer.xml")


def _to_text(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, (_dt.datetime, _dt.date)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return str(v)
    return str(v)


class XmlWriter(Writer):
    extension = ".xml"

    def write_table(self, table: TableConfig, rows: Iterable[dict]) -> list[str]:
        opts = self.output.options
        root_tag = str(opts.get("root_tag", "rows"))
        row_tag = str(opts.get("row_tag", table.name.lower()))
        encoding = str(opts.get("encoding", "utf-8"))
        pretty = bool(opts.get("pretty", False))
        partition = self.output.partition_size
        written: list[str] = []

        for part_idx, batch in enumerate(_batched(rows, partition)):
            path = self._filename(table, part_idx if partition else None)
            if path.exists() and not self.output.overwrite:
                raise FileExistsError(f"{path} already exists and overwrite=false")
            root = ET.Element(root_tag)
            for row in batch:
                rec = ET.SubElement(root, row_tag)
                for col in table.columns:
                    el = ET.SubElement(rec, col.name)
                    val = row.get(col.name)
                    if val is None:
                        el.set("xsi:nil", "true")
                    else:
                        el.text = _to_text(val)
            tree = ET.ElementTree(root)
            if pretty:
                ET.indent(tree, space="  ")
            tree.write(path, encoding=encoding, xml_declaration=True)
            log.debug("wrote %s rows=%d", path, len(batch))
            written.append(str(path))
        return written
