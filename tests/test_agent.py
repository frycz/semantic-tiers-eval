import argparse
import asyncio
import json

import pytest

from semantic_tiers_eval import build_warehouse_analyst, runlog
from semantic_tiers_eval.cli import run_one
from semantic_tiers_eval.prompts import system_prompt
from semantic_tiers_eval.tools import SqlTool
from tests.helpers import ScriptedModel, make_data_dir, submit, text, tool_use


@pytest.fixture
def data(tmp_path):
    return make_data_dir(tmp_path)


def sql(data, query):
    async def go():
        tool = SqlTool(data / "warehouse.duckdb")
        try:
            return await tool.execute({"query": query})
        finally:
            await tool.aclose()
    out = asyncio.run(go())
    return out.content[0]["text"], out.is_error


def test_sql_returns_tab_separated_rows_and_caps_them(data):
    result, error = sql(data, "select ord_id, gross_amt from ord_hdr order by ord_id")
    lines = result.splitlines()
    assert not error and lines[0] == "ord_id\tgross_amt" and lines[1] == "0\t0.0"
    assert len(lines) == 52 and lines[-1] == "(50 of 60 rows shown)"
    assert sql(data, "select * from ord_hdr where ord_id < 0")[0].endswith("(0 rows)")


@pytest.mark.parametrize("query", [
    "create table x as select 1",
    "attach 'other.duckdb'",
    "select * from read_csv('/etc/hosts')",
    "install httpfs",
    "set threads = 1",
    "select 1; select 2",
])
def test_sql_is_a_read_only_sandbox(data, query):
    assert sql(data, query)[1] is True


def test_tier_prompts_are_cumulative(data):
    prompts = ["".join(b["text"] for b in system_prompt(data / "layer", t)) for t in range(4)]
    assert "tier 0 documentation" in prompts[0] and "tier 1 documentation" not in prompts[0]
    assert all(f"tier {t} documentation" in prompts[3] for t in range(4))


def run_agent(data, *replies):
    model = ScriptedModel(*replies)
    agent = build_warehouse_analyst(data / "warehouse.duckdb", data / "layer", 3, model)

    async def go():
        async with agent:
            return await agent.run("How many orders are there?")
    return asyncio.run(go()).state.data, model


def test_run_ends_right_after_submit(data):
    state, model = run_agent(data, tool_use("sql", {"query": "select count(*) from ord_hdr"}), submit(60))
    assert state["end"] == "submitted" and state["answer"]["value"] == 60 and state["tool_calls"] == 2
    assert len(model.requests) == 2  # no model call after the submit


def test_run_without_submit_ends_as_no_submit(data):
    state, _ = run_agent(data, text("There are 60 orders."))
    assert state["end"] == "no_submit" and "answer" not in state


def test_tool_call_limit_ends_the_run(data):
    state, _ = run_agent(data, *[tool_use("sql", {"query": "select 1"}, id=f"t{i}") for i in range(20)])
    assert state["end"] == "tool_limit" and state["tool_calls"] == 20


def test_run_is_logged_with_its_trace_setup_and_cost(data, tmp_path):
    args = argparse.Namespace(data_dir=data, log_dir=tmp_path / "logs", model="scripted", temperature=None)
    listed = {"id": "c01", "question": "How many orders are there?"}
    model = ScriptedModel(tool_use("sql", {"query": "select count(*) from ord_hdr"}), submit(60))
    record = asyncio.run(run_one(listed["question"], listed, 2, model, args))
    [logged] = runlog.read_log(tmp_path / "logs" / runlog.EXPERIMENTS_LOG)
    assert logged["run_id"] == record["run_id"] and logged["tier"] == 2 and logged["end"] == "submitted"
    assert logged["answer_key_sha256"] == runlog.file_sha256(data / "answer_key.json")
    assert len(logged["warehouse_sha256"]) == 64 and "commit" in (logged["git"] or {"commit": None})
    assert logged["totals"]["cost_usd"] == pytest.approx(0.002)
    calls = logged["responses"][0]["tool_calls"]
    assert calls[0]["input"] == {"query": "select count(*) from ord_hdr"} and calls[0]["result"].startswith("count_star()\n60")


def test_failed_run_is_logged_with_its_error_and_conversation(data, tmp_path):
    args = argparse.Namespace(data_dir=data, log_dir=tmp_path / "logs", model="scripted", temperature=None)
    model = ScriptedModel(tool_use("sql", {"query": "select 1"}))  # the script runs out: the second call raises
    record = asyncio.run(run_one("q", None, 0, model, args, reraise=False))
    assert record["end"] == "error" and record["error"].startswith("IndexError")
    assert record["responses"][0]["tool_calls"][0]["result"].startswith("1\n1")
    assert json.loads((tmp_path / "logs" / runlog.ADHOC_LOG).read_text())["run_id"] == record["run_id"]
