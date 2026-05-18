"""synthgen — configuration-driven synthetic data generator for Databricks pipelines."""

__version__ = "0.1.0"

from synthetic_data.core.engine import GenerationEngine
from synthetic_data.config.loader import load_config
from synthetic_data.generators.base import Generator, register

__all__ = ["GenerationEngine", "load_config", "Generator", "register", "__version__"]
