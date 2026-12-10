"""A scripted model and a tiny data folder, so every test runs offline with every component real except the API."""

import copy
import json
from pathlib import Path

import duckdb

from modular_agents.interfaces.model import Capabilities, Model, ModelRequest, ModelResponse

USAGE = {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0, "cache_write_tokens": 0, "cost_usd": 0.001, "elapsed_ms": 1.0}


class ScriptedModel(Model):
    """Replies with the next response of a script, and keeps every request."""

    ref = "scripted"

    def __init__(self, *replies: ModelResponse):
        self.replies = list(replies)
        self.requests: list[ModelRequest] = []
        self.closed = False

    async def aclose(self) -> None:
        self.closed = True  # like AnthropicModel, whose HTTP client cannot send once closed

    async def complete(self, prompt, signal):
        if self.closed:
            raise RuntimeError("Cannot send a request, as the client has been closed.")
        self.requests.append(copy.deepcopy(ModelRequest(self.ref, prompt.system, prompt.messages, prompt.tools)))
        return self.replies.pop(0)

    async def stream(self, prompt, signal):
        yield {"type": "response_complete", "response": await self.complete(prompt, signal)}

    def capabilities(self):
        return Capabilities()


def tool_use(name: str, input: dict, id: str = "t1") -> ModelResponse:
    return ModelResponse([{"type": "tool_call", "id": id, "name": name, "input": input}], "tool_use", dict(USAGE))


def submit(value, explanation: str = "because") -> ModelResponse:
    return tool_use("submit_answer", {"value": value, "explanation": explanation}, id="submit")


def text(t: str) -> ModelResponse:
    return ModelResponse([{"type": "text", "text": t}], "end_turn", dict(USAGE))


def make_data_dir(root: Path) -> Path:
    """A data folder shaped like data/: a warehouse, four layer tiers, questions and an answer key."""
    data = root / "data"
    (data / "layer").mkdir(parents=True)
    con = duckdb.connect(str(data / "warehouse.duckdb"))
    con.execute("create table ord_hdr as select range as ord_id, range * 10.0 as gross_amt from range(60)")
    con.close()
    for t, name in enumerate(["t0_schema.sql", "t1_dictionary.yaml", "t2_metrics.yaml", "t3_knowledge.md"]):
        (data / "layer" / name).write_text(f"tier {t} documentation")
    (data / "questions.yaml").write_text(
        "questions:\n"
        "  - id: c01\n    question: How many orders are there?\n    answer_type: number\n    tier: 0\n    traps: []\n"
        "  - id: r01\n    question: Why did orders drop?\n    answer_type: rubric\n    tier: 3\n    traps: []\n"
        "    rubric:\n      must_say: [an outage]\n      must_not_say: [demand fell]\n"
    )
    (data / "answer_key.json").write_text(json.dumps({
        "c01": {"answer_type": "number", "value": 60, "tolerance": 0.0001},
        "r01": {"answer_type": "rubric"},
    }))
    return data
