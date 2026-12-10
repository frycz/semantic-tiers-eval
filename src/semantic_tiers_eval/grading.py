"""Grades a logged run against data/answer_key.json, by the rules in docs/agent-with-semantic.md and the README.

grade() returns a dict with `result` and details. `result` is one of:
- correct, wrong: graded.
- declined: null submitted on a number, date or label question. Counts as wrong, but not as confidently wrong.
- not_submitted: the run ended without submit_answer (no_submit, tool_limit, max_tokens, refusal). Counts as wrong.
- error: the run failed with an exception, such as an API error or an interrupt. It says nothing about the agent, so it is
  not graded and counts neither as correct nor as wrong.
- rubric: an r question, graded on the explanation by a person or a judge, not here.
- unknown: the question id is not in the answer key."""

import re
from typing import Any

NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def parse_number(value: Any) -> tuple[float | None, list[str]]:
    """A number from a number or a string. Thousands separators, currency signs and spaces are dropped; a trailing % divides
    by 100, since the prompt asks for decimals. Returns the number and what was coerced, so it can be checked."""
    if isinstance(value, bool):
        return None, []
    if isinstance(value, (int, float)):
        return float(value), []
    if not isinstance(value, str):
        return None, []
    notes = ["parsed_from_string"]
    s = re.sub(r"[,\s$€£]|PLN|zł", "", value.strip())
    if s.endswith("%"):
        s, notes = s[:-1], notes + ["percent_given"]
    try:
        n = float(s)
    except ValueError:
        return None, []
    return (n / 100 if "percent_given" in notes else n), notes


def within(v: float, gold: float, tolerance: float) -> bool:
    return abs(v - gold) <= tolerance if gold == 0 else abs(v - gold) / abs(gold) <= tolerance


def _grade_number(value: Any, key: dict) -> dict:
    v, notes = parse_number(value)
    if v is None:
        return {"result": "wrong", "notes": ["not_a_number"]}
    out = {"result": "correct" if within(v, key["value"], key["tolerance"]) else "wrong", "notes": notes}
    trap = key.get("trap_value")
    if out["result"] == "wrong" and isinstance(trap, (int, float)) and within(v, trap, key["tolerance"]):
        out["trap_hit"] = True
    return out


def _grade_label(value: Any, explanation: str, key: dict) -> dict:
    """q21: the value names the gold group and no other; its ROAS is the number in the value, or else the first number in
    the explanation that is within the tolerance."""
    rows = key["value"]
    gold, others = rows[0]["grp"], [r["grp"] for r in rows[1:]]
    text = str(value).lower()
    if gold.lower() not in text or any(o.lower() in text for o in others):
        return {"result": "wrong", "notes": ["wrong_label"]}
    roas, tol = rows[0]["roas"], key["tolerance"]
    if nums := NUMBER.findall(str(value)):
        return {"result": "correct" if within(float(nums[0]), roas, tol) else "wrong", "notes": [] if within(float(nums[0]), roas, tol) else ["wrong_roas"]}
    if any(within(float(n), roas, tol) for n in NUMBER.findall(explanation or "")):
        return {"result": "correct", "notes": ["roas_from_explanation"]}
    return {"result": "wrong", "notes": ["no_roas"]}


def grade(run: dict, key: dict) -> dict:
    entry = key.get(run.get("question_id"))
    if entry is None:
        return {"result": "unknown"}
    if run.get("error"):
        return {"result": "error", "notes": [run["error"]]}
    if entry["answer_type"] == "rubric":
        return {"result": "rubric"}
    if run.get("end") != "submitted":
        return {"result": "not_submitted", "notes": [str(run.get("end"))]}
    answer = run.get("answer") or {}
    value = answer.get("value")
    if value is None:
        return {"result": "declined"}
    match entry["answer_type"]:
        case "number":
            return _grade_number(value, entry)
        case "date":
            return {"result": "correct" if str(value).strip() == entry["value"] else "wrong"}
        case "label":
            return _grade_label(value, answer.get("explanation", ""), entry)
    return {"result": "unknown"}


def gold_text(entry: dict) -> str:
    v = entry.get("value")
    if isinstance(v, list) and v and "grp" in v[0]:
        return f"{v[0]['grp']} {v[0]['roas']}"
    return f"{v:,}" if isinstance(v, (int, float)) else str(v)
