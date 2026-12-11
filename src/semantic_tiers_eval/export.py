"""Exports the graded results to one JSON file, the source of every number in the report: uv run ste export

It reads the run log and the hand grades, grades every run like the summary does, and writes results/results.json. It
makes no model calls, so it is free to run again after a change to the grading or the hand grades.

Confidence intervals come from a bootstrap over questions: runs of one question are not independent (a question that is
hard at a tier fails all its repeats), so the questions are resampled, with all their runs, not the runs one by one."""

import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

import yaml

from semantic_tiers_eval import runlog
from semantic_tiers_eval.grading import answer_in_text, grade, load_hand_grades
from semantic_tiers_eval.summary import DEFAULT_GRADES, KINDS, TIERS, WRONG

DEFAULT_OUT = runlog.REPO_ROOT / "results" / "results.json"
BOOTSTRAP = 2000
SEED = 7


def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument("--data-dir", type=Path, default=runlog.DEFAULT_DATA_DIR, help="holds questions.yaml and answer_key.json (default data/)")
    p.add_argument("--log-dir", type=Path, default=runlog.DEFAULT_LOG_DIR, help="where experiments.jsonl is (default logs/)")
    p.add_argument("--grades", type=Path, default=DEFAULT_GRADES, help="hand grades of the rubric runs (default results/rubric_grades.yaml)")
    p.add_argument("--out", type=Path, default=DEFAULT_OUT, help="where to write the results (default results/results.json)")


def is_graded(r: dict) -> bool:
    return r["grade"]["result"] in ("correct", *WRONG)


def accuracy(runs: list[dict]) -> tuple[int, int]:
    graded = [r for r in runs if is_graded(r)]
    return sum(r["grade"]["result"] == "correct" for r in graded), len(graded)


def bootstrap(by_question: dict[str, list[dict]], stat, n: int = BOOTSTRAP) -> list[float] | None:
    """The 95% interval of stat(runs) when the questions are resampled with replacement, all runs of a question together."""
    ids = sorted(by_question)
    if not ids:
        return None
    rng = random.Random(SEED)
    values = []
    for _ in range(n):
        sample = [r for q in rng.choices(ids, k=len(ids)) for r in by_question[q]]
        if (v := stat(sample)) is not None:
            values.append(v)
    if not values:
        return None
    values.sort()
    return [round(values[int(0.025 * len(values))], 4), round(values[int(0.975 * len(values)) - 1], 4)]


def share(runs: list[dict]) -> float | None:
    c, n = accuracy(runs)
    return c / n if n else None


def tier_block(runs: list[dict], key: dict) -> dict:
    count = Counter(r["grade"]["result"] for r in runs)
    c, n = accuracy(runs)
    cost = sum(r["totals"]["cost_usd"] for r in runs)
    not_submitted = [r for r in runs if r["grade"]["result"] == "not_submitted"]
    by_q = defaultdict(list)
    for r in runs:
        by_q[r["question_id"]].append(r)
    return {
        "runs": len(runs), "graded": n, "correct": c, "accuracy": round(c / n, 4) if n else None,
        "accuracy_ci95": bootstrap(by_q, share),
        "confidently_wrong": count["wrong"], "trap_hits": sum(bool(r["grade"].get("trap_hit")) for r in runs),
        "declined": count["declined"], "not_submitted": count["not_submitted"],
        "not_submitted_with_right_answer_in_text": sum(answer_in_text(r, key[r["question_id"]]) for r in not_submitted),
        "rubric": {"correct": sum(r["grade"]["result"] == "correct" and r["question_id"][0] == "r" for r in runs),
                   "partial": count["partial"],
                   "wrong": sum(r["grade"]["result"] == "wrong" and r["question_id"][0] == "r" for r in runs),
                   "not_graded_yet": count["rubric"]},
        "mean_tool_calls": round(sum(r.get("tool_calls", 0) for r in runs) / len(runs), 2) if runs else None,
        "mean_tokens": round(sum(sum(r["totals"].get(f, 0) for f in runlog.TOKEN_FIELDS) for r in runs) / len(runs)) if runs else None,
        "cost_usd": round(cost, 4), "cost_per_run_usd": round(cost / len(runs), 4) if runs else None,
        "cost_per_correct_usd": round(cost / c, 4) if c else None,
    }


def step(lower: list[dict], higher: list[dict]) -> dict:
    """What adding one tier changes: the accuracy gain, with its interval from resampling questions in both tiers together."""
    by_q = defaultdict(lambda: ([], []))
    for r in lower:
        by_q[r["question_id"]][0].append(r)
    for r in higher:
        by_q[r["question_id"]][1].append(r)
    pairs = dict(by_q)

    def gain(sample_ids: list[str]) -> float | None:
        lo, hi = share([r for q in sample_ids for r in pairs[q][0]]), share([r for q in sample_ids for r in pairs[q][1]])
        return None if lo is None or hi is None else hi - lo

    ids = sorted(pairs)
    rng = random.Random(SEED)
    values = sorted(v for _ in range(BOOTSTRAP) if (v := gain(rng.choices(ids, k=len(ids)))) is not None)
    point = gain(ids)
    return {"accuracy_gain": round(point, 4) if point is not None else None,
            "accuracy_gain_ci95": [round(values[int(0.025 * len(values))], 4), round(values[int(0.975 * len(values)) - 1], 4)] if values else None}


