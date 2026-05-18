"""Resolve table generation order from explicit relationships and FK columns.

Parent tables must be generated before children. The graph is built from:
  1. Explicit `relationships:` entries in the config (parent -> child).
  2. Implicit `foreign_key` generator columns (refs.table -> this table).

A topological sort produces a deterministic generation order. Cycles raise.
"""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Iterable

from synthetic_data.config.schema import RootConfig


class CycleError(ValueError):
    pass


def _build_edges(cfg: RootConfig) -> dict[str, set[str]]:
    """Return adjacency map: parent_table -> {child_tables}."""
    edges: dict[str, set[str]] = defaultdict(set)
    table_names = {t.name for t in cfg.tables}

    for rel in cfg.relationships:
        if rel.parent in table_names and rel.child in table_names:
            edges[rel.parent].add(rel.child)

    for t in cfg.tables:
        for col in t.columns:
            if col.generator in {"foreign_key", "fk"}:
                ref = col.params.get("references") or {}
                parent = ref.get("table") or col.params.get("table")
                if parent and parent in table_names and parent != t.name:
                    edges[parent].add(t.name)

    return edges


def resolve_generation_order(cfg: RootConfig, only: Iterable[str] | None = None) -> list[str]:
    """Topological order of table names.

    If `only` is provided, returns the subset in dependency order, but raises
    if a parent of a requested table is missing — generating a child without
    its parent would break FK resolution.
    """
    edges = _build_edges(cfg)
    all_tables = [t.name for t in cfg.tables]

    indeg: dict[str, int] = {n: 0 for n in all_tables}
    for _, children in edges.items():
        for c in children:
            indeg[c] = indeg.get(c, 0) + 1

    queue: deque[str] = deque([n for n in all_tables if indeg[n] == 0])
    order: list[str] = []
    while queue:
        n = queue.popleft()
        order.append(n)
        for c in sorted(edges.get(n, ())):
            indeg[c] -= 1
            if indeg[c] == 0:
                queue.append(c)

    if len(order) != len(all_tables):
        remaining = [n for n, d in indeg.items() if d > 0]
        raise CycleError(f"Cyclic table dependency detected among: {remaining}")

    if only is None:
        return order

    requested = set(only)
    unknown = requested - set(all_tables)
    if unknown:
        raise ValueError(f"Unknown tables requested: {sorted(unknown)}")

    # walk ancestors of requested tables; all must be in `only` to be safe
    reverse: dict[str, set[str]] = defaultdict(set)
    for p, cs in edges.items():
        for c in cs:
            reverse[c].add(p)

    needed: set[str] = set()
    stack = list(requested)
    while stack:
        n = stack.pop()
        if n in needed:
            continue
        needed.add(n)
        stack.extend(reverse.get(n, ()))

    missing_parents = needed - requested
    if missing_parents:
        raise ValueError(
            "Requested tables depend on parents not in the selection: "
            f"{sorted(missing_parents)}. Add them with --table or omit --table to generate all."
        )

    return [t for t in order if t in requested]
