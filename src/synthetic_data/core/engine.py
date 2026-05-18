"""GenerationEngine — orchestrates building rows for every table.

Responsibilities:
  - Topologically order tables.
  - Build a per-table list of (column, generator) pairs.
  - Drive row-by-row generation, threading a shared GenerationContext so that
    FK and composite generators can see prior columns and prior tables.
  - Enforce nullability and uniqueness.
  - Hand finished tables to the writer layer.

Designed so callers can also invoke it programmatically (engine.run()) or
iterate per-table for streaming use cases.
"""

from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Iterator, Optional

from faker import Faker

from synthetic_data.config.schema import ColumnConfig, RootConfig, TableConfig
from synthetic_data.core.relationships import resolve_generation_order
from synthetic_data.generators.base import (
    GenerationContext,
    build_generator,
)


log = logging.getLogger("synthgen.engine")


@dataclass
class TableResult:
    name: str
    rows_generated: int
    duration_seconds: float
    output_files: list[str] = field(default_factory=list)
    columns: list[str] = field(default_factory=list)


@dataclass
class GenerationResult:
    run_id: str
    started_at: str
    finished_at: str
    duration_seconds: float
    seed: Optional[int]
    tables: list[TableResult] = field(default_factory=list)
    config_path: Optional[str] = None


class GenerationEngine:
    def __init__(
        self,
        config: RootConfig,
        *,
        seed: Optional[int] = None,
        row_overrides: Optional[dict[str, int]] = None,
        retain_rows_in_memory: bool = True,
    ) -> None:
        """
        Args:
            config: parsed RootConfig.
            seed: overrides config.defaults.seed if provided.
            row_overrides: per-table row-count overrides {"customer": 1000}.
            retain_rows_in_memory: keep generated rows on GenerationContext so
                FK generators in downstream tables can sample them. Disable
                only if no FK dependencies exist (very large datasets).
        """
        self.config = config
        self.seed = seed if seed is not None else config.defaults.seed
        self.row_overrides = row_overrides or {}
        self.retain_rows_in_memory = retain_rows_in_memory

        self.rng = random.Random(self.seed)
        self.faker = Faker(locale=config.defaults.locale)
        if self.seed is not None:
            Faker.seed(self.seed)
        self.context = GenerationContext(rng=self.rng, faker=self.faker)

    # ------------------------------------------------------------------ API

    def planned_order(self, only: Optional[Iterable[str]] = None) -> list[str]:
        return resolve_generation_order(self.config, only=only)

    def rows_for(self, table: TableConfig) -> int:
        if table.name in self.row_overrides:
            return int(self.row_overrides[table.name])
        if table.rows is not None:
            return int(table.rows)
        return int(self.config.defaults.rows)

    def generate_table(self, table: TableConfig) -> Iterator[dict]:
        """Yield rows for `table` one at a time. Updates `self.context.produced`."""
        target = self.rows_for(table)
        self.context.table_name = table.name
        if self.retain_rows_in_memory:
            self.context.produced.setdefault(table.name, [])

        cols = table.columns
        generators = [
            (c, build_generator(c.generator, c.name, c.params)) for c in cols
        ]
        seen_unique: dict[str, set] = {c.name: set() for c in cols if c.unique or c.primary_key}

        for idx in range(target):
            self.context.row_index = idx
            row: dict = {}
            self.context.extras["current_row"] = row
            for col, gen in generators:
                value = self._generate_value(col, gen, seen_unique)
                row[col.name] = value
            if self.retain_rows_in_memory:
                self.context.produced[table.name].append(row)
            yield row

    # --------------------------------------------------------------- internals

    def _generate_value(self, col: ColumnConfig, gen, seen_unique: dict[str, set]):
        p_null = col.null_probability or (
            self.config.defaults.null_probability if col.nullable else 0.0
        )
        if col.nullable and p_null > 0.0 and not col.primary_key and self.rng.random() < p_null:
            return None

        if not (col.unique or col.primary_key):
            return gen.generate(self.context)

        used = seen_unique[col.name]
        for _ in range(1000):
            v = gen.generate(self.context)
            if v not in used:
                used.add(v)
                return v
        raise RuntimeError(
            f"Could not produce a unique value for column '{col.name}' after 1000 attempts. "
            "Widen the generator's value space or relax the unique constraint."
        )

    # ------------------------------------------------------------------ run

    def run(
        self,
        writer,
        *,
        only: Optional[Iterable[str]] = None,
        dry_run: bool = False,
    ) -> GenerationResult:
        """End-to-end run.

        `writer` must implement `write_table(table_name, rows_iter, schema) -> list[str]`
        and return the list of written file paths.
        """
        from datetime import datetime, timezone
        from uuid import uuid4

        run_id = uuid4().hex[:12]
        started = datetime.now(timezone.utc)
        t0 = time.perf_counter()
        order = self.planned_order(only=only)
        log.info("Run %s starting: %d tables in order %s", run_id, len(order), order)

        results: list[TableResult] = []
        table_map = self.config.table_map()

        for name in order:
            table = table_map[name]
            tt0 = time.perf_counter()
            log.info("[%s] generating %d rows", name, self.rows_for(table))
            rows_iter = self.generate_table(table)

            if dry_run:
                count = sum(1 for _ in rows_iter)
                files: list[str] = []
            else:
                files = writer.write_table(table, rows_iter)
                count = self.rows_for(table)

            tt1 = time.perf_counter()
            results.append(TableResult(
                name=name,
                rows_generated=count,
                duration_seconds=round(tt1 - tt0, 3),
                output_files=[str(Path(f).as_posix()) for f in files],
                columns=[c.name for c in table.columns],
            ))
            log.info("[%s] done in %.2fs (files=%d)", name, tt1 - tt0, len(files))

        t1 = time.perf_counter()
        finished = datetime.now(timezone.utc)
        return GenerationResult(
            run_id=run_id,
            started_at=started.isoformat(),
            finished_at=finished.isoformat(),
            duration_seconds=round(t1 - t0, 3),
            seed=self.seed,
            tables=results,
        )