def grid(runs: list[dict], label_of) -> dict:
    """label -> tier -> correct and graded, for the runs each label covers."""
    out: dict = defaultdict(lambda: {str(t): {"correct": 0, "graded": 0} for t in TIERS})
    for r in runs:
        for label in label_of(r):
            cell = out[label][str(r["tier"])]
            cell["graded"] += is_graded(r)
            cell["correct"] += r["grade"]["result"] == "correct"
    return dict(out)


def run(args: argparse.Namespace) -> None:
    key_path = args.data_dir / "answer_key.json"
    key = json.loads(key_path.read_text())
    key_sha = runlog.file_sha256(key_path)
    questions = yaml.safe_load((args.data_dir / "questions.yaml").read_text())["questions"]
    hand = load_hand_grades(args.grades)
    logged = runlog.read_log(args.log_dir / runlog.EXPERIMENTS_LOG)
    runs = [r for r in logged if r.get("answer_key_sha256") == key_sha]
    for r in runs:
        r["grade"] = grade(r, key, hand)
    failed = [r for r in runs if r["grade"]["result"] == "error"]
    runs = [r for r in runs if r["grade"]["result"] != "error"]
    q_by_id = {q["id"]: q for q in questions}
    auto = [r for r in runs if not r["question_id"].startswith("r")]
    rubric = [r for r in runs if r["question_id"].startswith("r")]
    by_tier = {t: [r for r in auto if r["tier"] == t] for t in TIERS}
    per_cell = Counter((r["question_id"], r["tier"]) for r in runs)

    results = {
        "generated_at": runlog.now().isoformat(),
        "setup": {
            "models": sorted({r["model"] for r in runs}), "temperatures": sorted({str(r.get("temperature")) for r in runs}),
            "commits": sorted({(r.get("git") or {}).get("commit") for r in runs}),
            "runs_with_uncommitted_changes": sum(bool((r.get("git") or {}).get("dirty")) for r in runs),
            "answer_key_sha256": key_sha, "warehouse_sha256": sorted({r.get("warehouse_sha256") for r in runs}),
            "questions": len(questions), "tiers": list(TIERS), "runs": len(runs),
            "runs_per_question_and_tier": sorted(set(per_cell.values())),
            "failed_runs_not_graded": [{"run_id": r["run_id"], "question_id": r["question_id"], "tier": r["tier"], "error": r["error"]} for r in failed],
            "runs_on_other_answer_keys": len(logged) - len(runs) - len(failed),
            "first_run": min(r["started_at"] for r in runs) if runs else None,
            "last_run": max(r["finished_at"] for r in runs) if runs else None,
            "bootstrap": {"resampled": "questions", "samples": BOOTSTRAP, "seed": SEED},
            "rubric_hand_grades": len(hand),
        },
        # the c, q and t questions, graded automatically: the main result
        "tiers": {str(t): tier_block(by_tier[t], key) for t in TIERS},
        "tier_steps": {f"{t - 1}->{t}": step(by_tier[t - 1], by_tier[t]) for t in TIERS if t > 0},
        # the r questions, graded by hand; complete once every submitted run has a hand grade
        "rubric_tiers": {str(t): tier_block([r for r in rubric if r["tier"] == t], key) for t in TIERS},
        "rubric_complete": not any(r["grade"]["result"] == "rubric" for r in rubric),
        # every question together, meaningful once the rubric is complete
        "all_tiers": {str(t): tier_block([r for r in runs if r["tier"] == t], key) for t in TIERS},
        "by_kind": grid(runs, lambda r: [KINDS.get(r["question_id"][0], "other")]),
        "by_trap": grid(runs, lambda r: q_by_id.get(r["question_id"], {}).get("traps") or []),
        "questions": [question_block(q, [r for r in runs if r["question_id"] == q["id"]], key[q["id"]]) for q in questions],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n")
    t = results["tiers"]
    left = sum(r["grade"]["result"] == "rubric" for r in rubric)
    print(f"Wrote {args.out}: {len(runs)} runs. Accuracy by tier on the automatically graded questions: "
          + ", ".join(f"{k} {v['accuracy']:.0%}" for k, v in t.items() if v["accuracy"] is not None)
          + f". Rubric runs graded by hand: {len(hand)}, left to grade: {left}.")


def question_block(q: dict, runs: list[dict], entry: dict) -> dict:
    cells = {}
    for t in TIERS:
        rs = sorted((r for r in runs if r["tier"] == t), key=lambda r: r["started_at"])
        c, n = accuracy(rs)
        cells[str(t)] = {"correct": c, "graded": n, "runs": [
            {"run_id": r["run_id"], "result": r["grade"]["result"], "end": r.get("end"),
             "value": (r.get("answer") or {}).get("value"), "trap_hit": bool(r["grade"].get("trap_hit")),
             "tool_calls": r.get("tool_calls", 0), "cost_usd": r["totals"]["cost_usd"]} for r in rs]}
    return {
        "id": q["id"], "kind": KINDS.get(q["id"][0], "other"), "question": q["question"], "answer_type": q["answer_type"],
        "needs_tier": q["tier"], "traps": q.get("traps") or [], "gold": entry.get("value"), "trap_value": entry.get("trap_value"),
        "tiers": cells,
        "cost_per_run_usd": round(sum(r["totals"]["cost_usd"] for r in runs) / len(runs), 4) if runs else None,
    }
