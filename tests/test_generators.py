import datetime as _dt
import random

import pytest

from synthetic_data.generators import GenerationContext, get_generator_class
from synthetic_data.generators.base import build_generator
from faker import Faker


def _ctx(seed=0):
    return GenerationContext(rng=random.Random(seed), faker=Faker())


def test_sequence_starts_and_steps():
    g = build_generator("sequence", "id", {"start": 100, "step": 5})
    ctx = _ctx()
    assert [g.generate(ctx) for _ in range(3)] == [100, 105, 110]


def test_integer_range_bounds():
    g = build_generator("integer", "n", {"min": 1, "max": 3})
    ctx = _ctx()
    vals = [g.generate(ctx) for _ in range(100)]
    assert all(1 <= v <= 3 for v in vals)


def test_decimal_precision():
    g = build_generator("decimal", "p", {"min": 0, "max": 10, "precision": 2})
    ctx = _ctx()
    v = g.generate(ctx)
    s = str(v)
    if "." in s:
        assert len(s.split(".")[1]) <= 2


def test_choice_uses_weights():
    g = build_generator("choice", "c", {"values": ["A", "B"], "weights": [1.0, 0.0]})
    ctx = _ctx()
    assert {g.generate(ctx) for _ in range(50)} == {"A"}


def test_choice_requires_values():
    with pytest.raises(ValueError):
        build_generator("choice", "c", {"values": []})


def test_regex_matches_simple_pattern():
    import re
    g = build_generator("regex", "x", {"pattern": "SKU-[A-Z]{3}-\\d{5}"})
    ctx = _ctx()
    v = g.generate(ctx)
    assert re.fullmatch(r"SKU-[A-Z]{3}-\d{5}", v)


def test_date_range_within_bounds():
    g = build_generator("date_range", "d", {"start": "2024-01-01", "end": "2024-01-31"})
    ctx = _ctx()
    v = g.generate(ctx)
    assert _dt.date(2024, 1, 1) <= v <= _dt.date(2024, 1, 31)


def test_boolean_probability_extremes():
    g = build_generator("boolean", "b", {"p_true": 1.0})
    ctx = _ctx()
    assert all(g.generate(ctx) for _ in range(50))
    g2 = build_generator("boolean", "b", {"p_true": 0.0})
    assert not any(g2.generate(ctx) for _ in range(50))


def test_unknown_generator():
    with pytest.raises(KeyError):
        get_generator_class("definitely_not_a_thing")


def test_foreign_key_requires_parent_data():
    g = build_generator("foreign_key", "fk",
                        {"references": {"table": "parent", "column": "id"}})
    ctx = _ctx()
    with pytest.raises(RuntimeError):
        g.generate(ctx)
    ctx.produced["parent"] = [{"id": 1}, {"id": 2}]
    assert g.generate(ctx) in {1, 2}


def test_composite_uses_current_row():
    g = build_generator("composite", "full", {"template": "{first} {last}"})
    ctx = _ctx()
    ctx.extras["current_row"] = {"first": "A", "last": "B"}
    assert g.generate(ctx) == "A B"
