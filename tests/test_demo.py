import pytest

from stepterm.demo import DemoEngine


SALES = """data sales;
input Product $ revenue;
datalines;
Apple 120
Orange 80
Banana 100
;
run;
"""


def test_print_uses_the_same_work_table_on_the_next_call():
    engine = DemoEngine()
    created = engine.execute(SALES)
    assert not created.failed
    assert created.log == "NOTE: WORK.SALES created with 3 observations."
    result = engine.execute("PROC PRINT DATA = work.SaLes; RUN;")
    assert not result.failed
    assert result.output.splitlines() == [
        "Obs  Product  revenue",
        "  1  Apple        120",
        "  2  Orange        80",
        "  3  Banana       100",
    ]


@pytest.mark.parametrize(
    ("code", "line"),
    [
        ("\nproc sql; quit;", 2),
        ("proc print data=missing; run;", 1),
        ("data permanent.x; run;", 1),
        ("data sales;\ninput name name$;", 2),
        ("data sales;\ninput age;\ndatalines;\nabc\n;\nrun;", 4),
        ("data sales;\ninput age;\ndatalines;\n10 20\n;\nrun;", 4),
        ("data sales;\ninput age;\ndatalines; 10\n;\nrun;", 3),
        ("data sales;\ninput age;\ndatalines;\n10\n", 4),
        ("data sales;\ninput age;\ndatalines;\n10\n;\nrun", 6),
        ("data sales;\ninput age;\ndatalines;\n10\n;\nquit;", 6),
    ],
)
def test_errors_are_numbered_and_never_replace_a_working_table(code, line):
    engine = DemoEngine()
    engine.execute(SALES)
    result = engine.execute(code)
    assert result.failed
    assert "ERROR" in result.log and f"line {line}" in result.log
    assert "Apple" in engine.execute("proc print data=sales; run;").output


def test_sessions_do_not_share_data():
    engine = DemoEngine()
    engine.execute(SALES)
    assert DemoEngine().execute("proc print data=sales; run;").failed
    engine.close()
    assert engine.execute("proc print data=sales; run;").failed


def test_means_defaults_to_numeric_columns_and_uses_sample_deviation():
    result = DemoEngine().execute(SALES + "proc means data=sales; run;")
    assert not result.failed
    assert (
        result.output.split()
        == "Variable N Mean Std Dev Min Max revenue 3 100 20 80 120".split()
    )


def test_var_preserves_requested_order_and_means_skips_missing_values():
    result = DemoEngine().execute("""DATA Work.Trials;
    input Group$ Time Score Skipped;
    datalines;
    A 1.5 . .
    B 2.5 -10 .
    C 3.5 . .
    ;
    RUN;
    proc print data=TRIALS; var score group; run;
    PROC MEANS data=work.TRIALS;
    VAR skipped time score;
    run;
    """)
    assert not result.failed
    listing, summary = result.output.split("\n\n")
    assert listing.split() == "Obs Score Group 1 . A 2 -10 B 3 . C".split()
    assert [row.split() for row in summary.splitlines()[1:]] == [
        ["Skipped", "0", ".", ".", ".", "."],
        ["Time", "3", "2.5", "1", "1.5", "3.5"],
        ["Score", "1", "-10", ".", "-10", "-10"],
    ]


@pytest.mark.parametrize(
    "statement",
    [
        "var;",
        "var unknown;",
        "var product;",
        "var revenue Revenue;",
        "class product;",
    ],
)
def test_invalid_means_options_report_the_var_line(statement):
    result = DemoEngine().execute(SALES + f"proc means data=sales;\n{statement}\nrun;")
    assert result.failed
    assert "line 10" in result.log


def test_extreme_values_report_statistics_overflow_instead_of_crashing():
    code = "data x; input n; datalines;\n-1.7e308\n1.7e308\n;\nrun;\nproc means data=x; run;"
    result = DemoEngine().execute(code)
    assert result.failed
    assert "line 6" in result.log and "range" in result.log
