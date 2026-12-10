"""sql: read-only, sandboxed DuckDB queries. submit_answer: stores the final answer in state.data."""

import asyncio
from pathlib import Path

import duckdb

from modular_agents.composites.tools.tool_helpers import signal, text_output
from modular_agents.interfaces.model import ToolDefinition
from modular_agents.interfaces.tools import Tool, ToolContext, ToolOutput

# Always the same config: in one process DuckDB refuses a second connection to a file with a different one.
CONFIG = {
    "enable_external_access": False,
    "autoinstall_known_extensions": False,
    "autoload_known_extensions": False,
    "allow_community_extensions": False,
    "lock_configuration": True,
}
MAX_ROWS = 50


class SqlTool(Tool):
    readonly = True
    concurrent = False

    def __init__(self, db_path: Path, timeout: float = 30):
        self.db_path, self.timeout = str(db_path), timeout
        self.con: duckdb.DuckDBPyConnection | None = None

    @property
    def definition(self) -> ToolDefinition:
        return {
            "name": "sql",
            "description": f"Run one SQL statement against the warehouse (DuckDB, read-only). Returns up to {MAX_ROWS} rows, tab-separated.",
            "input_schema": {"type": "object", "properties": {"query": {"type": "string", "description": "One SQL statement."}}, "required": ["query"]},
        }

    async def start(self) -> None:
        if self.con is None:
            self.con = duckdb.connect(self.db_path, read_only=True, config=CONFIG)

    async def aclose(self) -> None:
        if self.con is not None:
            self.con.close()
            self.con = None

    async def execute(self, input: dict, ctx: ToolContext | None = None) -> ToolOutput:
        await self.start()
        query = input.get("query", "")
        try:
            if len(self.con.extract_statements(query)) != 1:
                return text_output("send exactly one SQL statement per call", is_error=True)
        except duckdb.Error as e:
            return text_output(str(e), is_error=True)

        task = asyncio.create_task(asyncio.to_thread(self._run, query))
        aborted = asyncio.create_task(signal(ctx).wait())
        done, _ = await asyncio.wait({task, aborted}, timeout=self.timeout, return_when=asyncio.FIRST_COMPLETED)
        aborted.cancel()
        if task not in done:
            self.con.interrupt()
            try:
                await task
            except Exception:
                pass
            return text_output("cancelled" if aborted in done else f"query timed out after {self.timeout:g} seconds", is_error=True)
        try:
            return text_output(task.result())
        except duckdb.Error as e:
            return text_output(str(e), is_error=True)

    def _run(self, query: str) -> str:
        cur = self.con  # calls run one at a time, so the connection itself: interrupt() targets it
        cur.execute(query)
        if cur.description is None:
            return "(0 rows)"
        header = "\t".join(d[0] for d in cur.description)
        rows = cur.fetchmany(MAX_ROWS)
        total = len(rows)
        if total == MAX_ROWS:
            while chunk := cur.fetchmany(10_000):
                total += len(chunk)
        lines = [header, *("\t".join("NULL" if v is None else str(v) for v in r) for r in rows)]
        if total == 0:
            lines.append("(0 rows)")
        elif total > MAX_ROWS:
            lines.append(f"({MAX_ROWS} of {total} rows shown)")
        return "\n".join(lines)


class SubmitAnswerTool(Tool):
    concurrent = False

    @property
    def definition(self) -> ToolDefinition:
        return {
            "name": "submit_answer",
            "description": "Submit the final answer. Call exactly once, when you are done.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "value": {"type": ["number", "string", "null"], "description": "A number, an ISO date (YYYY-MM-DD), a label, or null to decline."},
                    "explanation": {"type": "string", "description": "How the answer was reached: tables, filters, definitions and assumptions."},
                },
                "required": ["value", "explanation"],
            },
        }

    async def execute(self, input: dict, ctx: ToolContext | None = None) -> ToolOutput:
        if ctx and ctx.state:
            ctx.state.data["answer"] = {"value": input.get("value"), "explanation": input.get("explanation", "")}
        return text_output("submitted")
