"""synthgen CLI — entry point for end users.

    synthgen generate    -c config.yaml -o out/
    synthgen validate    -c config.yaml
    synthgen list-tables -c config.yaml
    synthgen inspect     -c config.yaml --table customer --rows 5
    synthgen init        --template crm --out my_crm.yaml
    synthgen generators
"""

from __future__ import annotations

import importlib
import json
import logging
import sys
from pathlib import Path
from typing import Optional
from uuid import uuid4

import click

from synthetic_data import __version__
from synthetic_data.config.loader import ConfigError, load_config
from synthetic_data.config.schema import OutputConfig
from synthetic_data.core.engine import GenerationEngine
from synthetic_data.core.relationships import resolve_generation_order
from synthetic_data.examples import write_template
from synthetic_data.generators import list_generators
from synthetic_data.reporting import (
    build_audit_record,
    print_console_summary,
    render_markdown_report,
    write_audit_record,
)
from synthetic_data.utils.logger import configure_logging
from synthetic_data.writers import build_writer, supported_formats

log = logging.getLogger("synthgen.cli")


def _load_plugins(plugins: tuple[str, ...]) -> None:
    for mod in plugins:
        try:
            importlib.import_module(mod)
            log.info("Loaded plugin module '%s'", mod)
        except ImportError as e:
            raise click.ClickException(f"Could not import plugin '{mod}': {e}") from e


def _parse_rows_override(values: tuple[str, ...]) -> dict[str, int]:
    out: dict[str, int] = {}
    for v in values:
        if "=" not in v:
            raise click.BadParameter(f"--rows expects TABLE=N, got '{v}'")
        table, n = v.split("=", 1)
        try:
            out[table.strip()] = int(n)
        except ValueError as e:
            raise click.BadParameter(f"--rows N must be an integer, got '{n}'") from e
    return out


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, prog_name="synthgen")
def main() -> None:
    """Synthetic data generator for Databricks ingestion & migration pipelines."""


# ---------------------------------------------------------------- generate

@main.command()
@click.option("-c", "--config", "config_path", required=True, type=click.Path(exists=True, dir_okay=False),
              help="YAML/JSON config file describing tables, columns, relationships.")
@click.option("-o", "--output", "output_path", default=None,
              help="Output directory (overrides project.output.path).")
@click.option("-f", "--format", "fmt", default=None,
              help="Output format (overrides project.output.format). "
                   "Run `synthgen formats` to see the full list.")
@click.option("--table", "tables", multiple=True, help="Only generate this table (repeatable).")
@click.option("--rows", "rows_overrides", multiple=True, metavar="TABLE=N",
              help="Override rows for a table (repeatable). e.g. --rows customer=10000")
@click.option("--seed", type=int, default=None, help="Override the random seed.")
@click.option("--partition-size", type=int, default=None,
              help="Rows per output file (enables file-per-batch).")
@click.option("--plugin", "plugins", multiple=True, help="Python module(s) to import (custom generators).")
@click.option("--dry-run", is_flag=True, help="Generate rows but do not write files.")
@click.option("--quiet", is_flag=True, help="Suppress console logging (file log still written).")
def generate(config_path, output_path, fmt, tables, rows_overrides, seed,
             partition_size, plugins, dry_run, quiet) -> None:
    """Generate synthetic data per the config."""
    _load_plugins(plugins)

    run_id = uuid4().hex[:12]
    log_path = configure_logging(run_id, quiet=quiet)

    try:
        cfg = load_config(config_path)
    except ConfigError as e:
        raise click.ClickException(f"Config error: {e}") from e

    # apply CLI overrides to the in-memory config
    if output_path:
        cfg.project.output.path = output_path
    if fmt:
        cfg.project.output.format = fmt
    if partition_size is not None:
        cfg.project.output.partition_size = partition_size

    row_overrides = _parse_rows_override(rows_overrides)

    log.info("synthgen %s starting run %s", __version__, run_id)
    log.info("Config: %s", config_path)
    log.info("Output: %s (format=%s)", cfg.project.output.path, cfg.project.output.format)

    writer = build_writer(cfg.project.output)
    engine = GenerationEngine(cfg, seed=seed, row_overrides=row_overrides)

    only = list(tables) if tables else None
    result = engine.run(writer, only=only, dry_run=dry_run)
    result.config_path = str(Path(config_path).as_posix())

    record = build_audit_record(
        result=result,
        config=cfg,
        config_path=str(Path(config_path).as_posix()),
        log_path=str(Path(log_path).as_posix()),
    )
    audit_path = write_audit_record(record, cfg.project.output.path)
    md_path = render_markdown_report(record, cfg.project.output.path)
    log.info("Audit:  %s", audit_path.as_posix())
    log.info("Report: %s", md_path.as_posix())

    print_console_summary(record)


