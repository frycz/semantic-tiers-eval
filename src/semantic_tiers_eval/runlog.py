"""Run log: finds a question on the experiment list, counts its earlier runs, and records every run with its tokens and cost.

Two JSONL files, one run per line: experiments.jsonl for questions on the list in questions.yaml, adhoc.jsonl for everything else.
The run counts are read from these logs, so they cannot drift from what was actually run."""

import difflib
import hashlib
import json
import re
import subprocess
import uuid
from collections import Counter
from collections.abc import Iterable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from modular_agents.composites.model.anthropic_model import PRICES
from modular_agents.interfaces.events import Decision, EventBus, InterceptableEvent, LoopEvent

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LOG_DIR = REPO_ROOT / "logs"
DEFAULT_DATA_DIR = REPO_ROOT / "data"
EXPERIMENTS_LOG = "experiments.jsonl"
ADHOC_LOG = "adhoc.jsonl"
TOKEN_FIELDS = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")


def normalize(text: str) -> str:
    """Lower case, single spaces, no trailing punctuation: what two askings of the same question share."""
    return re.sub(r"\s+", " ", text).strip().lower().rstrip(" ?.!")


def load_questions(data_dir: Path) -> list[dict]:
    return [{"id": q["id"], "question": q["question"]} for q in yaml.safe_load((data_dir / "questions.yaml").read_text())["questions"]]


def find_question(asked: str, questions: list[dict]) -> dict | None:
    """The listed question asked by id (`q05`) or by its text, ignoring case, spacing and trailing punctuation."""
    key = normalize(asked)
    return next((q for q in questions if key in (q["id"].lower(), normalize(q["question"]))), None)


def closest_questions(asked: str, questions: list[dict], n: int = 3) -> list[dict]:
    by_text = {normalize(q["question"]): q for q in questions}
    return [by_text[t] for t in difflib.get_close_matches(normalize(asked), list(by_text), n=n, cutoff=0.6)]


def read_log(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def earlier_runs(log_dir: Path, asked: str, listed: dict | None) -> list[dict]:
    """Earlier runs of a listed question by its id, or of an ad-hoc question by its normalized text."""
    if listed:
        return [r for r in read_log(log_dir / EXPERIMENTS_LOG) if r.get("question_id") == listed["id"]]
    key = normalize(asked)
    return [r for r in read_log(log_dir / ADHOC_LOG) if normalize(r.get("question", "")) == key]


def runs_by_tier(runs: list[dict]) -> str:
    counts = Counter(r.get("tier") for r in runs)
    return ", ".join(f"tier {t}: {n}" for t, n in sorted(counts.items(), key=lambda kv: str(kv[0])))


def append_record(log_dir: Path, record: dict) -> Path:
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / (EXPERIMENTS_LOG if record["kind"] == "experiment" else ADHOC_LOG)
    with path.open("a") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    return path


class UsageRecorder(EventBus):
    """Keeps the stop reason and usage of every model response, and passes every event on to an inner bus (the trace)."""

    def __init__(self, inner: EventBus | None = None):
        self.inner = inner
        self.responses: list[dict] = []

    def emit(self, e: LoopEvent) -> None:
        if e["type"] == "response":
            self.responses.append({"stop_reason": e["stop_reason"], "usage": dict(e["usage"])})
        if self.inner:
            self.inner.emit(e)

    async def intercept(self, e: InterceptableEvent) -> Decision:
        return await self.inner.intercept(e) if self.inner else "allow"


def git_info(path: Path, ignore: Iterable[Path] = ()) -> dict | None:
    """The commit of the repo at path and whether it has uncommitted changes, leaving out the folders in `ignore` (the run
    logs, which every run changes, so they would mark every run after the first as dirty)."""
    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True, check=True).stdout.strip()
    root = path.resolve()
    excluded = [f":(exclude){p.resolve().relative_to(root)}" for p in ignore if p.resolve().is_relative_to(root)]
    pathspec = ["--", ".", *excluded] if excluded else []
    try:
        return {"commit": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain", *pathspec))}
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def file_sha256(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def _text(blocks: list[dict]) -> str:
    return "".join(b.get("text", "") for b in blocks)


def response_details(responses: list[dict], messages: list[dict]) -> list[dict]:
    """One entry per model response: its usage next to what the model said and did, and what each tool returned.

    The loop appends one assistant message per response, so the n-th assistant message belongs to the n-th response."""
    results = {b["call_id"]: b for m in messages if m["role"] == "user" for b in m["content"] if b.get("type") == "tool_result"}
    assistant = [m for m in messages if m["role"] == "assistant"]
    out = []
    for n, r in enumerate(responses):
        entry = {"n": n + 1, "stop_reason": r["stop_reason"], **r["usage"]}
        if n < len(assistant):
            content = assistant[n]["content"]
            entry["text"] = _text([b for b in content if b["type"] == "text"])
            entry["thinking"] = _text([b for b in content if b["type"] == "thinking"])
            entry["tool_calls"] = [
                {"name": b["name"], "input": b["input"],
                 "result": _text(results[b["id"]]["content"]) if b["id"] in results else None,
                 "is_error": results[b["id"]]["is_error"] if b["id"] in results else None}
                for b in content if b["type"] == "tool_call"
            ]
        out.append(entry)
    return out


def totals(responses: list[dict]) -> dict:
    t: dict[str, Any] = {"model_calls": len(responses)}
    for f in TOKEN_FIELDS:
        t[f] = sum(r["usage"].get(f, 0) for r in responses)
    t["cost_usd"] = round(sum(r["usage"]["cost_usd"] for r in responses), 6)
    t["model_elapsed_ms"] = round(sum(r["usage"]["elapsed_ms"] for r in responses), 1)
    return t


def is_priced(model: str | None) -> bool:
    """Whether AnthropicModel has a price for the model. Runs of a model without one are logged at $0."""
    return model in PRICES


def unpriced_warning(model: str | None) -> str | None:
    if is_priced(model):
        return None
    return f"No price for {model} in AnthropicModel's PRICES: its runs will be logged at $0. Add it to anthropic_model.py first."


def mean(xs: list[float]) -> float | None:
    return sum(xs) / len(xs) if xs else None


def cost_estimate(runs: list[dict], model: str, plan: list[tuple[str, int]]) -> tuple[float, int]:
    """Estimated cost of a plan of (question id, tier) runs on a model, from earlier runs of that model: the mean cost of the
    same question at the same tier, else of that tier, else of all its runs. Returns the estimate and how many planned runs
    had no earlier run of the model to go by (counted at $0)."""
    runs = [r for r in runs if r.get("model") == model and r.get("totals")]
    cost = lambda rs: mean([r["totals"]["cost_usd"] for r in rs])
    overall = cost(runs)
    total, unknown = 0.0, 0
    for qid, tier in plan:
        same = cost([r for r in runs if r.get("question_id") == qid and r.get("tier") == tier])
        est = same if same is not None else cost([r for r in runs if r.get("tier") == tier])
        est = est if est is not None else overall
        if est is None:
            unknown += 1
        else:
            total += est
    return total, unknown


def new_run_id() -> str:
    return uuid.uuid4().hex


def now() -> datetime:
    return datetime.now(timezone.utc)
