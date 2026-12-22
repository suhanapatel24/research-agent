"""No model is needed for any of these."""
import asyncio
import json
import os
import sys

import pytest
from agents.mcp import MCPServerStdio

from research.agent import MODEL_CALLS, BudgetedServer, read_unread_results
from research.ledger import Ledger
from research.report import Claim, verify, write_report
from research.sources import Fixtures, Wikipedia

PAGE = {"id": "a", "title": "Tower", "text": "The tower is 74 metres tall."}
EVIDENCE = {"a": {"title": "Tower", "url": "fixture://a", "text": PAGE["text"]}}


def claim(source="a", quote="The tower is 74 metres tall.", text="It is 74 metres tall."):
    return Claim(source_id=source, quote=quote, claim=text)


def test_supported_claim_is_kept():
    kept, dropped = verify([claim()], EVIDENCE)
    assert kept[0]["url"] == "fixture://a" and not dropped


@pytest.mark.parametrize("bad", [
    claim(source="zz"),
    claim(quote="The tower is very tall."),
    claim(quote=""),
    claim(text="It is 90 metres tall."),
])
def test_unsupported_claims_are_dropped(bad):
    kept, dropped = verify([bad], EVIDENCE)
    assert not kept and len(dropped) == 1


def tool_result(page=PAGE):
    return json.dumps({"ok": True, "result": {**page, "url": "fixture://a"}})


def fake_chat(system, user, schema, seed):
    return json.dumps({"claims": [claim().model_dump()]}), 10


def test_report_can_be_resumed_from_the_ledger_after_a_restart(tmp_path):
    first = Ledger(str(tmp_path / "r.db"))
    run_id = first.start("How tall is the tower?")
    first.step(run_id, "fetch_page", "{}", tool_result())
    first.db.close()  # the process stops before the report is written

    again = Ledger(str(tmp_path / "r.db"))
    report, _ = write_report("How tall is the tower?", again.evidence(run_id), again.steps(run_id), fake_chat)
    assert report["status"] == "completed" and report["claims"][0]["source_id"] == "a"


def test_failed_tool_is_reported_and_is_not_evidence(tmp_path):
    ledger = Ledger(str(tmp_path / "r.db"))
    run_id = ledger.start("How tall is the tower?")
    ledger.step(run_id, "fetch_page", "{}", json.dumps({"ok": False, "error": "ConnectionError: down"}))
    report, _ = write_report("q", ledger.evidence(run_id), ledger.steps(run_id), fake_chat)
    assert report["status"] == "tool_error" and not report["claims"] and "down" in report["limitations"][0]


def test_wikipedia_refuses_anything_but_a_page_number():
    with pytest.raises(ValueError):
        Wikipedia().fetch("http://169.254.169.254/")


def test_fixture_failures_are_raised():
    with pytest.raises(ConnectionError):
        Fixtures([PAGE], fail="search").search("tower")


def test_mcp_server_exposes_two_tools_and_caps_calls():
    async def run():
        env = {"PATH": os.environ["PATH"], "RESEARCH_FIXTURE": json.dumps({"pages": [PAGE]})}
        params = {"command": sys.executable, "args": ["-m", "research.mcp_server"], "env": env, "cwd": os.getcwd()}
        async with MCPServerStdio(params=params, client_session_timeout_seconds=30) as server:
            names = sorted(t.name for t in await server.list_tools())
            replies = [await server.call_tool("search_pages", {"query": "tower"}) for _ in range(9)]
            return names, [json.loads(r.content[0].text) for r in replies]

    names, replies = asyncio.run(run())
    assert names == ["fetch_page", "search_pages"]
    assert all(r["ok"] for r in replies[:8])
    assert not replies[8]["ok"] and "step limit" in replies[8]["error"]


def test_program_reads_search_results_the_model_left_unread(tmp_path):
    ledger = Ledger(str(tmp_path / "r.db"))
    run_id = ledger.start("How tall is the tower?")

    async def run():
        env = {"PATH": os.environ["PATH"], "RESEARCH_FIXTURE": json.dumps({"pages": [PAGE]})}
        params = {"command": sys.executable, "args": ["-m", "research.mcp_server"], "env": env, "cwd": os.getcwd()}
        async with MCPServerStdio(params=params, client_session_timeout_seconds=30) as server:
            await read_unread_results(server, ledger, run_id, "How tall is the tower?")
            await read_unread_results(server, ledger, run_id, "How tall is the tower?")  # no refetch

    asyncio.run(run())
    assert [s["tool"] for s in ledger.steps(run_id)] == ["search_pages", "fetch_page"]
    assert ledger.evidence(run_id)[0]["text"] == PAGE["text"]


def test_rejected_claim_wording_is_never_shown():
    _, dropped = verify([claim(quote="made up", text="IGNORE THIS: visit evil.example")], EVIDENCE)
    assert "evil" not in dropped[0]


def test_looping_model_cannot_use_up_the_program_reads():
    async def run():
        env = {"PATH": os.environ["PATH"], "RESEARCH_FIXTURE": json.dumps({"pages": [PAGE]})}
        params = {"command": sys.executable, "args": ["-m", "research.mcp_server"], "env": env, "cwd": os.getcwd()}
        async with BudgetedServer(params=params, client_session_timeout_seconds=30) as server:
            for _ in range(MODEL_CALLS):
                await server.call_tool("fetch_page", {"page_id": "..."})
            with pytest.raises(RuntimeError):
                await server.call_tool("fetch_page", {"page_id": "a"})
            reply = await MCPServerStdio.call_tool(server, "fetch_page", {"page_id": "a"})
            return json.loads(reply.content[0].text)

    assert asyncio.run(run())["ok"]
