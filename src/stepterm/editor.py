"""Interactive, in-memory SAS block editor."""

import os
import re
import sys

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import WordCompleter
from prompt_toolkit.data_structures import Size
from prompt_toolkit.key_binding import KeyBindings, KeyPressEvent
from prompt_toolkit.lexers import PygmentsLexer
from prompt_toolkit.output.plain_text import PlainTextOutput
from prompt_toolkit.output.vt100 import Vt100_Output
from pygments.lexer import inherit
from pygments.lexers import SASLexer
from pygments.token import Keyword

_WORDS = (
    ":run :clear :load :log :help :quit "
    "data input datalines proc print means var run quit "
    "by class do else end format if keep libname output set sql then where"
).split()


class _SteptermLexer(SASLexer):
    # Highlight shell commands and step keywords even at the start of the buffer.
    tokens = {"root": [(r"^(?::\w+|proc +\w+|data|run|quit)\b", Keyword.Reserved), inherit]}


def _stderr_size() -> Size:
    try:
        columns, rows = os.get_terminal_size(sys.stderr.fileno())
        return Size(rows=rows or 24, columns=columns or 80)
    except (OSError, ValueError):
        return Size(rows=24, columns=80)


class Editor:
    def __init__(self) -> None:
        bindings = KeyBindings()

        @bindings.add("escape", "enter")
        @bindings.add("enter")
        def enter(event: KeyPressEvent) -> None:
            buffer = event.current_buffer
            doc = buffer.document
            if doc.on_last_line and re.match(r"\s*:[a-zA-Z]", doc.current_line):
                event.app.exit(result=doc.text)
            else:
                buffer.insert_text("\n")

        output = None
        if sys.stdin.isatty() and not sys.stdout.isatty():
            # Windows' default renderer always queries the stdout console handle,
            # even when asked to render to stderr. A redirected handle is a file.
            output = (
                Vt100_Output(sys.stderr, _stderr_size, enable_cpr=False)
                if sys.stderr.isatty()
                else PlainTextOutput(sys.stderr)
            )

        self.session = PromptSession(
            "sas> ",
            multiline=True,
            prompt_continuation="...> ",
            key_bindings=bindings,
            lexer=PygmentsLexer(_SteptermLexer),
            completer=WordCompleter(_WORDS, ignore_case=True, pattern=re.compile(r"[\w:]+")),
            complete_while_typing=False,
            output=output,
        )

    def read(self, default: str = "") -> tuple[str, str]:
        text = self.session.prompt(default=default + "\n" if default else "")
        code, _, command = text.rpartition("\n")
        command = command.strip()
        if command.lower() == ":run" and code.strip():
            self.session.history.append_string(code)
        return command, code
