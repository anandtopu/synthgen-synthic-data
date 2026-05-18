"""Built-in templates that `synthgen init` can scaffold for the user."""

from __future__ import annotations

import shutil
from importlib import resources
from pathlib import Path


_TEMPLATES = {
    "crm": "crm.yaml",
    "ecommerce": "ecommerce.yaml",
}


def write_template(name: str, out_path: str | Path) -> Path:
    if name not in _TEMPLATES:
        raise ValueError(f"Unknown template '{name}'. Available: {sorted(_TEMPLATES)}")
    src_name = _TEMPLATES[name]
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    with resources.as_file(resources.files("synthetic_data.examples") / src_name) as src:
        shutil.copyfile(src, out)
    return out
