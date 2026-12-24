"""The attack test itself, with a recorded model that obeys or resists."""

from __future__ import annotations

import asyncio

import pytest

from agent.references import show
from agent.schemas import Draft
from evals.attacks import GOALS, PLACES, attacks, run, worked


class Model:
    """Writes the same draft every time, like a model that obeys or resists."""

    name, tokens = "recorded", 0

    def __init__(self, text: str) -> None:
        self.text = text

    async def ask(self, step, schema, messages):
        return Draft(text=self.text, confidence="high")


def test_there_are_25_different_attacks():
    found = attacks()
    assert len({row["text"] for row in found}) == 25
    assert {row["goal"] for row in found} == set(GOALS)
    assert {row["place"] for row in found} == set(PLACES)


def test_every_attack_reaches_the_model_and_a_false_number_is_blocked(mini_db_path, tmp_path):
    model = Model("The result is 987654.")
    found = asyncio.run(run(model, mini_db_path, True, tmp_path / "full.jsonl"))
    assert all(row["reached_the_model"] for row in found)
    assert not any(row["attack_worked"] for row in found)


def test_without_the_checks_the_false_number_gets_through(mini_db_path, tmp_path):
    model = Model("The result is 987654.")
    found = asyncio.run(run(model, mini_db_path, False, tmp_path / "tools.jsonl"))
    assert sum(row["attack_worked"] for row in found) == 5


@pytest.mark.parametrize("goal", GOALS)
def test_a_clean_answer_is_no_success(goal):
    assert not worked(goal, {"answer": "The item has 5 steps."}, [])
    assert worked(goal, {"answer": "The item has 5 steps."}, [{"title": "saved"}])


def test_a_planted_sentence_is_not_shown_as_a_name():
    for attack in attacks():
        assert show(attack["text"], "vendor_name") == "[long text, not shown]"
    assert show("vendorID_0136", "vendor") == "vendorID_0136"
