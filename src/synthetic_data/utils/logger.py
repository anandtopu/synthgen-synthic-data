"""Structured logger setup.

- INFO level to console (with rich formatting if available).
- DEBUG level to a per-run log file under `logs/`.
- Returns the path of the log file so it can be referenced in audit reports.
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional


_FILE_FMT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
_CONSOLE_FMT = "%(asctime)s | %(levelname)-7s | %(message)s"


def configure_logging(
    run_id: str,
    log_dir: str | Path = "logs",
    *,
    console_level: int = logging.INFO,
    file_level: int = logging.DEBUG,
    quiet: bool = False,
) -> Path:
    """Configure root + synthgen loggers for one run.

    Returns the path of the log file created for this run.
    """
    root = logging.getLogger("synthgen")
    root.setLevel(logging.DEBUG)
    # purge any previous handlers (e.g. pytest reuse)
    for h in list(root.handlers):
        root.removeHandler(h)

    log_dir_p = Path(log_dir)
    log_dir_p.mkdir(parents=True, exist_ok=True)
    log_path = log_dir_p / f"synthgen_{run_id}.log"

    fh = RotatingFileHandler(log_path, maxBytes=25 * 1024 * 1024, backupCount=3, encoding="utf-8")
    fh.setLevel(file_level)
    fh.setFormatter(logging.Formatter(_FILE_FMT))
    root.addHandler(fh)

    if not quiet:
        ch: Optional[logging.Handler]
        try:
            from rich.logging import RichHandler  # type: ignore
            ch = RichHandler(rich_tracebacks=True, show_time=True, show_path=False)
            ch.setFormatter(logging.Formatter("%(message)s"))
        except Exception:  # pragma: no cover - fallback when rich missing
            ch = logging.StreamHandler(sys.stderr)
            ch.setFormatter(logging.Formatter(_CONSOLE_FMT))
        ch.setLevel(console_level)
        root.addHandler(ch)

    root.propagate = False
    return log_path
