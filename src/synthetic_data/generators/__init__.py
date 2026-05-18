"""Generator catalog and registry.

Importing this package side-effect-registers every built-in generator so they
become available by name in YAML configs.
"""

from synthetic_data.generators.base import (
    Generator,
    GenerationContext,
    register,
    get_generator_class,
    list_generators,
)

# eager imports register built-ins
from synthetic_data.generators import builtins  # noqa: F401

__all__ = [
    "Generator",
    "GenerationContext",
    "register",
    "get_generator_class",
    "list_generators",
]
