# synthgen — Synthetic Data Generator for Databricks Migrations

`synthgen` is a configuration-driven synthetic data generator for **Databricks ingestion and migration pipeline validation**.  
You describe your domain (tables, columns, relationships) in YAML or JSON, and `synthgen` produces realistic, referentially-consistent test datasets in every file format a data engineer is likely to need — CSV, TSV, PSV, JSON (NDJSON or array), XML, fixed-width, Parquet, ORC, Avro, Delta Lake, Feather/Arrow IPC, and Excel.

It is built for data engineering teams who need to:

- Stand up isolated test environments for **ingestion pipelines** (raw → bronze).
- Validate **migration pipelines** (on-prem / legacy DWH → Databricks Lakehouse) before cutover.
- Generate realistic volumes (millions of rows) without leaking PII.
- Re-run the same generation deterministically (seeded) across environments.

---

## Highlights

| Pillar | How `synthgen` delivers |
|---|---|
| **Extensibility** | Plugin-style generator registry — drop a new `Generator` subclass and reference it by name in YAML. |
| **Flexibility** | Per-column generators, per-table row counts, nullability, uniqueness, FKs, locale, CLI overrides. |
| **Auditability** | Every run produces a JSON audit record (config snapshot, row counts, durations, file checksums, seed). |
| **Maintainability** | Clean layered architecture: `config → engine → generators → writers → reporting`. |
| **Scalability** | Streaming batch generation, partitioned Parquet output, deterministic seeding, table-parallel safe. |

---

## Install

```bash
pip install -e ".[all]"      # every format (pyarrow, deltalake, fastavro, openpyxl)
pip install -e ".[parquet]"  # parquet + orc + feather/arrow IPC
pip install -e ".[avro]"     # avro only
pip install -e ".[delta]"    # delta lake
pip install -e ".[excel]"    # xlsx
pip install -e .             # minimal — stdlib formats only (csv/tsv/psv/json/xml/fixed-width)
```

This exposes the `synthgen` CLI.

---

## Quick start

```bash
# 1. Scaffold an example CRM config
synthgen init --template crm --out my_crm.yaml

# 2. Validate it
synthgen validate -c my_crm.yaml

# 3. List the tables it will generate
synthgen list-tables -c my_crm.yaml

# 4. Generate all tables
synthgen generate -c my_crm.yaml -o ./out

# 5. Generate only specific tables
synthgen generate -c my_crm.yaml -o ./out --table customer --table sales

# 6. Override row counts and seed
synthgen generate -c my_crm.yaml -o ./out --rows customer=10000 --rows sales=50000 --seed 7
```

After a run you'll find:

```
out/
├── customer/customer.parquet
├── sales/sales.parquet
├── _reports/run_<id>.json          # audit record
└── _reports/run_<id>.md            # human-readable report
logs/synthgen_<id>.log              # full run log
```

---

## Configuration shape

```yaml
project:
  name: crm
  description: CRM test fixtures for Databricks migration
  output:
    format: parquet               # csv | json | parquet
    path: ./out
    partition_size: 100000        # optional batching

defaults:
  rows: 1000
  locale: en_US
  seed: 42

tables:
  - name: customer
    rows: 5000
    columns:
      - name: customer_id
        type: integer
        generator: sequence
        primary_key: true
        start: 1
      - name: email
        type: string
        generator: faker
        method: email
        unique: true
      - name: signup_date
        type: date
        generator: date_range
        start: "2020-01-01"
        end: "2025-12-31"

  - name: sales
    rows: 25000
    columns:
      - name: sale_id
        type: integer
        generator: sequence
      - name: customer_id
        type: integer
        generator: foreign_key
        references: { table: customer, column: customer_id }
      - name: amount
        type: decimal
        generator: numeric_range
        min: 10.0
        max: 5000.0
        precision: 2
      - name: status
        type: string
        generator: choice
        values: [NEW, PAID, REFUNDED, CANCELLED]
        weights: [0.4, 0.5, 0.05, 0.05]

relationships:
  - parent: customer
    child: sales
    type: one_to_many
    on: { parent: customer_id, child: customer_id }
```

See `examples/` for a full CRM example.

---

## Supported output formats

| Format | Aliases | Extension | Dependency | Notes |
|---|---|---|---|---|
| **CSV** | `csv` | `.csv` | stdlib | Configurable `delimiter`, `quotechar`, `quoting`. |
| **TSV** | `tsv` | `.tsv` | stdlib | Tab-separated; ideal for Hive / BigQuery loads. |
| **PSV** | `psv` | `.csv` | stdlib | Pipe-separated; alias for `csv` with `delimiter: \|`. |
| **NDJSON** | `json`, `jsonl`, `ndjson` | `.json` | stdlib | One record per line — Databricks Auto Loader default. |
| **JSON Array** | `json_array` | `.json` | stdlib | Single `[ ... ]` document; for APIs and config feeds. |
| **XML** | `xml` | `.xml` | stdlib | Legacy / EDI / SOAP ingestion. `root_tag` + `row_tag` options. |
| **Fixed-width** | `fixed_width`, `fixed`, `fixedwidth` | `.dat` | stdlib | Mainframe / COBOL copybook drop files. Requires column `width`. |
| **Parquet** | `parquet` | `.parquet` | `pyarrow` | Columnar, compressed (`snappy`, `gzip`, `zstd`). |
| **ORC** | `orc` | `.orc` | `pyarrow` | Columnar; common in Hive / Hadoop migrations. |
| **Feather / Arrow IPC** | `feather`, `arrow`, `ipc` | `.feather` | `pyarrow` | Zero-copy interop with pandas / Polars / R. |
| **Avro** | `avro` | `.avro` | `fastavro` | Row-based binary; Kafka / Confluent Schema Registry. Schema inferred from `column.type`. |
| **Delta Lake** | `delta`, `deltalake` | (directory) | `deltalake` | Databricks-native Lakehouse table; supports `mode`, `partition_by`. |
| **Excel** | `excel`, `xlsx` | `.xlsx` | `openpyxl` | Business-team fixtures. Each partition = a workbook. |

