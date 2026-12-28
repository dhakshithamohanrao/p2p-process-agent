"""Links in the documents must work, and their main numbers must match the stored results."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGES = [ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md"))]


def stored(name):
    return json.loads((ROOT / "docs" / "results" / f"{name}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_links_to_files_work(page):
    links = re.findall(r"\]\(([^)#]+)", page.read_text(encoding="utf-8"))
    missing = [x for x in links if "://" not in x and not (page.parent / x).exists()]
    assert missing == []


def test_the_main_numbers_match():
    gap = stored("process")["comparisons"]["payment_block_vendor_invoice"]
    ranges = stored("what_if")["ranges"]
    warning = stored("early_warning")["against_best_rule"]
    words = [
        f"{gap['simple_gap']:.1f}", f"{gap['like_for_like_gap']:.1f}",
        f"{gap['low']:.1f}", f"{gap['high']:.1f}",
    ]  # fmt: skip
    two = [f"{ranges['two_runs'][k]:.1f}" for k in ("from_days", "to_days")]
    readme = PAGES[0].read_text(encoding="utf-8")
    english = (ROOT / "docs" / "proposal_en.md").read_text(encoding="utf-8")
    german = (ROOT / "docs" / "proposal_de.md").read_text(encoding="utf-8")
    for word in words + two:
        assert word in readme and word in english and word.replace(".", ",") in german
    for change in ranges.values():
        for value in change.values():
            assert f"{value:.1f}" in english and f"{value:.1f}".replace(".", ",") in german
    fair = stored("agent")["fair_test"]["systems"]
    page = (ROOT / "docs" / "fair_test.md").read_text(encoding="utf-8")
    for run in fair.values():
        spread = f"({run['low']:.0%} to {run['high']:.0%})"
        assert f"{run['share_correct']:.0%}" in page and spread in page
        for right, asked in run["by_kind"].values():
            assert f"{right / asked:.0%}" in page
    assert f"**{fair['full agent']['share_correct']:.0%}** right" in readme
    for method in ("closest deadline", "LightGBM", "random"):
        assert f"{warning[method]['right_of_50']:.1f}" in readme
