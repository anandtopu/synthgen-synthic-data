import textwrap

import pytest

from synthetic_data.config.loader import ConfigError, load_config


def _write(tmp_path, text, name="cfg.yaml"):
    p = tmp_path / name
    p.write_text(textwrap.dedent(text), encoding="utf-8")
    return p


def test_load_minimal_config(tmp_path):
    p = _write(tmp_path, """
        project:
          name: t1
        defaults:
          rows: 10
          seed: 1
        tables:
          - name: customer
            columns:
              - { name: id, type: integer, generator: sequence, primary_key: true }
    """)
    cfg = load_config(p)
    assert cfg.project.name == "t1"
    assert len(cfg.tables) == 1
    assert cfg.tables[0].columns[0].primary_key is True


def test_missing_tables_raises(tmp_path):
    p = _write(tmp_path, "project: { name: x }")
    with pytest.raises(ConfigError):
        load_config(p)


def test_duplicate_tables_raises(tmp_path):
    p = _write(tmp_path, """
        tables:
          - name: t
            columns: [{ name: id, generator: sequence }]
          - name: t
            columns: [{ name: id, generator: sequence }]
    """)
    with pytest.raises(ConfigError):
        load_config(p)


def test_unknown_relationship_parent(tmp_path):
    p = _write(tmp_path, """
        tables:
          - name: a
            columns: [{ name: id, generator: sequence }]
        relationships:
          - parent: ghost
            child: a
            on: { parent: id, child: id }
    """)
    with pytest.raises(ConfigError):
        load_config(p)


def test_extra_keys_kept_as_params(tmp_path):
    p = _write(tmp_path, """
        tables:
          - name: a
            columns:
              - name: code
                generator: regex
                pattern: "[A-Z]{3}"
                max_repeat: 4
    """)
    cfg = load_config(p)
    col = cfg.tables[0].columns[0]
    assert col.params == {"pattern": "[A-Z]{3}", "max_repeat": 4}
