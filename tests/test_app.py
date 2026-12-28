"""The service over HTTP, and the pages without a browser. No test needs a language model."""

from __future__ import annotations

import json
import shutil

import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from agent.brain import RecordedBrain
from api import client
from api.app import make_app
from api.service import EXAMPLES, Service
from mcp_server.store import Store

ENTRY = {"order_id": "1", "vendor": "v", "n_items": 1, "booked": "2018-09-01",
         "deadline": "2018-11-14", "days_left": 9.0, "vendor_late_rate": 0.5}  # fmt: skip
SECRET = "sk-very-secret"


class Broken:
    name, tokens = "broken", 0

    async def ask(self, *_):
        raise RuntimeError(f"401 for key {SECRET}")


@pytest.fixture
def folder(mini_db_path, tmp_path, monkeypatch):
    for name in ("P2P_MODEL", "P2P_PUBLIC", "P2P_DAILY_LIMIT"):
        monkeypatch.delenv(name, raising=False)
    shutil.copy(mini_db_path, tmp_path / "db.duckdb")
    week = {"n_open": 9, "rule": [ENTRY], "model": [ENTRY | {"score": 0.9, "reasons": []}]}
    lists = [week | {"monday": day} for day in ("2018-10-29", "2018-11-05")]
    (tmp_path / "warnings.json").write_text(json.dumps(lists), encoding="utf-8")
    return tmp_path


def service(folder, brain=None):
    return Service(folder / "db.duckdb", folder / "agent.sqlite", lambda: brain)


@pytest.fixture
def http(folder):
    with TestClient(make_app(service(folder))) as found:
        yield found


def lines(response):
    assert response.status_code == 200, response.text
    return [json.loads(line) for line in response.text.splitlines()]


EXAMPLE_IDS = [e["id"] for e in json.loads(EXAMPLES.read_text(encoding="utf-8"))]


@pytest.mark.full_data
@pytest.mark.parametrize("name", EXAMPLE_IDS)
def test_every_example_passes_the_checks_on_the_real_data(full_db, tmp_path, name):
    from pipeline.build import DATABASE

    full = Service(DATABASE, tmp_path / "agent.sqlite")
    with TestClient(make_app(full)) as http:
        *steps, answer = lines(http.post(f"/examples/{name}"))
    assert answer["status"] == ("refused" if name == "refusal" else "answered")
    assert "{{" not in answer["answer"] and answer["example"]
    assert len(steps) == {"refusal": 1, "proposal": 6}.get(name, 5)
    assert bool(answer["proposal"]) == (name == "proposal")


def test_without_a_model_only_examples_answer(http):
    status = http.get("/status").json()
    assert status["model"] is None and len(status["examples"]) == len(EXAMPLE_IDS)
    refused = http.post("/ask", json={"question": "Why is it slow?"})
    assert refused.status_code == 409 and "language model" in refused.json()["detail"]
    assert http.post("/examples/nothing").status_code == 409


def test_an_example_runs_the_real_tools(http):
    *steps, answer = lines(http.post("/examples/german"))
    assert [step["name"] for step in steps][1] == "Chose the tools"
    assert answer["status"] == "answered" and answer["evidence"][0]["value"] == 10
    assert http.get("/status").json()["questions_left"] == 50  # examples are free


def test_the_daily_limit(folder, monkeypatch):
    monkeypatch.setenv("P2P_MODEL", "recorded")
    monkeypatch.setenv("P2P_DAILY_LIMIT", "1")
    refusal = {"language": "en", "answerable": False, "kind": "fact", "reason": "No dates.",
               "closest_question": ""}  # fmt: skip
    brain = RecordedBrain([{"step": "scope", "reply": refusal}])
    with TestClient(make_app(service(folder, brain))) as http:
        assert lines(http.post("/ask", json={"question": "Any?"}))[-1]["answer"] == "No dates."
        second = http.post("/ask", json={"question": "Again?"})
    assert second.status_code == 409 and "limit" in second.json()["detail"]


