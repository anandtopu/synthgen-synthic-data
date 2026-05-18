"""Load YAML/JSON config files into the typed RootConfig dataclass tree.

Anything that is not a recognised schema field is captured into `params` on
the column so that generators can read their own parameters from there.
This keeps the schema stable while the generator catalog grows.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from synthetic_data.config.schema import (
    ColumnConfig,
    Defaults,
    OutputConfig,
    ProjectConfig,
    RelationshipConfig,
    RootConfig,
    TableConfig,
)

_KNOWN_COLUMN_KEYS = {
    "name", "generator", "type", "primary_key", "unique",
    "nullable", "null_probability", "description",
}


class ConfigError(ValueError):
    """Raised when a config file is structurally invalid."""


def _read_file(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    suffix = path.suffix.lower()
    if suffix in {".yaml", ".yml"}:
        return yaml.safe_load(text) or {}
    if suffix == ".json":
        return json.loads(text)
    # autodetect
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return yaml.safe_load(text) or {}


_OUTPUT_KNOWN = {
    "format", "path", "partition_size", "compression",
    "include_headers", "overwrite", "options",
}


def _parse_output(d: dict[str, Any]) -> OutputConfig:
    # Anything not in the known set spills into options — easier YAML for
    # one-off knobs like delimiter or root_tag without nesting under options.
    options = dict(d.get("options") or {})
    for k, v in d.items():
        if k not in _OUTPUT_KNOWN:
            options[k] = v
    return OutputConfig(
        format=d.get("format", "parquet"),
        path=d.get("path", "./out"),
        partition_size=d.get("partition_size"),
        compression=d.get("compression"),
        include_headers=d.get("include_headers", True),
        overwrite=d.get("overwrite", True),
        options=options,
    )


def _parse_project(d: dict[str, Any]) -> ProjectConfig:
    return ProjectConfig(
        name=d.get("name", "synthgen-project"),
        description=d.get("description", ""),
        output=_parse_output(d.get("output", {}) or {}),
    )


def _parse_defaults(d: dict[str, Any]) -> Defaults:
    return Defaults(
        rows=d.get("rows", 1000),
        locale=d.get("locale", "en_US"),
        seed=d.get("seed"),
        null_probability=d.get("null_probability", 0.0),
    )


def _parse_column(d: dict[str, Any]) -> ColumnConfig:
    if "name" not in d:
        raise ConfigError(f"Column missing 'name': {d}")
    if "generator" not in d:
        raise ConfigError(f"Column '{d['name']}' missing 'generator'")
    params = {k: v for k, v in d.items() if k not in _KNOWN_COLUMN_KEYS}
    return ColumnConfig(
        name=d["name"],
        generator=d["generator"],
        type=d.get("type", "string"),
        primary_key=d.get("primary_key", False),
        unique=d.get("unique", False),
        nullable=d.get("nullable", False),
        null_probability=d.get("null_probability", 0.0),
        description=d.get("description", ""),
        params=params,
    )


def _parse_table(d: dict[str, Any]) -> TableConfig:
    if "name" not in d:
        raise ConfigError(f"Table missing 'name': {d}")
    cols_raw = d.get("columns", []) or []
    if not cols_raw:
        raise ConfigError(f"Table '{d['name']}' has no columns")
    return TableConfig(
        name=d["name"],
        rows=d.get("rows"),
        description=d.get("description", ""),
        tags=list(d.get("tags", []) or []),
        columns=[_parse_column(c) for c in cols_raw],
    )


def _parse_relationship(d: dict[str, Any]) -> RelationshipConfig:
    for k in ("parent", "child"):
        if k not in d:
            raise ConfigError(f"Relationship missing '{k}': {d}")
    # YAML 1.1 parses bare `on:` as boolean True — accept either form.
    on = d.get("on")
    if on is None:
        on = d.get(True)
    on = on or {}
    if "parent" not in on or "child" not in on:
        raise ConfigError(
            f"Relationship {d['parent']}->{d['child']} missing 'on.parent' and 'on.child' "
            "(tip: quote the key as \"on\" to avoid YAML 1.1 boolean interpretation)"
        )
    return RelationshipConfig(
        parent=d["parent"],
        child=d["child"],
        type=d.get("type", "one_to_many"),
        on={"parent": on["parent"], "child": on["child"]},
    )


def load_config(path: str | Path) -> RootConfig:
    """Load a config file and return a validated RootConfig."""
    p = Path(path)
    if not p.exists():
        raise ConfigError(f"Config file not found: {p}")
    raw = _read_file(p)
    if not isinstance(raw, dict):
        raise ConfigError(f"Config root must be a mapping, got {type(raw).__name__}")

    cfg = RootConfig(
        project=_parse_project(raw.get("project", {}) or {}),
        defaults=_parse_defaults(raw.get("defaults", {}) or {}),
        tables=[_parse_table(t) for t in (raw.get("tables", []) or [])],
        relationships=[_parse_relationship(r) for r in (raw.get("relationships", []) or [])],
    )
    _validate(cfg)
    return cfg


def _validate(cfg: RootConfig) -> None:
    if not cfg.tables:
        raise ConfigError("Config has no tables")
    names = [t.name for t in cfg.tables]
    if len(set(names)) != len(names):
        dupes = {n for n in names if names.count(n) > 1}
        raise ConfigError(f"Duplicate table names: {sorted(dupes)}")
    table_map = cfg.table_map()
    for t in cfg.tables:
        col_names = [c.name for c in t.columns]
        if len(set(col_names)) != len(col_names):
            raise ConfigError(f"Duplicate columns in table '{t.name}'")
    for r in cfg.relationships:
        if r.parent not in table_map:
            raise ConfigError(f"Relationship references unknown parent table: {r.parent}")
        if r.child not in table_map:
            raise ConfigError(f"Relationship references unknown child table: {r.child}")
