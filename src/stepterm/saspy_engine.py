"""A single, persistent SAS session behind the optional SASPy dependency."""

import re
import sys
from contextlib import redirect_stdout, suppress
from pathlib import Path

from .engine import EngineError, Result

_LOG_ERROR = re.compile(r"^[ \t]*ERROR(?:[ \t]+\d+(?:-\d+)?)?:", re.MULTILINE)


class SASPyEngine:
    def __init__(
        self,
        *,
        profile: str | None = None,
        config: Path | None = None,
        interactive: bool = False,
    ) -> None:
        with redirect_stdout(sys.stderr):
            try:
                import saspy
            except (Exception, SystemExit):
                raise EngineError(
                    "Could not load SASPy. Install Stepterm with the stepterm[saspy] extra."
                ) from None

            # SASPy configs are executable Python. Never search the working directory.
            path = config or Path("~/.config/saspy/sascfg_personal.py")
            try:
                path = path.expanduser().absolute()
                if path.suffix != ".py" or not path.is_file():
                    raise ValueError
            except (OSError, RuntimeError, ValueError):
                raise EngineError(
                    f"Provide a trusted SASPy .py file with --config. Tried {path}"
                ) from None

            self._session = None
            try:
                self._session = saspy.SASsession(
                    cfgfile=str(path),
                    cfgname=profile or "",
                    prompt=interactive,
                    results="TEXT",
                )
                settings = self._session.sascfg
                if not getattr(settings, "valid", True):
                    raise ValueError("Invalid SASPy configuration")
                settings.colorLOG = False
            except (Exception, SystemExit):
                with suppress(EngineError):
                    self.close()
                raise EngineError(
                    "Cannot start SAS. Check --config, --profile and your SAS credentials."
                ) from None

    def execute(self, code: str) -> Result:
        session = self._session
        if session is None:
            raise EngineError("SAS session is closed.")
        try:
            with redirect_stdout(sys.stderr):
                # The SASPy flag otherwise stays set across submissions.
                session.check_error_log = False
                reply = session.submit(code, results="TEXT", printto=True)
            output, log = reply["LST"], reply["LOG"]
            if not isinstance(output, str) or not isinstance(log, str):
                raise ValueError("Invalid SASPy response")
            failed = bool(session.check_error_log or _LOG_ERROR.search(log))
            return Result(output=output, log=log, failed=failed)
        except (Exception, SystemExit, KeyboardInterrupt) as error:
            # A lost response doesn't mean the server didn't run the code.
            with suppress(EngineError):
                self.close()
            if isinstance(error, KeyboardInterrupt):
                raise
            raise EngineError(
                "Lost the SAS response. The code may have run. Check the server before retrying."
            ) from None

    def close(self) -> None:
        session, self._session = self._session, None
        if session is not None:
            try:
                with redirect_stdout(sys.stderr):
                    session.endsas()
            except (Exception, SystemExit):
                raise EngineError("Could not confirm that the SAS session ended.") from None
