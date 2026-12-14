"""Offline contract tests for the optional SASPy adapter."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from stepterm.engine import EngineError
from stepterm.saspy_engine import SASPyEngine


@pytest.fixture
def config(tmp_path):
    path = tmp_path / "profile.py"
    path.touch()
    return path


@pytest.fixture
def sessions(monkeypatch):
    opened = []

    class Session:
        def __init__(self, **kwargs):
            print("connecting")
            opened.append(self)
            self.options = kwargs
            self.calls = []
            self.closed = 0
            self.sascfg = SimpleNamespace(colorLOG=True)
            self.check_error_log = False

        def submit(self, code, *, results, printto):
            print("submitting")
            self.calls.append((code, results, printto))
            return {"LST": "  10\n", "LOG": "NOTE: submitted\n"}

        def endsas(self):
            print("disconnecting")
            self.closed += 1

    monkeypatch.setitem(sys.modules, "saspy", SimpleNamespace(SASsession=Session))
    return opened


def test_one_text_session_per_engine(config, sessions, capsys):
    engine = SASPyEngine(config=config, profile="remote")
    engine.execute("%let x=10;")
    result = engine.execute("%put &x;")
    engine.close()
    engine.close()

    (session,) = sessions
    assert session.options["cfgfile"] == str(config)
    assert session.options["cfgname"] == "remote"
    assert session.options["prompt"] is False
    assert session.sascfg.colorLOG is False
    assert session.calls == [("%let x=10;", "TEXT", True), ("%put &x;", "TEXT", True)]
    assert session.closed == 1
    assert result.output == "  10\n"
    assert result.log == "NOTE: submitted\n"
    assert not result.failed
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "connecting" in captured.err
    assert "disconnecting" in captured.err


def test_default_config_is_in_home_and_interactive_may_prompt(tmp_path, monkeypatch, sessions):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    config = tmp_path / ".config" / "saspy" / "sascfg_personal.py"
    config.parent.mkdir(parents=True)
    config.touch()
    engine = SASPyEngine(interactive=True)
    engine.close()

    (session,) = sessions
    assert session.options["cfgfile"] == str(config)
    assert session.options.get("cfgname", "") == ""
    assert session.options["prompt"] is True


def test_missing_home_config_never_uses_working_directory(tmp_path, monkeypatch, sessions):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    (tmp_path / "sascfg_personal.py").touch()
    with pytest.raises(EngineError, match="--config"):
        SASPyEngine()
    assert not sessions


def test_missing_dependency_suggests_extra(config, monkeypatch):
    monkeypatch.setitem(sys.modules, "saspy", None)
    with pytest.raises(EngineError, match=r"stepterm\[saspy\]"):
        SASPyEngine(config=config)


def test_failed_connection_omits_private_detail(config, monkeypatch):
    def fail(**kwargs):
        raise RuntimeError("secret credential")

    monkeypatch.setitem(sys.modules, "saspy", SimpleNamespace(SASsession=fail))
    with pytest.raises(EngineError, match="--profile") as exc:
        SASPyEngine(config=config)
    assert "secret" not in str(exc.value)


@pytest.mark.parametrize("log", ["ERROR: No such data.", "1\n   ERROR 22-322: Syntax."])
def test_log_errors_fail_just_one_submission(config, sessions, log):
    engine = SASPyEngine(config=config)
    (session,) = sessions
    original = session.submit
    session.submit = lambda *args, **kwargs: {"LST": "", "LOG": log}
    assert engine.execute("bad;").failed
    session.submit = original
    assert not engine.execute("run;").failed
    engine.close()


def test_saspy_error_flag_clears_for_the_next_submission(config, sessions):
    engine = SASPyEngine(config=config)
    (session,) = sessions

    def submit(code, **kwargs):
        if code == "bad;":
            session.check_error_log = True
        return {"LST": "", "LOG": " NOTE: ERROR: quoted\nWARNING: check output"}

    session.submit = submit
    assert engine.execute("bad;").failed
    assert not engine.execute("ok;").failed
    engine.close()


@pytest.mark.parametrize(
    "reply", [None, {"LOG": ""}, {"LST": "", "LOG": []}, TimeoutError("secret")]
)
def test_bad_response_retires_session_without_retry(config, sessions, reply):
    engine = SASPyEngine(config=config)
    (session,) = sessions
    calls = []

    def submit(code, **kwargs):
        calls.append(code)
        if isinstance(reply, Exception):
            raise reply
        return reply

    session.submit = submit
    with pytest.raises(EngineError) as exc:
        engine.execute("original;")
    assert "secret" not in str(exc.value)
    with pytest.raises(EngineError):
        engine.execute("another;")
    engine.close()
    assert calls == ["original;"]
    assert session.closed == 1


def test_interrupt_closes_without_retry(config, sessions):
    engine = SASPyEngine(config=config)
    (session,) = sessions

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    session.submit = interrupt
    with pytest.raises(KeyboardInterrupt):
        engine.execute("run;")
    with pytest.raises(EngineError):
        engine.execute("again;")
    engine.close()
    assert session.closed == 1


def test_shutdown_error_is_fatal_and_not_retried(config, sessions):
    engine = SASPyEngine(config=config)
    (session,) = sessions

    def fail():
        raise OSError

    session.endsas = fail
    with pytest.raises(EngineError):
        engine.close()
    engine.close()


def test_invalid_session_is_closed_at_startup(config, sessions, monkeypatch):
    session_class = sys.modules["saspy"].SASsession

    def invalid(**kwargs):
        session = session_class(**kwargs)
        session.sascfg.valid = False
        return session

    monkeypatch.setattr(sys.modules["saspy"], "SASsession", invalid)
    with pytest.raises(EngineError, match="--config"):
        SASPyEngine(config=config)
    assert sessions[0].closed == 1


def test_config_expansion_error_is_actionable(config, sessions, monkeypatch):

    def missing_home(path):
        raise RuntimeError("Cannot resolve home directory")

    monkeypatch.setattr(Path, "expanduser", missing_home)
    with pytest.raises(EngineError, match="--config"):
        SASPyEngine(config=config)
    assert not sessions


def test_import_diagnostics_use_stderr(config, monkeypatch, tmp_path, capsys):
    monkeypatch.delitem(sys.modules, "saspy", raising=False)
    monkeypatch.syspath_prepend(str(tmp_path))
    (tmp_path / "saspy.py").write_text("print('SASPy startup')\nraise ImportError\n")

    with pytest.raises(EngineError):
        SASPyEngine(config=config)
    captured = capsys.readouterr()
    assert "SASPy startup" in captured.err
    assert not captured.out
