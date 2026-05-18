"""Configuration schema — dataclasses that mirror the YAML/JSON config shape.

The schema is intentionally permissive in its `params` bag so new generator types
can be added without changing the schema layer. Each generator is responsible
for validating its own parameters at construction time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class OutputConfig:
    format: str = "parquet"               # see writers.factory for the full list
    path: str = "./out"
    partition_size: Optional[int] = None  # rows per file; None = single file per table
    compression: Optional[str] = None     # codec for parquet/avro/orc (snappy, gzip, zstd, ...)
    include_headers: bool = True          # CSV / TSV / Excel only
    overwrite: bool = True
    # Format-specific tunables; consumed by the matching writer.
    # Examples:
    #   csv: {"delimiter": "|"}, tsv: {"quoting": "minimal"}
    #   xml: {"root_tag": "rows", "row_tag": "row"}
    #   fixed_width: {"widths": {"id": 10, "name": 40}, "pad": " "}
    #   delta: {"mode": "overwrite", "partition_by": ["country_code"]}
    #   avro: {"schema_name": "Customer", "namespace": "com.acme"}
    options: dict[str, Any] = field(default_factory=dict)


@dataclass
class Defaults:
    rows: int = 1000
    locale: str = "en_US"
    seed: Optional[int] = None
    null_probability: float = 0.0


@dataclass
class ProjectConfig:
    name: str = "synthgen-project"
    description: str = ""
    output: OutputConfig = field(default_factory=OutputConfig)


@dataclass
class ColumnConfig:
    name: str
    generator: str
    type: str = "string"                  # logical type hint: string|integer|decimal|date|timestamp|boolean
    primary_key: bool = False
    unique: bool = False
    nullable: bool = False
    null_probability: float = 0.0
    description: str = ""
    params: dict[str, Any] = field(default_factory=dict)


@dataclass
class TableConfig:
    name: str
    columns: list[ColumnConfig] = field(default_factory=list)
    rows: Optional[int] = None
    description: str = ""
    tags: list[str] = field(default_factory=list)


@dataclass
class RelationshipConfig:
    parent: str
    child: str
    type: str = "one_to_many"             # one_to_one | one_to_many | many_to_many
    on: dict[str, str] = field(default_factory=dict)  # {"parent": "col", "child": "col"}


@dataclass
class RootConfig:
    project: ProjectConfig = field(default_factory=ProjectConfig)
    defaults: Defaults = field(default_factory=Defaults)
    tables: list[TableConfig] = field(default_factory=list)
    relationships: list[RelationshipConfig] = field(default_factory=list)

    def table_map(self) -> dict[str, TableConfig]:
        return {t.name: t for t in self.tables}
