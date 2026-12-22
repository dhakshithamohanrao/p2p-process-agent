"""The committed reports must be what the code produces from the real database."""

from __future__ import annotations

import json

import pytest

from pipeline.checks import published_checks, rule_checks
from reports.make import DOCS, bottleneck_report, data_report
from reports.numbers import data_numbers, process_numbers


@pytest.mark.full_data
def test_the_committed_reports_are_up_to_date(full_db):
    models = json.loads((DOCS / "results" / "process_models.json").read_text(encoding="utf-8"))
    checks = published_checks(full_db) + rule_checks(full_db)
    fresh = data_report(data_numbers(full_db), checks)
    assert (DOCS / "data_report.md").read_text(encoding="utf-8") == fresh
    fresh = bottleneck_report(process_numbers(full_db), models)
    assert (DOCS / "bottleneck_report.md").read_text(encoding="utf-8") == fresh


def test_no_user_id_appears_in_the_reports():
    for path in [*DOCS.rglob("*.md"), *DOCS.rglob("*.json")]:
        assert "user_0" not in path.read_text(encoding="utf-8"), path
