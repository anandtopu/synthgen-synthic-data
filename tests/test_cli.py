from click.testing import CliRunner

from synthetic_data.cli import main


def test_cli_help():
    res = CliRunner().invoke(main, ["--help"])
    assert res.exit_code == 0
    assert "Synthetic data generator" in res.output


def test_cli_generators_lists_builtins():
    res = CliRunner().invoke(main, ["generators"])
    assert res.exit_code == 0
    for name in ("sequence", "integer", "foreign_key", "faker", "choice", "regex"):
        assert name in res.output


def test_cli_init_writes_template(tmp_path):
    out = tmp_path / "x.yaml"
    res = CliRunner().invoke(main, ["init", "--template", "crm", "--out", str(out)])
    assert res.exit_code == 0
    assert out.exists()
    assert "customer" in out.read_text(encoding="utf-8")


def test_cli_validate_and_list(tmp_path):
    out = tmp_path / "x.yaml"
    CliRunner().invoke(main, ["init", "--template", "crm", "--out", str(out)])
    res = CliRunner().invoke(main, ["validate", "-c", str(out)])
    assert res.exit_code == 0
    assert "OK" in res.output

    res = CliRunner().invoke(main, ["list-tables", "-c", str(out)])
    assert res.exit_code == 0
    assert "customer" in res.output
    assert "sales" in res.output
