"""Coverage for every output format. Stdlib + pyarrow-backed formats are
tested by round-tripping a tiny dataset; optional-dep formats are smoke-tested
only when the dep is installed and otherwise verified to raise a clean
runtime error pointing at the install command.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from synthetic_data.config.schema import (
    ColumnConfig,
    OutputConfig,
    TableConfig,
)
from synthetic_data.writers import build_writer, supported_formats


def _has(mod: str) -> bool:
    return importlib.util.find_spec(mod) is not None


def _table() -> TableConfig:
    return TableConfig(
        name="customer",
        rows=3,
        columns=[
            ColumnConfig(name="id", generator="sequence", type="integer", primary_key=True),
            ColumnConfig(name="email", generator="faker", type="string",
                         params={"method": "email"}),
            ColumnConfig(name="signup", generator="date_range", type="date",
                         params={"start": "2024-01-01", "end": "2024-12-31"}),
            ColumnConfig(name="active", generator="boolean", type="boolean"),
            ColumnConfig(name="balance", generator="numeric_range", type="decimal",
                         params={"min": 0, "max": 100, "precision": 2}),
        ],
    )


def _rows() -> list[dict]:
    import datetime as _dt
    return [
        {"id": 1, "email": "a@a.com", "signup": _dt.date(2024, 5, 1),  "active": True,  "balance": 12.50},
        {"id": 2, "email": "b@b.com", "signup": _dt.date(2024, 6, 2),  "active": False, "balance": 0.10},
        {"id": 3, "email": "c@c.com", "signup": _dt.date(2024, 7, 3),  "active": True,  "balance": 99.99},
    ]


# ---------------------------------------------------------------- registry

def test_supported_formats_includes_data_engineering_formats():
    formats = set(supported_formats())
    for name in [
        "csv", "tsv", "psv", "json", "jsonl", "ndjson", "json_array",
        "xml", "fixed_width", "parquet", "orc", "feather", "arrow",
        "avro", "delta", "deltalake", "excel", "xlsx",
    ]:
        assert name in formats, f"missing format {name}"


def test_unknown_format_raises():
    with pytest.raises(ValueError, match="Unsupported output format"):
        build_writer(OutputConfig(format="potato", path="."))


# ---------------------------------------------------------------- stdlib formats

def test_csv_round_trip(tmp_path):
    w = build_writer(OutputConfig(format="csv", path=str(tmp_path)))
    paths = w.write_table(_table(), _rows())
    assert len(paths) == 1
    with open(paths[0], newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 3
    assert rows[0]["email"] == "a@a.com"


def test_tsv_uses_tab_delimiter(tmp_path):
    w = build_writer(OutputConfig(format="tsv", path=str(tmp_path)))
    paths = w.write_table(_table(), _rows())
    text = Path(paths[0]).read_text(encoding="utf-8")
    assert "\t" in text.splitlines()[0]
    assert "," not in text.splitlines()[0]   # no commas in headers
    assert paths[0].endswith(".tsv")


def test_psv_uses_pipe_delimiter(tmp_path):
    w = build_writer(OutputConfig(format="psv", path=str(tmp_path)))
    paths = w.write_table(_table(), _rows())
    text = Path(paths[0]).read_text(encoding="utf-8")
    assert "|" in text.splitlines()[0]


def test_csv_custom_delimiter_via_options(tmp_path):
    w = build_writer(OutputConfig(format="csv", path=str(tmp_path),
                                  options={"delimiter": ";"}))
    paths = w.write_table(_table(), _rows())
    assert ";" in Path(paths[0]).read_text(encoding="utf-8").splitlines()[0]


def test_ndjson_one_record_per_line(tmp_path):
    w = build_writer(OutputConfig(format="ndjson", path=str(tmp_path)))
    paths = w.write_table(_table(), _rows())
    lines = [json.loads(ln) for ln in Path(paths[0]).read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 3
    assert lines[0]["email"] == "a@a.com"


def test_json_array_single_document(tmp_path):
    w = build_writer(OutputConfig(format="json_array", path=str(tmp_path)))
    paths = w.write_table(_table(), _rows())
    doc = json.loads(Path(paths[0]).read_text(encoding="utf-8"))
    assert isinstance(doc, list)
    assert len(doc) == 3


def test_xml_writer_root_and_row_tags(tmp_path):
    w = build_writer(OutputConfig(format="xml", path=str(tmp_path),
                                  options={"root_tag": "customers", "row_tag": "customer"}))
    paths = w.write_table(_table(), _rows())
    tree = ET.parse(paths[0])
    root = tree.getroot()
    assert root.tag == "customers"
    assert [c.tag for c in root] == ["customer", "customer", "customer"]
    assert root[0].find("email").text == "a@a.com"


def test_fixed_width_columns_padded(tmp_path):
    w = build_writer(OutputConfig(
        format="fixed_width",
        path=str(tmp_path),
        options={
            "widths": {"id": 4, "email": 15, "signup": 10, "active": 6, "balance": 8},
        },
    ))
    paths = w.write_table(_table(), _rows())
    line = Path(paths[0]).read_text(encoding="utf-8").splitlines()[0]
    assert len(line) == 4 + 15 + 10 + 6 + 8  # widths sum
    assert line.startswith("1   ")           # id left-padded to 4 chars


def test_fixed_width_missing_width_raises(tmp_path):
    w = build_writer(OutputConfig(format="fixed_width", path=str(tmp_path)))
    with pytest.raises(ValueError, match="requires a width"):
        w.write_table(_table(), _rows())


def test_csv_partition_size_splits_files(tmp_path):
    w = build_writer(OutputConfig(format="csv", path=str(tmp_path), partition_size=2))
    paths = w.write_table(_table(), _rows())
    assert len(paths) == 2     # 3 rows / batch 2 -> 2 files


# ---------------------------------------------------------------- pyarrow

@pytest.mark.skipif(not _has("pyarrow"), reason="pyarrow not installed")
def test_parquet_round_trip(tmp_path):
    import pyarrow.parquet as pq
    w = build_writer(OutputConfig(format="parquet", path=str(tmp_path)))
    paths = w.write_table(_table(), _rows())
    tbl = pq.read_table(paths[0])
    assert tbl.num_rows == 3
    assert set(tbl.column_names) == {"id", "email", "signup", "active", "balance"}


@pytest.mark.skipif(not _has("pyarrow"), reason="pyarrow not installed")
def test_orc_round_trip(tmp_path):
    import pyarrow.orc as orc
    w = build_writer(OutputConfig(format="orc", path=str(tmp_path)))
    paths = w.write_table(_table(), _rows())
    tbl = orc.read_table(paths[0])
    assert tbl.num_rows == 3


@pytest.mark.skipif(not _has("pyarrow"), reason="pyarrow not installed")
def test_feather_round_trip(tmp_path):
    import pyarrow.feather as feather
    w = build_writer(OutputConfig(format="feather", path=str(tmp_path)))
    paths = w.write_table(_table(), _rows())
    tbl = feather.read_table(paths[0])
    assert tbl.num_rows == 3


# ---------------------------------------------------------------- optional deps

@pytest.mark.skipif(not _has("fastavro"), reason="fastavro not installed")
def test_avro_round_trip(tmp_path):
    import fastavro
    w = build_writer(OutputConfig(format="avro", path=str(tmp_path)))
    paths = w.write_table(_table(), _rows())
    with open(paths[0], "rb") as fh:
        records = list(fastavro.reader(fh))
    assert len(records) == 3
    assert records[0]["email"] == "a@a.com"


def test_avro_missing_dep_message(tmp_path, monkeypatch):
    if _has("fastavro"):
        pytest.skip("fastavro is installed; this test only validates the error path")
    with pytest.raises(RuntimeError, match="fastavro"):
        build_writer(OutputConfig(format="avro", path=str(tmp_path)))


@pytest.mark.skipif(not (_has("deltalake") and _has("pyarrow")),
                    reason="deltalake not installed")
def test_delta_round_trip(tmp_path):
    from deltalake import DeltaTable
    w = build_writer(OutputConfig(format="delta", path=str(tmp_path)))
    files = w.write_table(_table(), _rows())
    assert files  # at least the parquet parts + _delta_log
    dt = DeltaTable(str(tmp_path / "customer"))
    tbl = dt.to_pyarrow_table()
    assert tbl.num_rows == 3


@pytest.mark.skipif(not _has("openpyxl"), reason="openpyxl not installed")
def test_excel_round_trip(tmp_path):
    from openpyxl import load_workbook
    w = build_writer(OutputConfig(format="xlsx", path=str(tmp_path)))
    paths = w.write_table(_table(), _rows())
    wb = load_workbook(paths[0], read_only=True)
    ws = wb["customer"]
    rows = list(ws.iter_rows(values_only=True))
    assert rows[0] == ("id", "email", "signup", "active", "balance")
    assert len(rows) == 4   # header + 3
