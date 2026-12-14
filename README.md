# Stepterm

[![Tests](https://github.com/hafiz122/stepterm/actions/workflows/ci.yml/badge.svg)](https://github.com/hafiz122/stepterm/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

Write SAS programs in a terminal, run a `.sas` file, or pipe a program into a shell script. Connect to SAS through [SASPy](https://sassoftware.github.io/saspy/) or try the offline interpreter with three rows of data.

## Try it offline

Install [pipx](https://pipx.pypa.io/) and Git, and use Python 3.11 or later on macOS, Linux or Windows.

```sh
pipx install "git+https://github.com/hafiz122/stepterm.git@v0.1.0"
stepterm --demo
```

Paste the following block into the editor. Type `:run` on a new line and press Enter to submit it.

```sas
data sales;
  input product $ revenue;
  datalines;
Apple 120
Orange 80
Banana 100
;
run;

proc means data=sales;
  var revenue;
run;
```

```text
NOTE: WORK.SALES created with 3 observations.
Variable  N  Mean  Std Dev  Min  Max
revenue   3   100       20   80  120
```

The table stays in memory until you close the session. Try `proc print data=sales; run;` and submit it with another `:run`.

### Edit a block

Enter adds a line. Move the cursor to edit earlier lines, press Tab for completions, or use Up in an empty editor to recall a submitted block. History lives in memory for this session. Ctrl-C discards edits. Ctrl-D on an empty buffer exits.

| Command on its own line | Action |
| --- | --- |
| `:run` | Submit the entire block once |
| `:clear` | Discard the block |
| `:load file.sas` | Append a local file to the editor for review |
| `:log` | Show the previous submission's log again |
| `:help` | List the commands |
| `:quit` | Close the session and discard pending edits |

### Run a script

From a checkout, run the [sales example](examples/sales.sas) or the [missing values example](examples/missing.sas).

```sh
stepterm --demo examples/sales.sas
stepterm --demo < examples/missing.sas > results.txt 2> run.log
```

Files and pipes accept UTF-8 SAS source. They run once without editor commands. Standard output carries the listing. Standard error carries logs and diagnostics. A file argument takes precedence over a pipe.

| Exit code | Meaning |
| --- | --- |
| 0 | Successful batch run or normal editor exit |
| 1 | The submitted program reported an error |
| 2 | Invalid arguments or unreadable input |
| 3 | SASPy dependency, configuration or session failure |
| 130 | Execution interrupted |

## Connect to SAS

A real session requires authorized access to a SAS environment and a working [SASPy configuration](https://sassoftware.github.io/saspy/configuration.html). The optional dependency includes Java components covered by [separate SAS terms](https://github.com/sassoftware/saspy/blob/main/LICENSE.md). Review these before installing it.

For an existing pipx installation, add SASPy to Stepterm's isolated environment.

```sh
pipx inject stepterm "saspy>=5.110,<6"
stepterm --profile production
stepterm --config /path/to/sascfg_personal.py --profile production analysis.sas
```

From a source checkout, `python -m pip install ".[saspy]"` installs the same extra in your active virtual environment.

- Stepterm defaults to `~/.config/saspy/sascfg_personal.py`. Use `--config` for another trusted file. SASPy configurations execute Python code.
- Use the profile name from `SAS_config_names`. If the file has only one profile, you can omit `--profile`. Batch runs disable SASPy prompts, so configure authentication in advance.
- The profile determines the connection, for example SAS 9.4 over SSH or IOM, or SAS Viya Compute over HTTPS. Install any profile-specific requirements in the same environment.
- One session preserves WORK tables and macros across submissions. Stepterm requests text listings and resets `PROC PRINTTO` redirection after each submission. See [SASPy limitations](https://sassoftware.github.io/saspy/limitations.html).
- A failed connection never selects demo mode. After a lost response or interruption, check the server before rerunning code. The server may have executed it. Stepterm never resubmits automatically.

Keep credentials outside SAS source and version control. Logs can contain submitted statements, paths and data. Review them before sharing.

## What the demo understands

The offline interpreter uses Python's standard library and runs entirely in memory. It accepts these forms, case-insensitively.

| Feature | Supported form |
| --- | --- |
| Tables | `DATA name;` or `DATA work.name;` |
| Columns | `INPUT product $ revenue;` for character and numeric fields |
| Records | `DATALINES;` followed by one whitespace-separated row per line, then a line containing only `;` |
| Listings | `PROC PRINT DATA=name;` |
| Statistics | `PROC MEANS DATA=name;` reports N, mean, sample standard deviation, minimum and maximum |
| Selection | Optional `VAR col1 col2;` in either procedure |

End every step with `RUN;`. Use `.` for missing numeric values. Each statistic excludes missing values in its column. Sample standard deviation is missing when fewer than two values remain. Character fields are single tokens. The demo does not implement macros, formats, comments, SQL, external files, or a full SAS parser. Unsupported statements stop the submission with a line number.

## Development and licensing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the offline suite and the opt-in live test. Public CI tests the adapter with simulated SAS sessions. Live SAS 9.4 and Viya connections have not been verified for v0.1.0.

Stepterm is an independent project distributed under [Apache-2.0](LICENSE). This repository and its release packages contain no SAS runtime or Java client binaries. SAS and SAS Viya are trademarks of SAS Institute Inc.

Future work includes a full-screen editor, a dataset browser, more offline operations, and distribution through PyPI and Homebrew.
