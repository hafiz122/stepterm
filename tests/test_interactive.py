"""CLI session behavior independent of terminal escape sequences."""

import io
import sys
from pathlib import Path
from unittest.mock import Mock, call

import pytest

from stepterm import cli
from stepterm.editor import Editor
from stepterm.engine import EngineError, Result
from stepterm.saspy_engine import SASPyEngine


@pytest.fixture
def shell(monkeypatch):
    terminal = io.StringIO()
    monkeypatch.setattr(terminal, "isatty", lambda: True)
    monkeypatch.setattr(sys, "stdin", terminal)
    monkeypatch.setattr(Editor, "__init__", lambda self: None)
    read = Mock()
    monkeypatch.setattr(Editor, "read", read)
    return read


def test_edit_commands_preserve_the_buffer_without_submitting(shell, capsys, tmp_path):
    program = tmp_path / "two words.sas"
    program.write_text("proc print data=t; run;\n", encoding="utf-8")
    code = "data t; input score; datalines;\n42\n;\nrun;"
    full = f"{code}\nproc print data=t; run;"
    shell.side_effect = [
        (":help", code),
        (f':load "{program}"', code),
        (":run", full),
        (":log", ""),
        (":clear", "proc sql;"),
        (":quit", ""),
    ]
    assert cli.main(["--demo"]) == 0
    assert shell.call_args_list == [
        call(""),
        call(code),
        call(full),
        call(""),
        call(""),
        call(""),
    ]
    out, err = capsys.readouterr()
    assert "42" in out and "stepterm" not in out
    assert "Limited SAS syntax" in err and ":load" in err
    assert err.count("WORK.T created") == 2
    assert "ERROR" not in err


def test_bad_command_and_load_leave_source_editable(shell, capsys, tmp_path):
    shell.side_effect = [
        (":unknown", "x"),
        (f":load {tmp_path / 'missing.sas'}", "x"),
        (":clear", "x"),
        (":run", ""),
        EOFError,
    ]
    assert cli.main(["--demo"]) == 0
    assert shell.call_args_list == [call(""), call("x"), call("x"), call(""), call("")]
    out, err = capsys.readouterr()
    assert not out and "missing.sas" in err and ":unknown" in err


def test_ctrl_c_while_editing_discards_the_buffer(shell):
    shell.side_effect = [KeyboardInterrupt, (":quit", "")]
    assert cli.main(["--demo"]) == 0
    assert shell.call_args_list == [call(""), call("")]


def test_server_session_survives_program_error(shell, monkeypatch, capsys):
    engine = Mock(spec=SASPyEngine)
    factory = Mock(return_value=engine)
    monkeypatch.setattr("stepterm.saspy_engine.SASPyEngine", factory)
    engine.execute.side_effect = [
        Result(log="ERROR: syntax", failed=True),
        Result(output="table", log="NOTE: done"),
    ]
    shell.side_effect = [(":run", "bad;"), (":run", "next;"), EOFError]
    assert cli.main(["--profile", "production", "--config", "site.py"]) == 0

    factory.assert_called_once_with(
        profile="production", config=Path("site.py"), interactive=True
    )
    assert engine.execute.call_args_list == [call("bad;"), call("next;")]
    engine.close.assert_called_once()
    out, err = capsys.readouterr()
    assert out == "table\n"
    assert "ERROR: syntax" in err and "NOTE: done" in err


@pytest.mark.parametrize("failure,status", [(KeyboardInterrupt, 130), (EngineError("lost"), 3)])
def test_session_failure_closes_without_retry(monkeypatch, capsys, failure, status):
    engine = Mock(spec=SASPyEngine)
    monkeypatch.setattr("stepterm.saspy_engine.SASPyEngine", Mock(return_value=engine))
    monkeypatch.setattr(sys, "stdin", io.StringIO("submit once"))
    engine.execute.side_effect = failure
    assert cli.main([]) == status
    engine.execute.assert_called_once_with("submit once")
    engine.close.assert_called_once()
    assert "Traceback" not in capsys.readouterr().err
