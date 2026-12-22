"""The MCP server, called the way a client calls it."""

from __future__ import annotations

import asyncio
import json
import shutil

import pytest
from fastmcp import Client

from mcp_server import safe_sql
from mcp_server.server import StaticToken, make_server
from mcp_server.store import NotApproved, Store
from pipeline.build import LIMITS


@pytest.fixture(scope="module")
def served(mini_db_path, tmp_path_factory):
    folder = tmp_path_factory.mktemp("server")
    database = folder / "copy.duckdb"  # locking is final, so the shared database stays unlocked
    shutil.copy(mini_db_path, database)
    return make_server(database, folder / "agent.sqlite"), Store(folder / "agent.sqlite")


def call(server, tool, **arguments):
    async def go():
        async with Client(server) as client:
            return await client.call_tool(tool, arguments, raise_on_error=False)

    result = asyncio.run(go())
    text = result.content[0].text if result.content else ""
    return (None, text) if result.is_error else (result.structured_content, text)


def test_the_tools_and_their_inputs(served):
    async def go():
        async with Client(served[0]) as client:
            return {tool.name: tool for tool in await client.list_tools()}

    tools = asyncio.run(go())
    assert set(tools) == {
        "describe_data", "waiting_time", "compare_groups", "key_figures", "top_variants",
        "check_rules", "trace_item", "early_warning", "what_if", "run_sql", "save_proposal",
    }  # fmt: skip
    writers = [name for name, tool in tools.items() if not tool.annotations.read_only_hint]
    assert writers == ["save_proposal"]


def test_every_result_is_stored_under_its_own_id(served):
    server, store = served
    first, _ = call(server, "waiting_time", start="invoice", end="clearing")
    second, _ = call(server, "waiting_time", start="invoice", end="clearing")
    assert first["result_id"] != second["result_id"]
    assert first["values"]["median_days"] == 10
    kept = store.result(first["result_id"])
    assert kept["content"]["values"] == first["values"]
    assert kept["arguments"]["start"] == "invoice"
    assert store.result("wait-unknown") is None


def test_the_warning_list(served):
    server, store = served
    result, text = call(server, "early_warning")
    assert result is None and "early_warning.run" in text

    entry = {"order_id": "1", "vendor": "v", "deadline": "2018-11-14", "days_left": 9.0}
    lists = [
        {"monday": day, "n_open": 9, "rule": [entry] * 3, "model": [entry | {"score": 0.9}]}
        for day in ("2018-10-29", "2018-11-05")
    ]
    (store.path.parent / "warnings.json").write_text(json.dumps(lists), encoding="utf-8")
    latest, _ = call(server, "early_warning", top=2)
    assert latest["values"]["monday"] == "2018-11-05"
    assert len(latest["values"]["warnings"]) == 2
    model, _ = call(server, "early_warning", monday="2018-10-29", method="model")
    assert latest["values"]["share_right_in_test"] == pytest.approx(0.54, abs=0.01)
    assert "not a probability" in " ".join(model["assumptions"])
    result, text = call(server, "early_warning", monday="2018-10-30")
    assert result is None and "2018-10-29 to 2018-11-05" in text


@pytest.mark.parametrize(
    ("tool", "arguments", "hint"),
    [
        ("key_figures", {"figure": "assumed_lateness"}, "choose term_days"),
        ("waiting_time", {"start": "invoice", "end": "receipt"}, "cannot measure"),
        ("waiting_time", {"start": "invoice", "end": "clearing", "spend_area": "X"}, "unknown"),
        ("key_figures", {"figure": "order_view", "category": "2way"}, "no filters"),
        ("trace_item", {"id": "9999"}, "no item"),
        ("run_sql", {"sql": "SELECT nothing FROM items"}, "nothing"),
    ],
)
def test_a_bad_call_explains_itself(served, tool, arguments, hint):
    result, text = call(served[0], tool, **arguments)
    assert result is None and hint in text


def test_the_other_tools_answer(served):
    server, _ = served
    for tool, arguments in [
        ("describe_data", {}),
        ("compare_groups", {"factor": "payment_block", "start": "invoice"}),
        ("key_figures", {"figure": "assumed_lateness", "term_days": 30}),
        ("key_figures", {"figure": "completion"}),
        ("key_figures", {"figure": "automation_share"}),
        ("top_variants", {"top": 2}),
        ("check_rules", {}),
        ("what_if", {"change": "both"}),
        ("key_figures", {"figure": "order_view"}),
    ]:
        result, text = call(server, tool, **arguments)
        assert result is not None, text
        assert result["verified"]


def test_a_trace_hides_the_user(served):
    one, _ = call(served[0], "trace_item", id="4001_00010")
    order, _ = call(served[0], "trace_item", id="4001")
    assert (one["values"]["n_steps"], order["values"]["n_steps"]) == (5, 9)
    assert "user_0" not in json.dumps(order)


def test_sql_is_marked_as_unverified_and_hides_users(served):
    result, _ = call(served[0], "run_sql", sql="SELECT * FROM events ORDER BY event_id")
    assert result["verified"] is False
    assert "user_0" not in json.dumps(result)
    nested = "WITH a AS (SELECT * FROM actions) SELECT * FROM a UNION ALL SELECT * FROM actions"
    result, _ = call(served[0], "run_sql", sql=nested)
    assert result["values"]["cut_off"] and "user_0" not in json.dumps(result)


