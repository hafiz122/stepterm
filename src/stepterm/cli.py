"""Shell entry point. Only program listings belong on standard output."""

import argparse
import sys
from contextlib import closing
from io import TextIOWrapper
from pathlib import Path

from rich.console import Console
from rich.text import Text

from . import __version__
from .engine import Engine, EngineError, Result

_HELP = """Enter adds a line. Tab completes a keyword. Ctrl-C clears the editor.
:run          Submit the current block
:clear        Clear the block
:load PATH    Append a UTF-8 script for editing
:log          Show the last submission log
:help         Show these commands
:quit         Close this session"""


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="stepterm",
        description="Run SAS using SASPy, or try a small local interpreter with --demo.",
        epilog="Without a file, Stepterm reads piped input or opens the interactive editor.",
    )
    parser.add_argument("file", nargs="?", type=Path, help="UTF-8 .sas program")
    parser.add_argument(
        "--demo", action="store_true", help="run the limited offline interpreter"
    )
    parser.add_argument("--profile", help="SASPy configuration name")
    parser.add_argument("--config", type=Path, help="trusted SASPy configuration file (.py)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)
    if args.demo and (args.profile is not None or args.config is not None):
        parser.error("--demo cannot be used with --profile or --config")
    return args


def _connect(args: argparse.Namespace, interactive: bool) -> Engine:
    if args.demo:
        from .demo import DemoEngine

        return DemoEngine()

    from .saspy_engine import SASPyEngine

    return SASPyEngine(profile=args.profile, config=args.config, interactive=interactive)


def _file(path: Path) -> str:
    try:
        path = path.expanduser()
    except RuntimeError as exc:
        raise ValueError(f"Cannot resolve home directory for {path}") from exc
    return path.read_text(encoding="utf-8-sig")


def _log(console: Console, log: str, failed: bool = False) -> None:
    if log:
        console.print(
            Text(log, style="red" if failed else "default"),
            end="" if log.endswith("\n") else "\n",
            soft_wrap=True,
        )


def _display(console: Console, result: Result) -> None:
    _log(console, result.log, result.failed)
    if result.output:
        print(result.output, end="" if result.output.endswith("\n") else "\n", flush=True)


def _interactive(engine: Engine, console: Console, demo: bool) -> int:
    from .editor import Editor

    mode = "Offline mode · Limited SAS syntax" if demo else "SASPy session"
    console.print(f"[bold cyan]stepterm {__version__}[/]  {mode}")
    console.print("[dim]Enter adds a line. Type :run to submit, :help for commands.[/]")
    editor = Editor()
    code = ""
    last = Result()
    while True:
        try:
            command, code = editor.read(code)
        except EOFError:
            return 0
        except KeyboardInterrupt:
            code = ""
            continue

        action = command.lower()
        if action == ":quit":
            return 0
        if action == ":clear":
            code = ""
        elif action == ":help":
            console.print(_HELP, highlight=False)
        elif action == ":log":
            _log(console, last.log or "No log available.", last.failed)
        elif action == ":run":
            if code.strip():
                last = engine.execute(code)
                _display(console, last)
            code = ""
        elif action.split(maxsplit=1)[0] == ":load":
            filename = command[5:].strip()
            if len(filename) >= 2 and filename[0] == filename[-1] and filename[0] in "\"'":
                filename = filename[1:-1]
            if not filename:
                console.print("Usage: :load PATH", style="yellow")
                continue
            try:
                source = _file(Path(filename)).rstrip("\n")
            except (OSError, UnicodeError, ValueError) as exc:
                _log(console, f"ERROR: {exc}", True)
            else:
                code = f"{code}\n{source}" if code else source
        else:
            _log(console, f"Unknown command {command}. Type :help for commands.", True)


def main(argv: list[str] | None = None) -> int:
    args = _arguments(argv)
    # Windows pipes can otherwise inherit a legacy code page.
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if isinstance(stream, TextIOWrapper) and not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    console = Console(stderr=True, highlight=False)
    interactive = args.file is None and sys.stdin.isatty()
    try:
        if not interactive:
            try:
                code = (
                    _file(args.file) if args.file else sys.stdin.read().removeprefix("\ufeff")
                )
            except (OSError, UnicodeError, ValueError) as exc:
                _log(console, f"ERROR: {exc}", True)
                return 2
            if not code.strip():
                return 0

        with closing(_connect(args, interactive)) as engine:
            if interactive:
                return _interactive(engine, console, args.demo)
            result = engine.execute(code)
            _display(console, result)
            return int(result.failed)
    except EngineError as exc:
        _log(console, f"ERROR: {exc}", True)
        return 3
    except KeyboardInterrupt:
        _log(console, "Interrupted. Check the session before resubmitting.", True)
        return 130
