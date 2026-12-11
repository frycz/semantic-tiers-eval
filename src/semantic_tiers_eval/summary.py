"""How well the agent did, per question and tier, graded from the run log: uv run ste summary [-f] [--model M] [--question q05]

Runs are graded when the summary is printed, so a change to the grading re-grades every past run without new model calls.
Only runs made on the current warehouse build are graded: the others were answered against different answers."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

import yaml

from semantic_tiers_eval import runlog
from semantic_tiers_eval.grading import grade, gold_text, load_hand_grades
from semantic_tiers_eval.trace import paint, section

TIERS = range(4)
KINDS = {"c": "controls", "q": "definitions", "t": "reporting rules", "r": "rubric"}
WRONG = ("wrong", "partial", "declined", "not_submitted")
DEFAULT_GRADES = runlog.REPO_ROOT / "results" / "rubric_grades.yaml"
MODES = ("full", "done", "missing")


def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument("--data-dir", type=Path, default=runlog.DEFAULT_DATA_DIR, help="holds questions.yaml and answer_key.json (default data/)")
    p.add_argument("--log-dir", type=Path, default=runlog.DEFAULT_LOG_DIR, help="where experiments.jsonl and adhoc.jsonl are")
    p.add_argument("--model", help="only runs of this model")
    p.add_argument("--grades", type=Path, default=DEFAULT_GRADES, help="hand grades of the rubric runs (default results/rubric_grades.yaml)")
    p.add_argument("--question", action="append", help="only this question id; repeatable")
    p.add_argument("--failures", "-f", action="store_true", help="also list every wrong run, and every rubric run with its explanation")
    p.add_argument("--mode", choices=MODES, default="full",
                   help="which questions the per-question grid shows: full = all, done = only those with runs, "
                        "missing = only those without a run at every tier (default full)")


def score(graded: list[dict]) -> tuple[int, int]:
    """Correct and graded counts; rubric and unknown runs are not graded."""
    g = [r for r in graded if r["grade"]["result"] in ("correct", *WRONG)]
    return sum(r["grade"]["result"] == "correct" for r in g), len(g)


def cell(graded: list[dict]) -> str:
    rubric = sum(r["grade"]["result"] == "rubric" for r in graded)
    if rubric:
        return f"{rubric} ?"
    correct, n = score(graded)
    return f"{correct}/{n}" if n else "-"


def pct(correct: int, n: int) -> str:
    return f"{correct / n:.0%}" if n else "-"


def run_cost(runs: list[dict]) -> float:
    return sum((r.get("totals") or {}).get("cost_usd", 0) for r in runs)


def grid(title: str, rows: dict[str, list[dict]], width: int, cost: bool = False) -> None:
    """One row per label, one column per tier, each cell correct/graded; with cost, the mean cost per run as well."""
    print(f"\n{section(title)}")
    print(" " * width + "".join(f"{f'tier {t}':>10}" for t in TIERS) + f"{'all':>10}" + (f"{'$/run':>10}" if cost else ""))
    for label, runs in rows.items():
        by_tier = [[r for r in runs if r["tier"] == t] for t in TIERS]
        c, n = score(runs)
        line = "".join(f"{cell(b):>10}" for b in by_tier) + f"{pct(c, n) if n else cell(runs):>10}"
        if cost:
            line += f"{f'{run_cost(runs) / len(runs):.4f}' if runs else '-':>10}"
        print(f"{label:<{width}}{line}")


def tier_stats(runs: list[dict]) -> None:
    print(f"\n{section('by tier')}")
    for t in TIERS:
        rs = [r for r in runs if r["tier"] == t]
        if not rs:
            print(f"tier {t}: no runs")
            continue
        c, n = score(rs)
        count = lambda res: sum(r["grade"]["result"] == res for r in rs)
        traps = sum(r["grade"].get("trap_hit", False) for r in rs)
        tok = sum(sum(r["totals"].get(f, 0) for f in runlog.TOKEN_FIELDS) for r in rs) / len(rs)
        calls = sum(r.get("tool_calls", 0) for r in rs) / len(rs)
        failed = count("error")
        print(f"{paint(f'tier {t}:', 'bold')} {c}/{n} correct ({pct(c, n)})"
              f" · confidently wrong {count('wrong')} (trap hit {traps}) · declined {count('declined')}"
              f" · not submitted {count('not_submitted')} · rubric ungraded {count('rubric')}"
              + (paint(f" · failed, not graded {failed}", "yellow") if failed else ""))
        print(paint(f"        per run: {calls:.1f} tool calls · {tok:,.0f} tokens", "dim"))


def cost_section(runs: list[dict], current: list[dict], adhoc: list[dict]) -> None:
    """What was spent: in total, by model, and per tier for the graded runs, with the cost per correct answer."""
    print(f"\n{section('cost')}")
    every = runs + adhoc
    stale = [r for r in runs if r not in current]
    failed = [r for r in every if r.get("error")]
    print(f"{paint('spent', 'bold')} {paint(f'${run_cost(every):.4f}', 'bold', 'cyan')} on {len(every)} runs "
          f"(graded on this build ${run_cost(current):.4f} · other builds ${run_cost(stale):.4f} · ad-hoc ${run_cost(adhoc):.4f})")
    if failed:
        print(f"  of which ${run_cost(failed):.4f} on {len(failed)} failed runs")
    models = sorted({r.get("model") for r in every}, key=str)
    if len(models) > 1:
        for m in models:
            rs = [r for r in every if r.get("model") == m]
            print(f"  {m}: ${run_cost(rs):.4f} on {len(rs)} runs")
    unpriced = sorted({str(r.get("model")) for r in every if not runlog.is_priced(r.get("model"))})
    if unpriced:
        print(paint(f"no price for {', '.join(unpriced)}: their runs are logged at $0, so the totals are too low", "yellow"))
    for t in TIERS:
        rs = [r for r in current if r["tier"] == t]
        if not rs:
            continue
        c, _ = score(rs)
        per_correct = f"${run_cost(rs) / c:.4f}" if c else "no correct answers"
        print(f"{paint(f'tier {t}:', 'bold')} ${run_cost(rs):.4f} on {len(rs)} runs · ${run_cost(rs) / len(rs):.4f} per run"
              f" · {per_correct} per correct answer")


def failures(runs: list[dict], key: dict) -> None:
    if failed := [r for r in runs if r["grade"]["result"] == "error"]:
        print(f"\n{section('failed runs, not graded')}")
        for r in sorted(failed, key=lambda r: (r["question_id"], r["tier"], r["started_at"])):
            print(f"{paint(r['question_id'], 'bold')} tier {r['tier']} · {paint(r['error'], 'yellow')} · run {r['run_id'][:8]}")
    print(f"\n{section('wrong runs')}")
    for r in sorted(runs, key=lambda r: (r["question_id"], r["tier"], r["started_at"])):
        g = r["grade"]
        if g["result"] not in WRONG or "hand_graded" in g.get("notes", []):
            continue
        value = (r.get("answer") or {}).get("value")
        notes = ", ".join(g.get("notes", []) + (["trap hit"] if g.get("trap_hit") else []))
        print(f"{paint(r['question_id'], 'bold')} tier {r['tier']} · {paint(g['result'], 'red')} · value {value!r}"
              f" · gold {gold_text(key[r['question_id']])}{f' · {notes}' if notes else ''} · run {r['run_id'][:8]}")
    print(f"\n{section('rubric runs, to grade by reading')}")
    for r in sorted(runs, key=lambda r: (r["question_id"], r["tier"], r["started_at"])):
        g = r["grade"]
        if g["result"] != "rubric" and "hand_graded" not in g.get("notes", []):
            continue
        rubric = key[r["question_id"]]["rubric"]
        graded = paint(f"graded {g['result']}", "bold") if g["result"] != "rubric" else paint("not graded yet", "yellow")
        print(f"\n{paint(r['question_id'], 'bold')} tier {r['tier']} · end {r.get('end')} · run {r['run_id'][:8]} · {graded}")
        print(paint(f"must say: {'; '.join(rubric['must_say'])}", "green"))
        print(paint(f"must not say: {'; '.join(rubric['must_not_say'])}", "red"))
        print((r.get("answer") or {}).get("explanation") or "(no explanation)")


def run(args: argparse.Namespace) -> None:
    key_path = args.data_dir / "answer_key.json"
    key = json.loads(key_path.read_text())
    key_sha = runlog.file_sha256(key_path)
    questions = yaml.safe_load((args.data_dir / "questions.yaml").read_text())["questions"]

    runs = runlog.read_log(args.log_dir / runlog.EXPERIMENTS_LOG)
    if args.model:
        runs = [r for r in runs if r.get("model") == args.model]
    if args.question:
        runs = [r for r in runs if r.get("question_id") in args.question]
    current = [r for r in runs if r.get("answer_key_sha256") == key_sha]
    stale = len(runs) - len(current)
    hand = load_hand_grades(args.grades)
    for r in current:
        r["grade"] = grade(r, key, hand)
    adhoc = [] if args.question else runlog.read_log(args.log_dir / runlog.ADHOC_LOG)
    if args.model:
        adhoc = [r for r in adhoc if r.get("model") == args.model]

    print(f"{paint('answer key', 'bold')} {key_sha[:8]} · {len(key)} questions")
    print(f"{paint('runs', 'bold')} {len(current)} on this build · {stale} on other builds (not graded) · {len(adhoc)} ad-hoc (not graded)")
    models = sorted({r.get("model") for r in current})
    if len(models) > 1:
        print(paint(f"several models mixed: {', '.join(models)}. Use --model to see one.", "yellow"))
    temperatures = sorted({str(r.get("temperature")) for r in current})
    if len(temperatures) > 1:
        print(paint(f"several temperatures mixed: {', '.join(temperatures)} (None = the API default)", "yellow"))
    dirty = sum(bool((r.get("git") or {}).get("dirty")) for r in current)
    if dirty:
        print(paint(f"{dirty} runs were made with uncommitted changes, so their code is not exactly known", "yellow"))
    if current:
        totals_and_grids(current, questions)
    if runs or adhoc:
        cost_section(runs, current, adhoc)

    by_q = defaultdict(list)
    for r in current:
        by_q[r["question_id"]].append(r)
    shown = [q for q in questions if not args.question or q["id"] in args.question]
    missing = [q for q in shown if any(not any(r["tier"] == t for r in by_q[q["id"]]) for t in TIERS)]
    shown = {"full": shown, "done": [q for q in shown if by_q[q["id"]]], "missing": missing}[args.mode]
    if shown:
        grid(f"by question, {args.mode} (correct/graded, - = not run, ? = rubric runs to read; "
             "needs = the lowest tier that should answer it)",
             {f"{q['id']} needs {q['tier']}": by_q[q["id"]] for q in shown}, 15, cost=True)
    if missing:
        print(f"\n{paint(f'{len(missing)} questions not run at every tier:', 'bold')} {' '.join(q['id'] for q in missing)}")
    else:
        print(f"\n{paint('every question has a run at every tier', 'bold', 'green')}")

    if args.failures and current:
        failures(current, key)


def totals_and_grids(current: list[dict], questions: list[dict]) -> None:
    """Overall accuracy, the per-tier stats and the grids by kind and by trap."""
    c, n = score(current)
    print(f"{paint('overall', 'bold')} {c}/{n} correct ({pct(c, n)})")
    tier_stats(current)

    by_kind = defaultdict(list)
    for r in current:
        by_kind[KINDS.get(r["question_id"][0], "other")].append(r)
    grid("by kind", {k: by_kind[k] for k in KINDS.values() if by_kind[k]}, 18)

    by_trap = defaultdict(list)
    traps = {q["id"]: q.get("traps", []) for q in questions}
    for r in current:
        for trap in traps.get(r["question_id"], []):
            by_trap[trap].append(r)
    if by_trap:
        width = max(map(len, by_trap)) + 2
        grid("by trap", dict(sorted(by_trap.items())), width)

