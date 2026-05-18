"""Audit record — a machine-readable summary of one generation run.

This is the artefact you attach to a Databricks migration validation ticket
to prove which configuration produced which dataset. It captures:
  - config snapshot (hash + verbatim copy)
  - seed, run_id, timestamps
  - per-table row counts, durations, output files
  - SHA-256 of each output file (tamper evidence)
  - environment fingerprint (Python, platform, package versions)
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import platform
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

from synthetic_data import __version__
from synthetic_data.config.schema import RootConfig
from synthetic_data.core.engine import GenerationResult


def _dataclass_to_dict(obj: Any) -> Any:
    if dataclasses.is_dataclass(obj):
        return {k: _dataclass_to_dict(v) for k, v in asdict(obj).items()}
    if isinstance(obj, list):
        return [_dataclass_to_dict(v) for v in obj]
    if isinstance(obj, dict):
        return {k: _dataclass_to_dict(v) for k, v in obj.items()}
    return obj


def _sha256(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            b = fh.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def _config_hash(cfg: RootConfig) -> str:
    snapshot = json.dumps(_dataclass_to_dict(cfg), sort_keys=True, default=str)
    return hashlib.sha256(snapshot.encode("utf-8")).hexdigest()


def _environment() -> dict[str, Any]:
    pkgs: dict[str, str] = {}
    for name in ("faker", "pyyaml", "click", "rich", "pyarrow", "python-dateutil"):
        try:
            from importlib.metadata import version
            pkgs[name] = version(name)
        except Exception:
            pkgs[name] = "unknown"
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "synthgen_version": __version__,
        "packages": pkgs,
    }


def build_audit_record(
    *,
    result: GenerationResult,
    config: RootConfig,
    config_path: str | None,
    log_path: str | None,
) -> dict[str, Any]:
    tables: list[dict[str, Any]] = []
    for t in result.tables:
        files_info = []
        total_bytes = 0
        for f in t.output_files:
            p = Path(f)
            if p.exists():
                size = p.stat().st_size
                files_info.append({
                    "path": str(p.as_posix()),
                    "size_bytes": size,
                    "sha256": _sha256(p),
                })
                total_bytes += size
            else:
                files_info.append({"path": str(p.as_posix()), "size_bytes": None, "sha256": None})
        tables.append({
            "name": t.name,
            "rows_generated": t.rows_generated,
            "duration_seconds": t.duration_seconds,
            "columns": t.columns,
            "files": files_info,
            "total_bytes": total_bytes,
        })

    return {
        "run_id": result.run_id,
        "started_at": result.started_at,
        "finished_at": result.finished_at,
        "duration_seconds": result.duration_seconds,
        "seed": result.seed,
        "config_path": config_path,
        "config_hash_sha256": _config_hash(config),
        "config_snapshot": _dataclass_to_dict(config),
        "log_path": log_path,
        "environment": _environment(),
        "tables": tables,
        "totals": {
            "tables": len(tables),
            "rows": sum(t["rows_generated"] for t in tables),
            "bytes": sum(t["total_bytes"] for t in tables),
        },
    }


def write_audit_record(record: dict[str, Any], output_dir: str | Path) -> Path:
    out = Path(output_dir) / "_reports"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"run_{record['run_id']}.json"
    path.write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")
    return path
