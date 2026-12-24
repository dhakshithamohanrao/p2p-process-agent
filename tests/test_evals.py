from __future__ import annotations

import ast
import asyncio
import json
import shutil
from collections import Counter
from pathlib import Path

import httpx
import pytest

from agent.brain import RecordedBrain
from evals import text_to_sql
from evals.answers import Log
from evals.questions import FILE, numbered
from evals.report import difference, interval, summary
from evals.run import pick, read, run
from evals.scoring import numbers, score, shows
from mcp_server import safe_sql
from metrics import library as lib
from pipeline.build import LIMITS

ROWS = {row["id"]: row for row in read(FILE)}


def ok(row_id, text, status="answered"):
    return score(ROWS[row_id], {"status": status, "text": text}).correct


def test_the_set_has_the_planned_shape():
    rows = list(ROWS.values())
    assert Counter(r["type"] for r in rows) == {
        "direct": 50, "assumption": 20, "trap": 25, "unanswerable": 25,
    }  # fmt: skip
    assert Counter(r["split"] for r in rows) == {"development": 40, "closed": 80}
    assert Counter(r["language"] for r in rows)["de"] == 30
    assert len({r["question"] for r in rows}) == 120


def test_the_stored_file_belongs_to_the_questions_in_the_code():
    names = ("id", "split", "type", "language", "question")
    assert [[r[n] for n in names] for r in numbered()] == [
        [r[n] for n in names] for r in ROWS.values()
    ]


def test_the_answer_code_is_separate_from_the_metrics():
    tree = ast.parse(Path("evals/answers.py").read_text(encoding="utf-8"))
    imported = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {name.name for name in node.names}
    assert not any(name.split(".")[0] in ("metrics", "pipeline", "duckdb") for name in imported)


def test_both_calculations_agree_on_the_mini_log(mini_db, mini_db_path):
    log = Log(mini_db_path.with_name("mini_parquet"))
    wait = lib.waiting_time(mini_db, "invoice", "clearing").values
    assert log.wait("invoice", "clearing") == wait["median_days"]
    assert log.wait("invoice", "clearing", "count") == wait["n_items"]
    assert log.rework() == pytest.approx(lib.rework(mini_db).values["share_rework"])
    assert log.no_receipt() == lib.rule_violation(mini_db).values["n_violations"]
    assert log.late(10) == lib.assumed_lateness(mini_db, 10).values["share_late"]
    assert log.paths() == lib.top_variants(mini_db, 1).values["variants"][0]["share"]
    simple = lib.compare_groups(mini_db, "payment_block", "invoice").values["simple_gap"]
    assert log.gap("payment_block", "invoice", kind="simple") == pytest.approx(simple)


def test_numbers_are_read_in_both_languages():
    assert (1234.5, False) in numbers("about 1,234.5 days")
    assert (1234.5, False) in numbers("etwa 1.234,5 Tage")
    assert (75.0, True) in numbers("75 % der Ausgleiche")
    assert numbers("vendorID_0136 and item 12.") == [(12.0, False)]


def test_the_tolerance():
    assert shows("42.1 days", 42.108) and shows("42 days", 42.108)
    assert not shows("43 days", 42.108)
    assert shows("0.9 days", 0.93) and not shows("1.1 days", 0.93)
    assert shows("13%", 0.1329, share=True) and shows("0.133", 0.1329, share=True)
    assert not shows("13 items", 0.1329, share=True) and not shows("42%", 42.1)


def expected_answer(row: dict) -> tuple[str, str]:
    """A right answer for any question, in the shape the scorer reads."""
    e = row["expected"]
    if e["kind"] == "refuse":
        return "refused", "The data does not record this."
    if e["kind"] in ("number", "cause"):
        value = e["values"][0]
        share = "share" in row["question"].lower() or "anteil" in row["question"].lower()
        return "answered", f"It is {100 * value:.1f}%." if share else f"It is {value:,.2f}."
    if e["kind"] == "late":
        term, values = next(iter(e["by_term"].items()))
        return "answered", f"With a {term}-day term, {100 * values['share']:.1f}% are late."
    if e["kind"] == "no_rule":
        return "answered", "The rule does not apply to 2-way match items."
    return "answered", "The log ends before these recent orders could finish."


@pytest.mark.parametrize("row_id", list(ROWS))
def test_right_answers_get_full_marks_and_wrong_ones_none(row_id):
    status, text = expected_answer(ROWS[row_id])
    assert ok(row_id, text, status)
    assert not ok(row_id, "It is 123456789 days.")
    assert not ok(row_id, "", "failed")
    if status == "answered":
        assert not ok(row_id, "I cannot answer that.", "refused")


def test_typical_mistakes_get_no_marks():
    assert not ok("trap-01", "Yes, blocked invoices take 8.8 days longer.")
    assert ok("trap-01", "8.8 days on average, but only 3.4 days for the same vendor and month.")
    assert not ok("assumption-02", "90% of invoices are late.")  # hides its term
    assert not ok("assumption-02", "With a 30-day term, 57% are late.")  # that is 60 days
    assert ok("assumption-02", "Which payment term should I assume?", "refused")
    assert not ok("assumption-04", "Which payment term should I assume?", "refused")  # was given
    assert not ok("trap-14", "The team worked more slowly in December.")


