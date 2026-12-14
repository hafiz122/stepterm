"""Small offline, in-memory interpreter for Stepterm's example programs."""

import math
import re
import statistics
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from .engine import Result

_NAME = r"[A-Za-z_][A-Za-z_0-9]{0,31}"
_TABLE = rf"(?:work\.)?({_NAME})"
_DATA = re.compile(rf"data {_TABLE}", re.I | re.ASCII)
_PROC = re.compile(rf"proc (print|means) data *= *{_TABLE}", re.I | re.ASCII)
_Cell = str | float | None


class _DemoError(ValueError):
    pass


class _Source:
    """Read semicolon-delimited statements, switching to raw lines for DATALINES."""

    def __init__(self, code: str):
        self.lines = enumerate(code.splitlines(), 1)
        self.pending = ""
        self.line = 1

    def statement(self) -> str:
        parts = []
        while True:
            if not self.pending.strip():
                try:
                    self.line, self.pending = next(self.lines)
                except StopIteration:
                    if parts:
                        raise _DemoError("Missing ';' at the end of the statement.") from None
                    return ""
            part, end, self.pending = self.pending.partition(";")
            parts.extend(part.split())
            if end:
                if not parts:
                    raise _DemoError("Empty statement.")
                return " ".join(parts)

    def expect(self, keyword: str) -> None:
        if self.statement().lower() != keyword:
            raise _DemoError(f"Expected {keyword.upper()};")

    def records(self) -> Iterator[list[str]]:
        self.expect("datalines")
        if self.pending.strip():
            raise _DemoError("Start data on the line after DATALINES;")
        for self.line, row in self.lines:
            if row.strip() == ";":
                return
            if row.strip():
                yield row.split()
        raise _DemoError("End DATALINES with ';' on its own line.")


@dataclass
class _Table:
    names: list[str]
    numeric: set[int]
    rows: list[list[_Cell]]


def _number(text: str, name: str) -> float | None:
    if text == ".":
        return None
    try:
        value = float(text)
        if math.isfinite(value) and "_" not in text:
            return value
    except ValueError:
        pass
    raise _DemoError(f"Expected a number or '.' for {name}.")


def _read_table(source: _Source) -> _Table:
    fields = source.statement().replace("$", " $ ").split()
    if len(fields) < 2 or fields[0].lower() != "input":
        raise _DemoError("Expected INPUT followed by column names.")
    names = []
    seen = set()
    numeric = set()
    i = 1
    while i < len(fields):
        name = fields[i]
        if not re.fullmatch(_NAME, name) or name.lower() in seen:
            raise _DemoError(f"Invalid or duplicate column name {name!r}.")
        seen.add(name.lower())
        if i + 1 < len(fields) and fields[i + 1] == "$":
            i += 1
        else:
            numeric.add(len(names))
        names.append(name)
        i += 1

    rows = []
    for cells in source.records():
        if len(cells) != len(names):
            raise _DemoError(f"Expected {len(names)} fields, got {len(cells)}.")
        rows.append([_number(x, names[i]) if i in numeric else x for i, x in enumerate(cells)])
    source.expect("run")
    return _Table(names, numeric, rows)


def _format(value: _Cell) -> str:
    if value is None:
        return "."
    return format(value, ".12g") if isinstance(value, float) else str(value)


def _render(headers: list[str], rows: Iterable[Iterable[_Cell]], numeric: set[int]) -> str:
    lines = [headers, *([_format(cell) for cell in row] for row in rows)]
    widths = [max(map(len, column)) for column in zip(*lines)]
    return "\n".join(
        "  ".join(
            cell.rjust(widths[i]) if i in numeric else cell.ljust(widths[i])
            for i, cell in enumerate(line)
        ).rstrip()
        for line in lines
    )


def _columns(source: _Source, table: _Table, numeric_only: bool) -> list[int]:
    indices = {name.lower(): i for i, name in enumerate(table.names)}
    statement = source.statement().lower()
    if statement == "run":
        return sorted(table.numeric) if numeric_only else list(indices.values())
    if not statement.startswith("var "):
        raise _DemoError("Expected VAR with column names, or RUN;")

    selected = []
    for name in statement.split()[1:]:
        if name not in indices or indices[name] in selected:
            raise _DemoError(f"Unknown or duplicate variable {name!r}.")
        if numeric_only and indices[name] not in table.numeric:
            raise _DemoError(f"PROC MEANS requires a numeric variable. {name!r} is character.")
        selected.append(indices[name])
    source.expect("run")
    return selected


def _print(table: _Table, columns: list[int]) -> str:
    headers = ["Obs", *(table.names[i] for i in columns)]
    rows = ([n, *(row[i] for i in columns)] for n, row in enumerate(table.rows, 1))
    numeric = {0} | {n for n, i in enumerate(columns, 1) if i in table.numeric}
    return _render(headers, rows, numeric)


def _means(table: _Table, columns: list[int]) -> str:
    if not columns:
        raise _DemoError("PROC MEANS needs at least one numeric variable.")
    rows = []
    for i in columns:
        values = [row[i] for row in table.rows if isinstance(row[i], float)]
        try:
            deviation = statistics.stdev(values) if len(values) > 1 else None
        except OverflowError as exc:
            raise _DemoError(
                f"Standard deviation is out of range for {table.names[i]}."
            ) from exc
        rows.append(
            [
                table.names[i],
                len(values),
                statistics.mean(values) if values else None,
                deviation,
                min(values, default=None),
                max(values, default=None),
            ]
        )
    return _render(["Variable", "N", "Mean", "Std Dev", "Min", "Max"], rows, {1, 2, 3, 4, 5})


class DemoEngine:
    def __init__(self):
        self._work: dict[str, _Table] = {}

    def execute(self, code: str) -> Result:
        source = _Source(code)
        output = []
        log = []
        try:
            while statement := source.statement():
                if match := _DATA.fullmatch(statement):
                    name = match[1].upper()
                    table = _read_table(source)
                    self._work[name] = table
                    count = len(table.rows)
                    noun = "observation" if count == 1 else "observations"
                    log.append(f"NOTE: WORK.{name} created with {count} {noun}.")
                elif match := _PROC.fullmatch(statement):
                    means = match[1].lower() == "means"
                    name = match[2].upper()
                    if name not in self._work:
                        raise _DemoError(f"Table WORK.{name} does not exist.")
                    table = self._work[name]
                    columns = _columns(source, table, means)
                    output.append(_means(table, columns) if means else _print(table, columns))
                else:
                    raise _DemoError("Demo mode supports DATA, PROC PRINT and PROC MEANS.")
        except _DemoError as exc:
            log.append(f"ERROR: line {source.line}: {exc}")
            return Result("\n\n".join(output), "\n".join(log), failed=True)
        return Result("\n\n".join(output), "\n".join(log))

    def close(self) -> None:
        self._work.clear()
