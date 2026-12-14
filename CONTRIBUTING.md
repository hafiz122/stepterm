# Contributing to Stepterm

Use Python 3.11 or newer. Create a virtual environment in a checkout and activate it using the command for your shell.

```sh
python -m venv .venv
# macOS or Linux
source .venv/bin/activate
# Windows PowerShell
# .venv\Scripts\Activate.ps1

python -m pip install -e ".[test]"
python -m pytest -q
stepterm --demo examples/sales.sas
```

Tests run without SAS, SASPy or credentials. The live test is skipped by default. CI installs the package and runs offline tests on macOS, Linux and Windows.

## Changes

- Add a failing test that demonstrates the requested behavior, make it pass and run the suite. Include input and expected output for changes to the demo syntax.
- Keep the editor independent of the engine. Each engine implements `execute(code)` and `close()`. Return a `Result` for program errors, and raise `EngineError` if the session cannot continue safely.
- Use synthetic data in tests and examples. Check the staged diff for credentials, private profiles, logs and identifying information before opening a pull request.
- Describe what changed, how you tested it, and any platform or connection you could not verify.

## Optional live test

Use an authorized SAS environment and a trusted Python configuration. Install the optional dependency after reviewing the [SASPy terms](https://github.com/sassoftware/saspy/blob/main/LICENSE.md). In a POSIX shell, run the following in your virtual environment.

```sh
python -m pip install -e ".[test,saspy]"
STEPTERM_LIVE=1 STEPTERM_PROFILE=production \
  STEPTERM_CONFIG=/path/to/sascfg_personal.py \
  python -m pytest -q tests/test_live.py
```

In PowerShell, set the variables with `$env:STEPTERM_LIVE = "1"` and the corresponding profile and config values, then run the same pytest command. Unset the live flag afterwards.

The test uses a temporary WORK table and a macro variable, then prints a row in a second submission and closes the session. No credentials are needed in the repository. The three environment variables apply only to this test.
