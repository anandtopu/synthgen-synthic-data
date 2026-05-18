"""End-to-end smoke test — generate a small CRM dataset to CSV."""

from __future__ import annotations

import csv
import textwrap
from pathlib import Path

from synthetic_data.config.loader import load_config
from synthetic_data.core.engine import GenerationEngine
from synthetic_data.reporting import build_audit_record, write_audit_record, render_markdown_report
from synthetic_data.writers import build_writer


def _cfg_file(tmp_path: Path) -> Path:
    out_dir = (tmp_path / "out").as_posix()
    cfg_text = textwrap.dedent(f"""
        project:
          name: smoke
          output:
            format: csv
            path: {out_dir}
        defaults:
          seed: 1
          rows: 10
        tables:
          - name: customer
            rows: 8
            columns:
              - name: customer_id
                type: integer
                generator: sequence
                primary_key: true
              - name: first_name
                type: string
                generator: faker
                method: first_name
              - name: email
                type: string
                generator: faker
                method: email
                unique: true
              - name: country
                type: string
                generator: choice
                values: [US, IN, DE]
              - name: signup
                type: date
                generator: date_range
                start: "2024-01-01"
                end: "2024-12-31"
          - name: sales
            rows: 20
            columns:
              - name: sale_id
                type: integer
                generator: sequence
                primary_key: true
              - name: customer_id
                type: integer
                generator: foreign_key
                references:
                  table: customer
                  column: customer_id
              - name: amount
                type: decimal
                generator: numeric_range
                min: 1.0
                max: 100.0
                precision: 2
        relationships:
          - parent: customer
            child: sales
            on:
              parent: customer_id
              child: customer_id
    """)
    p = tmp_path / "cfg.yaml"
    p.write_text(cfg_text, encoding="utf-8")
    return p


def test_end_to_end_csv(tmp_path):
    cfg_path = _cfg_file(tmp_path)
    cfg = load_config(cfg_path)
    writer = build_writer(cfg.project.output)
    engine = GenerationEngine(cfg)
    result = engine.run(writer)

    assert {t.name for t in result.tables} == {"customer", "sales"}
    customer = next(t for t in result.tables if t.name == "customer")
    sales = next(t for t in result.tables if t.name == "sales")
    assert customer.rows_generated == 8
    assert sales.rows_generated == 20
    assert len(customer.output_files) == 1
    assert len(sales.output_files) == 1

    # verify customers exist and FK constraint holds
    cust_path = Path(customer.output_files[0])
    with cust_path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    customer_ids = {r["customer_id"] for r in rows}
    assert len(customer_ids) == 8

    sales_path = Path(sales.output_files[0])
    with sales_path.open(newline="", encoding="utf-8") as fh:
        sales_rows = list(csv.DictReader(fh))
    assert all(r["customer_id"] in customer_ids for r in sales_rows)

    # email uniqueness
    emails = {r["email"] for r in rows}
    assert len(emails) == 8

    # audit + markdown report should land under _reports/
    record = build_audit_record(
        result=result, config=cfg,
        config_path=str(cfg_path), log_path=None,
    )
    audit_path = write_audit_record(record, cfg.project.output.path)
    md_path = render_markdown_report(record, cfg.project.output.path)
    assert audit_path.exists()
    assert md_path.exists()
    assert record["totals"]["rows"] == 28
