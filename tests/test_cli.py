"""Exercise the same module entry point used by installed command-line clients."""

import subprocess
import sys
from pathlib import Path

import pytest

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def cli(*args, code=""):
    return subprocess.run(
        [sys.executable, "-m", "stepterm", *args],
        input=code,
        capture_output=True,
        encoding="utf-8",
        timeout=15,
    )


def test_version():
    from stepterm import __version__

    result = cli("--version")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == f"stepterm {__version__}"


def test_help_explains_server_and_offline_options():
    result = cli("--help")
    assert result.returncode == 0
    for word in ["--demo", "--profile", "--config", ".sas", "SASPy"]:
        assert word in result.stdout


def test_pipe_separates_results_from_diagnostics():
    result = cli("--demo", code=(EXAMPLES / "sales.sas").read_text(encoding="utf-8"))
    assert result.returncode == 0, result.stderr
    assert "revenue 3 100 20 80 120" in " ".join(result.stdout.lower().split())
    assert "WORK.SALES" in result.stderr
    assert all(word not in result.stdout for word in ["NOTE:", "stepterm", "\x1b["])


def test_file_takes_precedence_over_stdin(tmp_path):
    program = tmp_path / "user example.sas"
    program.write_text(
        "data item; input name $; datalines;\n[red]\n;\nrun; proc print data=item; run;",
        encoding="utf-8-sig",
    )
    result = cli("--demo", program, code="proc unsupported; run;")
    assert result.returncode == 0, result.stderr
    assert "[red]" in result.stdout
    assert "NOTE:" in result.stderr


def test_script_errors_are_reported_on_stderr():
    result = cli("--demo", code="proc sql; quit;")
    assert result.returncode == 1
    assert "ERROR" in result.stderr and "line 1" in result.stderr.lower()
    assert result.stdout == ""


def test_missing_script_does_not_start_sas(tmp_path):
    result = cli(tmp_path / "missing.sas")
    assert result.returncode == 2
    assert "missing.sas" in result.stderr
    assert "Traceback" not in result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize("flag", ["--config", "--profile"])
def test_demo_rejects_remote_options(flag):
    result = cli("--demo", flag, "prod")
    assert result.returncode == 2
    assert "cannot" in result.stderr
    assert result.stdout == ""


def test_no_silent_fallback_if_connection_fails(tmp_path):
    result = cli("--config", tmp_path / "missing.py", code="proc print; run;")
    assert result.returncode == 3
    assert result.stdout == ""
    assert "ERROR" in result.stderr and "Traceback" not in result.stderr


def test_blank_pipe_does_not_connect():
    result = cli(code=" \n")
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


def test_redirected_io_uses_utf8_even_with_a_legacy_locale(monkeypatch):
    monkeypatch.setenv("PYTHONIOENCODING", "ascii")
    result = cli(
        "--demo",
        code="data t; input city $; datalines;\nMünchen\n;\nrun; proc print data=t; run;",
    )
    assert result.returncode == 0, result.stderr
    assert "München" in result.stdout


def test_missing_home_directory_is_an_input_error():
    result = cli("~nonexistent_stepterm_account/missing.sas")
    assert result.returncode == 2
    assert "Traceback" not in result.stderr
