"""Base Generator interface + registry.

Extending the tool means subclassing `Generator`, decorating it with
`@register("my_name")`, and referencing `generator: my_name` in YAML.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

try:
    from faker import Faker
except ImportError:  # pragma: no cover - hard dep but defensive
    Faker = None  # type: ignore


_REGISTRY: dict[str, type["Generator"]] = {}


def register(name: str) -> Callable[[type["Generator"]], type["Generator"]]:
    """Class decorator that registers a generator under `name`."""

    def _decorator(cls: type["Generator"]) -> type["Generator"]:
        if name in _REGISTRY and _REGISTRY[name] is not cls:
            raise ValueError(f"Generator '{name}' already registered to {_REGISTRY[name].__name__}")
        _REGISTRY[name] = cls
        cls.registered_name = name
        return cls

    return _decorator


def get_generator_class(name: str) -> type["Generator"]:
    if name not in _REGISTRY:
        raise KeyError(
            f"Unknown generator '{name}'. Available: {sorted(_REGISTRY)}"
        )
    return _REGISTRY[name]


def list_generators() -> list[str]:
    return sorted(_REGISTRY)


@dataclass
class GenerationContext:
    """Per-run shared state passed to every generator.

    - `rng`        : seeded `random.Random` for reproducibility.
    - `faker`      : seeded `Faker` instance.
    - `produced`   : table_name -> list[dict] already-generated rows (for FK lookups).
    - `row_index`  : current row being generated.
    - `table_name` : name of the table currently being generated.
    - `extras`     : free-form bag for plugins.
    """

    rng: random.Random
    faker: Any
    produced: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    row_index: int = 0
    table_name: str = ""
    extras: dict[str, Any] = field(default_factory=dict)


class Generator:
    """Base generator. Subclasses override `generate(ctx)`.

    Subclasses receive their parameters as kwargs in __init__ (sourced from
    the `params` bag on `ColumnConfig`). Validate strictly in __init__ so
    config errors surface before generation starts.
    """

    registered_name: str = ""  # set by @register

    def __init__(self, *, column_name: str, **params: Any) -> None:
        self.column_name = column_name
        self.params = params
        self.setup()

    def setup(self) -> None:
        """Hook for subclasses to validate params and precompute state."""

    def generate(self, ctx: GenerationContext) -> Any:  # pragma: no cover - abstract
        raise NotImplementedError

    # ---- helpers available to subclasses --------------------------------

    def _required(self, key: str) -> Any:
        if key not in self.params:
            raise ValueError(
                f"Generator '{self.registered_name}' on column '{self.column_name}' "
                f"requires parameter '{key}'"
            )
        return self.params[key]

    def _optional(self, key: str, default: Any = None) -> Any:
        return self.params.get(key, default)


def build_generator(generator_name: str, column_name: str, params: dict[str, Any]) -> Generator:
    cls = get_generator_class(generator_name)
    return cls(column_name=column_name, **params)