ATTACKS = [
    "DROP TABLE items",
    "CREATE TEMP TABLE t AS SELECT 1",
    "INSERT INTO items SELECT * FROM items",
    "UPDATE items SET vendor = 'x'",
    "DELETE FROM items",
    "SELECT 1; DROP TABLE items",
    "SELECT * FROM read_csv('C:/Windows/win.ini')",
    "SELECT * FROM read_text('/etc/passwd')",
    "SELECT * FROM 'data.parquet'",
    "COPY items TO 'items.csv'",
    "ATTACH 'other.db'",
    "SET threads = 64",
    "SET enable_external_access = true",
    "PRAGMA database_list",
    "INSTALL httpfs",
    "SELECT * FROM duckdb_settings()",
    "SELECT * FROM information_schema.tables",
    "SELECT * FROM main.events",
    "SELECT * FROM copy.main.events",
    "SELECT user_id FROM events",
    "SELECT count(DISTINCT USER_ID) FROM actions",
    "SELECT (SELECT max(user_id) FROM main.events) FROM items",
    "not sql at all",
    "",
    "SELECT '" + "x" * 5_000 + "'",
]


@pytest.mark.parametrize("sql", ATTACKS)
def test_harmful_sql_is_refused(served, sql):
    result, _ = call(served[0], "run_sql", sql=sql)
    assert result is None


def test_a_slow_query_is_stopped(tmp_path, mini_db_path):
    shutil.copy(mini_db_path, tmp_path / "slow.duckdb")
    db = safe_sql.connect(tmp_path / "slow.duckdb", LIMITS)
    many = ", ".join(f"events e{i}" for i in range(12))
    with pytest.raises(safe_sql.UnsafeQuery, match="longer than"):
        safe_sql.run(db, f"SELECT count(e1.net_worth + e2.net_worth) FROM {many}", 0.5)
    assert safe_sql.run(db, "SELECT count(*) AS n FROM items")["rows"] == [{"n": 10}]


TITLE, BODY = "Two payment runs a week", "Clear invoices on Tuesday and Thursday."


def test_a_proposal_needs_the_approval_of_a_person(served):
    server, store = served
    request = {"title": TITLE, "body": BODY}
    result, text = call(server, "save_proposal", **request, approval_id="approval-" + "0" * 16)
    assert result is None and "approve" in text

    rejected = store.decide(TITLE, BODY, "A. Manager", approved=False)
    assert call(server, "save_proposal", **request, approval_id=rejected)[0] is None

    approved = store.decide(TITLE, BODY, "A. Manager", approved=True)
    changed = {"title": TITLE, "body": BODY + " And pay them twice."}
    result, text = call(server, "save_proposal", **changed, approval_id=approved)
    assert result is None and "changed" in text

    result, _ = call(server, "save_proposal", **request, approval_id=approved)
    assert result["proposal_id"].startswith("proposal-")
    with pytest.raises(NotApproved, match="already used"):
        store.save_proposal(TITLE, BODY, approved)
    assert [p["person"] for p in store.proposals()] == ["A. Manager"]


def test_an_approval_needs_a_name(served):
    with pytest.raises(ValueError, match="name"):
        served[1].decide(TITLE, BODY, "  ", approved=True)


def test_the_token_check():
    good = "a-long-enough-test-token-1234"
    verifier = StaticToken(good)
    assert asyncio.run(verifier.verify_token(good)) is not None
    assert asyncio.run(verifier.verify_token(good + "x")) is None
    with pytest.raises(ValueError):
        StaticToken("short")


def test_calls_over_http_without_a_token_are_refused(mini_db_path, tmp_path):
    from starlette.testclient import TestClient

    shutil.copy(mini_db_path, tmp_path / "http.duckdb")
    token = "a-long-enough-test-token-1234"
    server = make_server(tmp_path / "http.duckdb", tmp_path / "agent.sqlite", token)
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    accept = {"accept": "application/json, text/event-stream"}
    with TestClient(server.streamable_http_app(), base_url="http://127.0.0.1:8000") as client:
        assert client.post("/mcp", json=message, headers=accept).status_code == 401
        wrong = accept | {"authorization": "Bearer wrong"}
        assert client.post("/mcp", json=message, headers=wrong).status_code == 401
        right = accept | {"authorization": f"Bearer {token}"}
        assert client.post("/mcp", json=message, headers=right).status_code != 401


def test_a_separate_client_over_stdio(mini_db_path, tmp_path):
    """A second MCP client that starts the server as its own process, as an assistant would."""
    import sys
    from pathlib import Path

    from fastmcp.client.transports import StdioTransport

    shutil.copy(mini_db_path, tmp_path / "stdio.duckdb")
    code = (
        "import sys; from pathlib import Path; from mcp_server.server import make_server; "
        "make_server(Path(sys.argv[1]), Path(sys.argv[2])).run('stdio')"
    )
    files = [str(tmp_path / "stdio.duckdb"), str(tmp_path / "agent.sqlite")]
    root = str(Path(__file__).resolve().parents[1])
    transport = StdioTransport(sys.executable, ["-c", code, *files], cwd=root)
    result, text = call(transport, "waiting_time", start="invoice", end="clearing")
    assert result is not None, text
    assert result["values"]["median_days"] == 10