# ---------------------------------------------------------------- validate

@main.command()
@click.option("-c", "--config", "config_path", required=True, type=click.Path(exists=True, dir_okay=False))
@click.option("--plugin", "plugins", multiple=True)
def validate(config_path, plugins) -> None:
    """Validate the config file and report any errors."""
    _load_plugins(plugins)
    try:
        cfg = load_config(config_path)
    except ConfigError as e:
        click.echo(f"INVALID: {e}", err=True)
        sys.exit(2)

    order = resolve_generation_order(cfg)
    click.echo(f"OK: {len(cfg.tables)} tables, {len(cfg.relationships)} relationships")
    click.echo(f"Generation order: {' -> '.join(order)}")


# ----------------------------------------------------------- list-tables

@main.command(name="list-tables")
@click.option("-c", "--config", "config_path", required=True, type=click.Path(exists=True, dir_okay=False))
def list_tables(config_path) -> None:
    """Print the tables (in generation order) declared in the config."""
    cfg = load_config(config_path)
    order = resolve_generation_order(cfg)
    table_map = cfg.table_map()
    for i, name in enumerate(order, 1):
        t = table_map[name]
        click.echo(f"{i:>2}. {name}  ({len(t.columns)} cols, rows={t.rows or cfg.defaults.rows})")


# ---------------------------------------------------------------- inspect

@main.command()
@click.option("-c", "--config", "config_path", required=True, type=click.Path(exists=True, dir_okay=False))
@click.option("--table", "table_name", required=True)
@click.option("--rows", "rows", type=int, default=5, show_default=True)
@click.option("--seed", type=int, default=None)
@click.option("--plugin", "plugins", multiple=True)
def inspect(config_path, table_name, rows, seed, plugins) -> None:
    """Dry-run preview of N rows for a single table (no files written)."""
    _load_plugins(plugins)
    cfg = load_config(config_path)
    if table_name not in cfg.table_map():
        raise click.ClickException(f"Unknown table: {table_name}")
    engine = GenerationEngine(cfg, seed=seed, row_overrides={table_name: rows})

    order = resolve_generation_order(cfg, only=[table_name])
    table_map = cfg.table_map()
    for name in order:
        for _ in engine.generate_table(table_map[name]):
            pass  # populate context for FK chains

    sample = engine.context.produced.get(table_name, [])[:rows]
    click.echo(json.dumps(sample, indent=2, default=str))


# ---------------------------------------------------------------- init

@main.command()
@click.option("--template", default="crm", show_default=True, help="Template name (currently: crm).")
@click.option("--out", "out_path", required=True, type=click.Path(dir_okay=False))
def init(template, out_path) -> None:
    """Scaffold a starter config from a built-in template."""
    path = write_template(template, out_path)
    click.echo(f"Wrote template '{template}' to {path}")


# ---------------------------------------------------------------- generators

@main.command()
@click.option("--plugin", "plugins", multiple=True)
def generators(plugins) -> None:
    """List all registered generators (built-ins + plugins)."""
    _load_plugins(plugins)
    for name in list_generators():
        click.echo(name)


@main.command()
def formats() -> None:
    """List output formats supported by synthgen."""
    for name in supported_formats():
        click.echo(name)


if __name__ == "__main__":  # pragma: no cover
    main()
