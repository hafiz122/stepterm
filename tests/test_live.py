"""Run only against a trusted, explicitly enabled SAS environment."""

import os
from pathlib import Path

import pytest

from stepterm.saspy_engine import SASPyEngine


@pytest.mark.skipif(os.getenv("STEPTERM_LIVE") != "1", reason="requires STEPTERM_LIVE=1")
def test_live_sas_session_persists_work_and_macro_variables():
    config = os.getenv("STEPTERM_CONFIG")
    engine = SASPyEngine(
        config=Path(config) if config else None,
        profile=os.getenv("STEPTERM_PROFILE"),
    )
    try:
        setup = engine.execute(
            "%let stepterm_value=42; data work.stepterm_check; x=42; status='STEPTERM_OK'; run;"
        )
        assert not setup.failed
        result = engine.execute(
            "proc print data=work.stepterm_check noobs; "
            "where x=&stepterm_value; var status; run;"
        )
        assert not result.failed
        assert "STEPTERM_OK" in result.output
    finally:
        engine.close()
