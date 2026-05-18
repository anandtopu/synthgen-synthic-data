import pytest

from synthetic_data.config.schema import (
    ColumnConfig,
    RelationshipConfig,
    RootConfig,
    TableConfig,
)
from synthetic_data.core.relationships import CycleError, resolve_generation_order


def _table(name, *cols):
    return TableConfig(name=name, columns=list(cols))


def _col(name, generator="sequence", **params):
    return ColumnConfig(name=name, generator=generator, params=params)


def test_simple_parent_first():
    cfg = RootConfig(
        tables=[
            _table("child", _col("id"), _col("p_id", "foreign_key",
                                              references={"table": "parent", "column": "id"})),
            _table("parent", _col("id")),
        ],
    )
    assert resolve_generation_order(cfg) == ["parent", "child"]


def test_explicit_relationship_ordering():
    cfg = RootConfig(
        tables=[_table("a", _col("id")), _table("b", _col("id"))],
        relationships=[RelationshipConfig(parent="a", child="b",
                                          on={"parent": "id", "child": "id"})],
    )
    assert resolve_generation_order(cfg) == ["a", "b"]


def test_cycle_detected():
    cfg = RootConfig(
        tables=[
            _table("a", _col("id"), _col("b_id", "foreign_key",
                                          references={"table": "b", "column": "id"})),
            _table("b", _col("id"), _col("a_id", "foreign_key",
                                          references={"table": "a", "column": "id"})),
        ],
    )
    with pytest.raises(CycleError):
        resolve_generation_order(cfg)


def test_only_subset_must_include_parents():
    cfg = RootConfig(
        tables=[
            _table("parent", _col("id")),
            _table("child", _col("id"), _col("p_id", "foreign_key",
                                              references={"table": "parent", "column": "id"})),
        ],
    )
    with pytest.raises(ValueError):
        resolve_generation_order(cfg, only=["child"])
    assert resolve_generation_order(cfg, only=["parent", "child"]) == ["parent", "child"]