def test_an_error_never_shows_a_key(folder, monkeypatch):
    monkeypatch.setenv("P2P_MODEL", "broken")
    with TestClient(make_app(service(folder, Broken()))) as http:
        response = http.post("/ask", json={"question": "Why?"})
    assert lines(response)[-1]["event"] == "error"
    assert SECRET not in response.text


def make_draft(folder):
    """A run that is paused at the approval, as the graph leaves it."""
    replies = [
        {"step": "scope", "reply": {"language": "en", "answerable": True, "kind": "proposal",
                                    "reason": "", "closest_question": ""}},
        {"step": "plan", "reply": [{"name": "waiting_time",
                                    "args": {"start": "invoice", "end": "clearing"}}]},
        {"step": "answer", "reply": {"text": "It takes {{$0.median_days}} days.",
                                     "confidence": "high"}},
        {"step": "propose", "reply": {"title": "Clear twice a week",
                                      "body": "Now it takes {{$0.median_days}} days. Try it."}},
    ]  # fmt: skip
    found = service(folder)
    found.examples = {"p": {"id": "p", "question": "Suggest a change", "replies": replies}}
    with TestClient(make_app(found)) as http:
        return lines(http.post("/examples/p"))[-1]["proposal"]["thread_id"]


def test_a_draft_survives_a_restart_and_is_decided_once(folder):
    thread = make_draft(folder)
    with TestClient(make_app(service(folder))) as http:  # a new service, as after a restart
        (draft,) = http.get("/proposals").json()["waiting"]
        assert draft["thread_id"] == thread and "10" in draft["body"]
        choice = {"approved": True, "title": draft["title"], "body": draft["body"] + " Changed."}
        nobody = http.post(f"/proposals/{thread}", json=choice | {"person": " "})
        assert nobody.status_code == 409 and Store(folder / "agent.sqlite").proposals() == []
        saved = http.post(f"/proposals/{thread}", json=choice | {"person": "Dana"}).json()
        assert saved["status"] == "saved"
        assert http.post(f"/proposals/{thread}", json=choice | {"person": "Eve"}).status_code == 409
        after = http.get("/proposals").json()
    assert after["waiting"] == [] and len(after["saved"]) == 1
    assert after["saved"][0]["body"].endswith("Changed.") and after["saved"][0]["person"] == "Dana"


def test_nobody_can_approve_on_a_public_page(folder, monkeypatch):
    thread = make_draft(folder)
    monkeypatch.setenv("P2P_PUBLIC", "1")
    choice = {"approved": True, "person": "Dana", "title": "Clear", "body": "x" * 30}
    with TestClient(make_app(service(folder))) as http:
        assert http.post(f"/proposals/{thread}", json=choice).status_code == 409
        assert len(http.get("/proposals").json()["waiting"]) == 1


def test_other_host_names_are_rejected(http):
    assert http.get("/status", headers={"host": "evil.example"}).status_code == 400