Switch formats at the command line:

```bash
synthgen generate -c crm.yaml -o out --format parquet
synthgen generate -c crm.yaml -o out --format delta
synthgen generate -c crm.yaml -o out --format avro
synthgen generate -c crm.yaml -o out --format xlsx
synthgen formats   # list every format synthgen knows about
```

Format-specific tunables go under `project.output.options` (or as bare top-level keys under `project.output`):

```yaml
project:
  output:
    format: delta
    path: ./out/lakehouse
    options:
      mode: overwrite
      partition_by: [country_code]

# fixed-width with per-column widths
project:
  output:
    format: fixed_width
    path: ./out/cobol_drop
    options:
      align: right
      widths:
        customer_id: 10
        first_name: 30
        last_name: 30

# XML
project:
  output:
    format: xml
    options: { root_tag: customers, row_tag: customer, pretty: true }
```

---

## Built-in generators

| Generator | Purpose |
|---|---|
| `sequence` | Auto-incrementing integer (great for surrogate keys) |
| `integer` | Random integer within `[min, max]` |
| `numeric_range` / `decimal` | Random float/decimal with precision |
| `boolean` | True/false with configurable probability |
| `string` | Fixed pattern, regex, or length-bounded random |
| `faker` | Any [Faker](https://faker.readthedocs.io/) provider method |
| `choice` | Pick from a list (optionally weighted) |
| `date_range` / `datetime_range` | Random date/timestamp within a window |
| `foreign_key` | Reference another table's column with cardinality control |
| `composite` | Concatenate other column values (eg, `first_name + last_name`) |
| `constant` | Fixed value (useful for tenant_id, source_system, etc) |
| `null` | Always null (placeholder column) |

### Registering custom generators

```python
# my_plugin.py
from synthetic_data.generators import Generator, register

@register("zipcode_us")
class ZipcodeUS(Generator):
    def generate(self, ctx):
        return f"{self.faker.random_int(10000, 99999):05d}"
```

Reference it in YAML as `generator: zipcode_us`. Point `synthgen` at it with `--plugin my_plugin`.

---

## Logs & Reports

Every run emits:

- **`logs/synthgen_<run_id>.log`** — full structured log (DEBUG to file, INFO to console).
- **`_reports/run_<run_id>.json`** — machine-readable audit: config hash, seed, row counts per table, output paths, file sizes, file SHA-256, durations, environment, generator versions.
- **`_reports/run_<run_id>.md`** — human-readable summary for code reviews / change tickets.

The audit record is your trail for migration sign-off — attach it to your Databricks ingestion validation evidence.

---

## CLI reference

```
synthgen init        --template <name> --out <path>          # scaffold a config
synthgen validate    -c <config>                             # validate config schema
synthgen list-tables -c <config>                             # show tables + generation order
synthgen inspect     -c <config> --table <name> [--rows N]   # dry-run preview
synthgen generators                                          # list registered generators
synthgen formats                                             # list output formats
synthgen generate    -c <config> -o <output> [options]       # generate datasets
```

Common `generate` options:

```
--table NAME         (repeatable) only generate the named tables
--rows TABLE=N       (repeatable) override row count for a table
--seed N             override global seed
--format FORMAT      see `synthgen formats` (csv|tsv|json|json_array|xml|fixed_width|
                     parquet|orc|feather|avro|delta|xlsx|...)
--plugin MODULE      load custom generators
--dry-run            generate but do not write files
--quiet              suppress console logging
```

---

## Architecture

```
   YAML / JSON config
        │
        ▼
 ┌──────────────┐    ┌───────────────────┐    ┌──────────────────┐
 │ ConfigLoader │───▶│ RelationshipGraph │───▶│ GenerationEngine │
 └──────────────┘    │ (topological)     │    └────────┬─────────┘
                     └───────────────────┘             │
                                                       ▼
                                            ┌─────────────────────┐
                                            │ Generator Registry  │
                                            │ (sequence, faker,   │
                                            │  fk, custom plugins)│
                                            └────────┬────────────┘
                                                     │
                                                     ▼
                                             ┌───────────────┐
                                             │  Writers      │
                                             │  csv/json/    │
                                             │  parquet      │
                                             └────┬──────────┘
                                                  │
                                                  ▼
                                          ┌──────────────────┐
                                          │ Audit & Report   │
                                          └──────────────────┘
```

---

## Testing

```bash
pip install -e ".[dev]"
pytest -q
```

---

## License

MIT

## Related projects

- [Data Validation Framework](https://github.com/anandtopu/data-validation-framework): validate and reconcile data migrations
