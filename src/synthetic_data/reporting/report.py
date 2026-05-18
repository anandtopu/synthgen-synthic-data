"""Human-readable run report — markdown + console summary."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def render_markdown_report(record: dict[str, Any], output_dir: str | Path) -> Path:
    out = Path(output_dir) / "_reports"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"run_{record['run_id']}.md"

    lines = []
    lines.append(f"# synthgen run `{record['run_id']}`")
    lines.append("")
    lines.append(f"- **Started:**  {record['started_at']}")
    lines.append(f"- **Finished:** {record['finished_at']}")
    lines.append(f"- **Duration:** {record['duration_seconds']} s")
    lines.append(f"- **Seed:** `{record['seed']}`")
    lines.append(f"- **Config:** `{record.get('config_path')}`")
    lines.append(f"- **Config hash:** `{record['config_hash_sha256']}`")
    lines.append(f"- **Log:** `{record.get('log_path')}`")
    lines.append("")
    totals = record["totals"]
    lines.append(
        f"**Totals:** {totals['tables']} tables · {totals['rows']:,} rows · "
        f"{totals['bytes']:,} bytes"
    )
    lines.append("")
    lines.append("## Tables")
    lines.append("")
    lines.append("| Table | Rows | Duration (s) | Files | Bytes |")
    lines.append("|---|---:|---:|---:|---:|")
    for t in record["tables"]:
        lines.append(
            f"| `{t['name']}` | {t['rows_generated']:,} | {t['duration_seconds']} "
            f"| {len(t['files'])} | {t['total_bytes']:,} |"
        )

    lines.append("")
    lines.append("## File checksums")
    lines.append("")
    for t in record["tables"]:
        lines.append(f"### `{t['name']}`")
        lines.append("")
        for f in t["files"]:
            lines.append(f"- `{f['path']}` — {f['size_bytes']} bytes — `sha256:{f['sha256']}`")
        lines.append("")

    lines.append("## Environment")
    lines.append("")
    env = record["environment"]
    lines.append(f"- Python: `{env['python']}`")
    lines.append(f"- Platform: `{env['platform']}`")
    lines.append(f"- synthgen: `{env['synthgen_version']}`")
    lines.append("- Packages:")
    for k, v in env["packages"].items():
        lines.append(f"  - `{k}` = `{v}`")
    lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def print_console_summary(record: dict[str, Any]) -> None:
    """Print a concise summary to the console using `rich` if available."""
    try:
        from rich.console import Console
        from rich.table import Table

        console = Console()
        console.rule(f"[bold green]synthgen run {record['run_id']}")
        meta = (
            f"seed=[cyan]{record['seed']}[/cyan]  "
            f"duration=[cyan]{record['duration_seconds']}s[/cyan]  "
            f"tables=[cyan]{record['totals']['tables']}[/cyan]  "
            f"rows=[cyan]{record['totals']['rows']:,}[/cyan]"
        )
        console.print(meta)

        tbl = Table(show_header=True, header_style="bold")
        tbl.add_column("table")
        tbl.add_column("rows", justify="right")
        tbl.add_column("duration (s)", justify="right")
        tbl.add_column("files", justify="right")
        tbl.add_column("bytes", justify="right")
        for t in record["tables"]:
            tbl.add_row(
                t["name"],
                f"{t['rows_generated']:,}",
                str(t["duration_seconds"]),
                str(len(t["files"])),
                f"{t['total_bytes']:,}",
            )
        console.print(tbl)
    except Exception:
        # plain fallback
        print(f"\n== synthgen run {record['run_id']} ==")
        print(
            f"seed={record['seed']}  duration={record['duration_seconds']}s  "
            f"tables={record['totals']['tables']}  rows={record['totals']['rows']:,}"
        )
        for t in record["tables"]:
            print(
                f"  {t['name']:<24} rows={t['rows_generated']:>10,}  "
                f"dur={t['duration_seconds']:>6}s  files={len(t['files'])}  "
                f"bytes={t['total_bytes']:,}"
            )