def test_the_limit_counts_exactly(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    assert [store.count_question(2) for _ in range(4)] == [True, True, False, False]
    assert store.used_today() == 2 and not store.count_question(0)


# The pages. Their HTTP calls go straight to the service in this process.


@pytest.fixture
def pages(http, monkeypatch):
    import streamlit as st

    st.cache_data.clear()

    def call(method, path, **options):
        response = http.request(method, path, **options)
        client._check(response)
        return response.json()

    def events(path, **options):
        yield from lines(http.post(path, **options))

    monkeypatch.setattr(client, "call", call)
    monkeypatch.setattr(client, "events", events)
    return AppTest.from_file("../streamlit_app.py", default_timeout=30).run()


def test_ask_page_shows_an_example_with_its_evidence(pages):
    assert not pages.exception
    assert pages.chat_input[0].disabled and "language model" in pages.info[0].value
    german = next(o for o in pages.pills[0].options if o.startswith("Wie"))
    pages.pills[0].set_value(german).run()
    assert not pages.exception
    text = " ".join(item.value for item in pages.markdown)
    assert "Im Median dauert es 10,0 Tage" in text
    assert any("prepared by hand" in item.value for item in pages.caption)
    assert pages.dataframe[0].value["Shown"][0] == "10,0"


def test_process_map_page(pages):
    pages.switch_page("app_pages/process_map.py").run()
    assert not pages.exception
    many = len(pages.dataframe[0].value)
    pages.selectbox(key="area").select("Packaging").run()
    assert not pages.exception and len(pages.dataframe[0].value) > 0
    pages.selectbox(key="area").select("All").run()
    pages.slider(key="least").set_value(40).run()
    assert 0 < len(pages.dataframe[0].value) < many
    pages.segmented_control(key="category").set_value("2way").run()
    assert not pages.exception


def test_early_warning_page(pages):
    pages.switch_page("app_pages/early_warning.py").run()
    assert not pages.exception and len(pages.dataframe[0].value) == 1
    assert not pages.warning
    pages.segmented_control(key="method").set_value("model").run()
    assert not pages.exception and "not a probability" in pages.warning[0].value
    pages.selectbox(key="monday").select("2018-09-03").run()
    assert "no list for 2018-09-03" in pages.error[0].value


def test_proposals_page(pages, folder):
    Store(folder / "agent.sqlite").wait("t1", "Suggest a change", "Clear twice", "A long body " * 3)
    pages.switch_page("app_pages/proposals.py").run()
    assert not pages.exception
    pages.button(key="yes_t1").click().run()
    assert "name of a person" in pages.error[0].value


def test_a_person_approves_on_the_page(folder, http, pages):
    thread = make_draft(folder)
    pages.switch_page("app_pages/proposals.py").run()
    pages.text_input(key=f"person_{thread}").set_value("Dana")
    pages.text_area(key=f"body_{thread}").set_value("Now it takes 10.0 days. Try it for a month.")
    pages.button(key=f"yes_{thread}").click().run()
    assert not pages.exception and pages.success[0].value == "The proposal is saved."
    (saved,) = Store(folder / "agent.sqlite").proposals()
    assert saved["person"] == "Dana" and saved["body"].endswith("for a month.")
    assert pages.expander[0].label == "Clear twice a week"


def test_what_if_page_shows_a_range(pages):
    pages.switch_page("app_pages/what_if.py").run()
    assert not pages.exception
    assert len(pages.metric) == 3 and all(" to " in m.value for m in pages.metric)


def test_the_warning_page_sends_a_question(pages, folder, monkeypatch):
    pages.switch_page("app_pages/early_warning.py").run()
    assert pages.button(key="ask_agent").disabled
    monkeypatch.setenv("P2P_MODEL", "broken")
    pages.run()
    pages.button(key="ask_agent").click().run()
    assert not pages.exception
    assert any("2018-10-29" in item.value for item in pages.markdown)


def test_an_empty_database_is_explained(tmp_path):
    with TestClient(make_app(database=tmp_path / "nothing.duckdb")) as http:
        response = http.get("/status")
    with pytest.raises(client.ServiceError, match="pipeline.build"):
        client._check(response)


def test_quality_page_shows_the_fair_test_before_the_practice_score(pages):
    pages.switch_page("app_pages/quality.py").run()
    assert not pages.exception
    assert "too friendly" in pages.info[0].value
    assert list(pages.table[0].value["System"])[0] == "full agent"
    for table in pages.table[:2]:
        assert "Wrong but sounds right" in table.value.columns


def test_pages_explain_a_stopped_service(monkeypatch):
    monkeypatch.setattr(client, "URL", "http://127.0.0.1:9")
    page = AppTest.from_file("../streamlit_app.py", default_timeout=30).run()
    assert not page.exception and "not running" in page.error[0].value
