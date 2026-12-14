"""Exercise the real terminal key bindings without a TTY."""

import sys

import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.completion import CompleteEvent
from prompt_toolkit.document import Document
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

from stepterm.editor import Editor


@pytest.fixture
def keys():
    with create_pipe_input() as pipe:
        with create_app_session(input=pipe, output=DummyOutput()):
            yield pipe


def test_only_standalone_command_finishes_a_block(keys):
    keys.send_text("data a;\r  text=':run';\rrun;\r  :run  \r:quit\r")
    assert Editor().read() == (":run", "data a;\n  text=':run';\nrun;")


@pytest.mark.parametrize("command", [":help", ":load two words.sas", ":unknown"])
def test_next_command_gets_its_own_line_after_file_load(keys, command):
    keys.send_text(command + "\r:quit\r")
    assert Editor().read("data a;") == (command, "data a;")


def test_meta_enter_inserts_text_instead_of_returning_partial_code(keys):
    keys.send_text("a;\x1b\rb;\r:run\r:quit\r")
    assert Editor().read() == (":run", "a;\nb;")


def test_enter_in_middle_can_edit_prior_lines(keys):
    keys.send_text("run;\x01proc print;\r\x05\r:run\r:quit\r")
    assert Editor().read() == (":run", "proc print;\nrun;")


def test_only_submitted_blocks_are_saved_in_history(keys):
    editor = Editor()
    keys.send_text("data a;\rrun;\r:run\r")
    editor.read()
    keys.send_text("discarded\r:clear\r:quit\r")
    editor.read()
    assert editor.session.history.get_strings() == ["data a;\nrun;"]
    assert Editor().session.history.get_strings() == []


@pytest.mark.parametrize(("key", "error"), [("a;\x03", KeyboardInterrupt), ("\x04", EOFError)])
def test_interrupt_and_eof_propagate(keys, key, error):
    keys.send_text(key)
    with pytest.raises(error):
        Editor().read()


def test_sas_keyword_highlighting(keys):
    line = Editor().session.lexer.lex_document(Document("data a; run;"))(0)
    assert any("keyword" in style and "data" in text for style, text in line)


@pytest.mark.parametrize(("prefix", "expected"), [("proc MeA", "means"), (":lo", ":load")])
def test_complete_keywords_and_commands(keys, prefix, expected):
    session = Editor().session
    choices = session.completer.get_completions(Document(prefix), CompleteEvent())
    assert expected in [choice.text for choice in choices]


@pytest.mark.parametrize("terminal", [True, False])
def test_redirected_stdout_uses_stderr_without_opening_a_console(keys, monkeypatch, terminal):
    from prompt_toolkit.output import defaults
    from prompt_toolkit.output.plain_text import PlainTextOutput
    from prompt_toolkit.output.vt100 import Vt100_Output

    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: False)
    monkeypatch.setattr(sys.stderr, "isatty", lambda: terminal)

    def unexpected_console(**kwargs):
        pytest.fail("The Windows console backend requires a real stdout console")

    monkeypatch.setattr(defaults, "create_output", unexpected_console)
    output = Editor().session.output
    assert output.stdout is sys.stderr
    assert isinstance(output, Vt100_Output if terminal else PlainTextOutput)
    assert output.get_size().columns > 0


def test_editor_falls_back_to_standard_size_for_invalid_windows_descriptor(monkeypatch):
    from stepterm import editor

    def bad_descriptor(fd):
        raise ValueError("bad file descriptor")

    monkeypatch.setattr(editor.os, "get_terminal_size", bad_descriptor)
    assert editor._stderr_size() == (24, 80)