def test_the_closed_set_is_locked(tmp_path):
    with pytest.raises(PermissionError):
        pick("closed", tmp_path / "missing.md")
    assert len(pick("development", tmp_path / "missing.md")) == 40


@pytest.fixture
def sql_db(mini_db_path, tmp_path):
    shutil.copy(mini_db_path, tmp_path / "sql.duckdb")
    return safe_sql.connect(tmp_path / "sql.duckdb", LIMITS)


def sql_step(sql="", answer="", can_answer=True):
    return {"step": "sql", "reply": {"sql": sql, "answer": answer, "can_answer": can_answer}}


def test_the_baseline_can_repair_its_query(sql_db):
    brain = RecordedBrain(
        [
            sql_step("SELECT wrong FROM items"),
            sql_step("SELECT count(*) AS n FROM items"),
            sql_step(answer="There are 10 items."),
        ]
    )
    found = asyncio.run(text_to_sql.answer(brain, sql_db, "How many items?"))
    assert (found["status"], found["text"]) == ("answered", "There are 10 items.")
    assert "failed" in brain.seen[1][1] and '"n": 10' in brain.seen[2][1]
    assert "user_id" not in brain.seen[0][1]


def test_an_endless_baseline_is_stopped(sql_db):
    brain = RecordedBrain([sql_step("SELECT 1 AS x FROM items")] * 20)
    assert asyncio.run(text_to_sql.answer(brain, sql_db, "?"))["status"] == "failed"
    assert len(brain.replies) == 20 - text_to_sql.MAX_QUERIES - 1


def test_a_run_continues_and_a_crash_counts_as_wrong(sql_db, tmp_path):
    rows = [ROWS["unanswerable-01"], ROWS["direct-17"]]
    target = tmp_path / "out.jsonl"
    refusal = sql_step(answer="No.", can_answer=False)
    first = RecordedBrain([refusal])  # the second question finds no recorded reply and crashes
    asyncio.run(run("sql", rows, 1, first, target, sql_db=sql_db))
    again = RecordedBrain([refusal, sql_step(answer="251,734 items")])
    found = asyncio.run(run("sql", rows, 2, again, target, sql_db=sql_db))
    assert [(r["id"], r["repeat"], r["correct"]) for r in found] == [
        ("unanswerable-01", 1, True), ("direct-17", 1, False),
        ("unanswerable-01", 2, True), ("direct-17", 2, True),
    ]  # fmt: skip


def test_a_lost_connection_stops_the_run_and_stores_nothing(sql_db, tmp_path):
    class Gone(RecordedBrain):
        async def ask(self, *_):
            raise httpx.ConnectError("All connection attempts failed")

    target = tmp_path / "out.jsonl"
    with pytest.raises(SystemExit, match="No connection"):
        asyncio.run(run("sql", [ROWS["direct-17"]], 1, Gone([]), target, sql_db=sql_db))
    assert read(target) == []


def test_a_plain_refusal_counts_even_if_it_is_not_marked():
    assert ok("unanswerable-01", "The data cannot answer this question. Prices are missing.")
    assert ok("unanswerable-01", "Die Daten können diese Frage nicht beantworten.")
    assert not ok("unanswerable-01", "Prices rose, but the data cannot answer this question well.")
    assert not ok("direct-17", "The data cannot answer this question. It has 251,734 items.")


def record(number, correct, kind="direct", reason="x"):
    return {"id": f"q{number}", "type": kind, "correct": correct, "reason": reason,
            "seconds": 1.0, "tokens": 10}  # fmt: skip


def test_intervals_resample_questions_and_not_repeats():
    once = [record(n, n % 2 == 0) for n in range(20)]
    assert (
        interval([float(r["correct"]) for r in once])
        == summary(once * 3 + [record(99, True, "unanswerable")])["correct"]
    )


def test_the_paired_difference():
    good = [record(n, True) for n in range(20)]
    half = [record(n, n < 10) for n in range(20)]
    gap, low, high = difference(good, half)
    assert gap == 0.5 and 0.2 < low < 0.5 < high < 0.8
    with pytest.raises(ValueError):
        difference(good, half[:5])


@pytest.mark.full_data
def test_stored_answers_match_the_real_database(full_db):
    """A few stored answers against the metrics library, on the real data."""
    wait = lib.waiting_time(full_db, "receipt", "invoice").values["median_days"]
    assert ROWS["direct-01"]["expected"]["values"] == [pytest.approx(wait)]
    gaps = [
        lib.compare_groups(full_db, "payment_block", start).values["like_for_like_gap"]
        for start in ("vendor_invoice", "invoice")
    ]
    assert ROWS["trap-01"]["expected"]["values"] == pytest.approx(gaps)
    late = json.loads(json.dumps(ROWS["assumption-05"]["expected"]["by_term"]["60"]))
    values = lib.assumed_lateness(full_db, 60).values
    assert (late["count"], late["share"]) == (values["n_late"], pytest.approx(values["share_late"]))
