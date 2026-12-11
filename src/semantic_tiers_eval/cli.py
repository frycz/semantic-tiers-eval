"""ste: the semantic tiers eval's command line. From the repo root: uv run ste --help

Subcommands: ask (one question), batch (many runs), questions (list them), summary (graded results), fetch-data (the warehouse).
Every run is appended to the run log, see runlog.py. The repo's .env is loaded, so no --env-file is needed."""

import argparse
import asyncio
import os
import sys
import time
from pathlib import Path

from semantic_tiers_eval import build_warehouse_analyst, data, export, questions, runlog, summary
from semantic_tiers_eval.data import warehouse_sha256
from semantic_tiers_eval.prompts import system_prompt
from semantic_tiers_eval.trace import TraceBus, paint, section
from modular_agents.composites.model.anthropic_model import AnthropicModel
from modular_agents.interfaces.model import Model

EXAMPLES = """examples:
  uv run ste ask q05 --tier 1                      a listed question by id
  uv run ste ask "How many customers bought?"      any question; not on the list = ad-hoc
  uv run ste batch c01 q05 --tiers 0-3 --repeats 3
  uv run ste batch                                 every listed question, every tier, 3 times
  uv run ste questions | grep -i roas
  uv run ste questions q05 q22
  uv run ste summary -f
  uv run ste fetch-data                            download the warehouse (once)
  uv run ste export                                the graded results to results/results.json

run `uv run ste <command> --help` for the options of a command."""


def load_env(path: Path = runlog.REPO_ROOT / ".env") -> None:
    """Sets the variables in the repo's .env that are not already set, so the key and model need no --env-file."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip().removeprefix("export ")
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        os.environ.setdefault(name.strip(), value.strip().strip("'\""))


def parse_tiers(text: str) -> list[int]:
    """`0-3`, `0,2` or `1` to a list of tiers."""
    tiers: list[int] = []
    for part in text.split(","):
        lo, _, hi = part.strip().partition("-")
        tiers += range(int(lo), int(hi or lo) + 1)
    if not tiers or any(t not in range(4) for t in tiers):
        raise argparse.ArgumentTypeError(f"tiers must be within 0-3: {text}")
    return sorted(set(tiers))


def confirm(yes: bool) -> bool:
    if yes:
        return True
    if not sys.stdin.isatty():
        print("Not run: no terminal to ask in. Pass --yes to run without asking.")
        return False
    if input("Continue? [y/N] ").strip().lower() not in ("y", "yes"):
        print("Not run.")
        return False
    return True


def make_model(args: argparse.Namespace) -> AnthropicModel:
    return AnthropicModel(args.model, params={"temperature": args.temperature} if args.temperature is not None else None)


async def run_one(question: str, listed: dict | None, tier: int, model: Model, args: argparse.Namespace,
                  trace: TraceBus | None = None, reraise: bool = True) -> dict:
    """One run of one question at one tier, appended to the run log whatever happens. Returns the log record.
    With reraise=False an error in the run is only recorded in the record's `error`; an interrupt is always raised.

    The run starts and closes only its own tools. The model belongs to the caller, which shares it between runs and
    closes it once at the end: closing the agent would close the model's HTTP client, and every later run would fail."""
    layer_dir = args.data_dir / "layer"
    run_id = runlog.new_run_id()
    recorder = runlog.UsageRecorder(trace)
    agent = build_warehouse_analyst(
        db_path=args.data_dir / "warehouse.duckdb", layer_dir=layer_dir, tier=tier, model=model, events=recorder,
    )
    if trace:
        print(f"{section('run')} {paint(run_id, 'bold')}")
        print(section("system prompt"))
        print(paint("".join(b["text"] for b in system_prompt(layer_dir, tier)), "dim"))
        print(f"\n{section('question')}\n{paint(question, 'bold')}")
    record = {
        "run_id": run_id, "kind": "experiment" if listed else "adhoc",
        "question_id": listed["id"] if listed else None, "question": question, "tier": tier,
        "model": args.model, "temperature": args.temperature, "started_at": runlog.now().isoformat(),
        "git": runlog.git_info(runlog.REPO_ROOT, ignore=[runlog.DEFAULT_LOG_DIR, args.log_dir]),
        "answer_key_sha256": runlog.file_sha256(args.data_dir / "answer_key.json"),
        "warehouse_sha256": warehouse_sha256(args.data_dir),
    }
    t0 = time.monotonic()
    out = None
    try:
        try:
            await agent.harness.start()
            out = await agent.run(question)
        finally:
            await agent.harness.aclose()
    except BaseException as e:
        record["error"] = f"{type(e).__name__}: {e}"
        if reraise or not isinstance(e, Exception):
            raise
    finally:
        state = agent.state  # also after an error, so a failed run keeps its conversation
        data = state.data
        record.update({
            "finished_at": runlog.now().isoformat(), "elapsed_ms": round((time.monotonic() - t0) * 1000, 1),
            "end": "error" if out is None else data.get("end"), "tool_calls": data.get("tool_calls", 0),
            "answer": data.get("answer"), "totals": runlog.totals(recorder.responses),
            "responses": runlog.response_details(recorder.responses, state.messages),
        })
        path = runlog.append_record(args.log_dir, record)
        if trace and "error" in record:  # the traceback follows, so say here where the failed run went
            print(paint(f"\nrun {run_id} failed, logged in {path}", "red"), flush=True)
    return record


def cmd_ask(args: argparse.Namespace) -> None:
    if problem := data.warehouse_problem(args.data_dir):
        sys.exit(problem)
    qs = runlog.load_questions(args.data_dir)
    listed = runlog.find_question(args.question, qs)
    question = listed["question"] if listed else args.question
    runs = runlog.earlier_runs(args.log_dir, question, listed)
    by_tier = f" ({runlog.runs_by_tier(runs)})" if runs else ""
    if listed:
        print(f"{paint('On the experiment list', 'bold', 'green')} as {paint(listed['id'], 'bold')}: {question}")
        print(f"Run {len(runs)} times before{by_tier}. This run goes to {runlog.EXPERIMENTS_LOG}.")
    else:
        print(paint("Not on the experiment list.", "bold", "yellow"))
        for q in runlog.closest_questions(question, qs):
            print(f"  closest listed: {paint(q['id'], 'bold')} {q['question']}")
        print(f"Asked {len(runs)} times before as ad-hoc{by_tier}. This run goes to {runlog.ADHOC_LOG}.")
    if warning := runlog.unpriced_warning(args.model):
        print(paint(warning, "yellow"))
    if not confirm(args.yes):
        return

    trace = None if args.silent else TraceBus()
    record = asyncio.run(with_model(make_model(args), lambda model: run_one(question, listed, args.tier, model, args, trace)))
    if trace:
        print(f"\n{section('done')} {trace.calls} model calls · {paint(f'${trace.cost_usd:.4f}', 'bold', 'cyan')}\n")
    answer = record["answer"] or {}
    end = record["end"]
    print(f"{paint('end:', 'bold')}         {paint(str(end), 'green' if end == 'submitted' else 'red')}")
    print(f"{paint('tool calls:', 'bold')}  {record['tool_calls']}")
    print(f"{paint('value:', 'bold')}       {paint(str(answer.get('value')), 'bold', 'green')}")
    print(f"{paint('explanation:', 'bold')} {answer.get('explanation')}")
    log = runlog.EXPERIMENTS_LOG if listed else runlog.ADHOC_LOG
    print(paint(f"logged as run {len(runs) + 1} in {args.log_dir / log}, run id {record['run_id']}", "dim"))


async def with_model(model: Model, work):
    """Runs work(model) with the model started, and closes it afterwards, whatever happens."""
    await model.start()
    try:
        return await work(model)
    finally:
        await model.aclose()


MAX_ERRORS_IN_A_ROW = 3


async def run_batch(plan: list[tuple[dict, int]], model: Model, args: argparse.Namespace) -> list[dict]:
    """Runs the plan one run at a time with one shared model, printing one line per run. Returns the records of every
    run, failed ones included. Stops after MAX_ERRORS_IN_A_ROW failed runs in a row, since that is usually the key, the
    model name or the network, and before a run once `args.max_cost` is spent."""
    records, errors, cost = [], 0, 0.0
    max_cost = getattr(args, "max_cost", None)
    for n, (q, tier) in enumerate(plan, 1):
        if max_cost is not None and cost >= max_cost:
            print(paint(f"Stopped: ${cost:.4f} spent, the limit is ${max_cost:.2f}. {len(plan) - n + 1} runs not done.", "yellow"))
            break
        r = await run_one(q["question"], q, tier, model, args, reraise=False)
        head = f"[{n}/{len(plan)}] {q['id']} tier {tier} · {r['run_id'][:8]}"
        records.append(r)
        cost += r["totals"]["cost_usd"]
        if r.get("error"):
            errors += 1
            error = paint(f"error: {r['error']}", "red")
            print(f"{head} · {error} · total ${cost:.4f}", flush=True)
            if errors >= MAX_ERRORS_IN_A_ROW:
                print(paint(f"Stopped: {errors} errors in a row.", "red"))
                break
            continue
        errors = 0
        value = (r["answer"] or {}).get("value")
        print(f"{head} · {paint(str(r['end']), 'green' if r['end'] == 'submitted' else 'red')} · value {value!r}"
              f" · {r['tool_calls']} tool calls · ${r['totals']['cost_usd']:.4f} (total ${cost:.4f})", flush=True)
    return records


def cmd_batch(args: argparse.Namespace) -> None:
    if problem := data.warehouse_problem(args.data_dir):
        sys.exit(problem)
    qs = runlog.load_questions(args.data_dir)
    by_id = {q["id"]: q for q in qs}
    missing = [i for i in args.ids if i.lower() not in by_id]
    if missing:
        sys.exit(f"not on the list: {', '.join(missing)}")
    chosen = [by_id[i.lower()] for i in args.ids] if args.ids else qs
    plan = [(q, t) for q in chosen for t in args.tiers for _ in range(args.repeats)]
    earlier = sum(len([r for r in runlog.earlier_runs(args.log_dir, q["question"], q) if r.get("tier") in args.tiers]) for q in chosen)
    print(f"{len(chosen)} questions × tiers {','.join(map(str, args.tiers))} × {args.repeats} repeats = "
          f"{paint(f'{len(plan)} runs', 'bold')} on {args.model}, temperature "
          f"{args.temperature if args.temperature is not None else 'unset (the API default)'}")
    git = runlog.git_info(runlog.REPO_ROOT, ignore=[runlog.DEFAULT_LOG_DIR, args.log_dir])
    if git and git["dirty"] and not args.allow_dirty:
        sys.exit("Not run: the repo has uncommitted changes, so the runs could not be tied to a commit. "
                 "Commit first, or pass --allow-dirty.")
    if git and git["dirty"]:
        print(paint("The repo has uncommitted changes: the runs are logged as dirty.", "yellow"))
    print(f"These questions were run {earlier} times before at these tiers. The runs go to {runlog.EXPERIMENTS_LOG}.")
    estimate, unknown = runlog.cost_estimate(runlog.read_log(args.log_dir / runlog.EXPERIMENTS_LOG), args.model,
                                             [(q["id"], t) for q, t in plan])
    if unknown == len(plan):
        print(f"Estimated cost: unknown, no earlier runs of {args.model} to go by.")
    else:
        rest = f", plus {unknown} runs with nothing to go by" if unknown else ""
        print(f"Estimated cost: {paint(f'~${estimate:.2f}', 'bold', 'cyan')}, from earlier runs of {args.model}{rest}.")
    if args.max_cost is not None:
        print(f"It stops once ${args.max_cost:.2f} is spent.")
    if warning := runlog.unpriced_warning(args.model):
        print(paint(warning, "yellow"))
    if not confirm(args.yes):
        return
    records = asyncio.run(with_model(make_model(args), lambda model: run_batch(plan, model, args)))
    cost = sum(r["totals"]["cost_usd"] for r in records)
    failed = sum(bool(r.get("error")) for r in records)
    print(f"\n{len(records)} of {len(plan)} runs done{f' ({failed} failed)' if failed else ''} · ${cost:.4f}."
          " See the results with: uv run ste summary")


def add_run_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--model", default=os.environ.get("ANTHROPIC_MODEL"), help="defaults to $ANTHROPIC_MODEL from the repo's .env")
    p.add_argument("--temperature", type=float, help="left unset when omitted")
    p.add_argument("--yes", "-y", action="store_true", help="run without asking to continue")
    p.add_argument("--data-dir", type=Path, default=runlog.DEFAULT_DATA_DIR, help="holds the warehouse, layer/ and questions.yaml")
    p.add_argument("--log-dir", type=Path, default=runlog.DEFAULT_LOG_DIR, help="where experiments.jsonl and adhoc.jsonl go")


def build_parser() -> argparse.ArgumentParser:
    fmt = argparse.RawDescriptionHelpFormatter
    p = argparse.ArgumentParser(prog="ste", formatter_class=fmt, epilog=EXAMPLES,
                                description="The warehouse analyst: answers business questions about the warehouse with SQL, "
                                            "with a tier of the semantic layer in its prompt. Every run is logged.")
    sub = p.add_subparsers(dest="command", required=True, metavar="command")

    ask = sub.add_parser("ask", formatter_class=fmt, help="ask one question",
                         description="Ask one question. It first says whether the question is on the experiment list and how "
                                     "many times it was run, and asks to continue.",
                         epilog="examples:\n  uv run ste ask q05 --tier 1\n  uv run ste ask \"How many customers bought?\" -y -s")
    ask.add_argument("question", help="the question text, or the id of a listed question such as q05")
    ask.add_argument("--tier", type=int, choices=range(4), default=3, help="how much of the semantic layer goes into the prompt (default 3)")
    ask.add_argument("--silent", "-s", action="store_true", help="print only the answer, not the system prompt and the trace")
    add_run_options(ask)
    ask.set_defaults(func=cmd_ask, needs_model=True)

    batch = sub.add_parser("batch", formatter_class=fmt, help="run listed questions at several tiers, several times",
                           description="Run listed questions at several tiers, several times each, one run at a time. It shows an "
                                       "estimated cost from earlier runs, asks once before starting and prints one line per run.",
                           epilog="examples:\n  uv run ste batch c01 q05 --tiers 0-3 --repeats 3\n  uv run ste batch --tiers 0,3 --repeats 1 -y\n  uv run ste batch --max-cost 2")
    batch.add_argument("ids", nargs="*", help="question ids; every listed question when none are given")
    batch.add_argument("--tiers", type=parse_tiers, default=[0, 1, 2, 3], help="tiers to run, such as 0-3, 0,2 or 1 (default 0-3)")
    batch.add_argument("--repeats", type=int, default=3, help="runs per question and tier (default 3)")
    batch.add_argument("--max-cost", type=float, metavar="USD", help="stop before the next run once this much is spent")
    batch.add_argument("--allow-dirty", action="store_true",
                       help="run even with uncommitted changes in the repo (the run logs do not count)")
    add_run_options(batch)
    batch.set_defaults(func=cmd_batch, needs_model=True)

    qp = sub.add_parser("questions", formatter_class=fmt, help="list the questions, or print the ones given",
                        description="List the experiment questions, one `id: question` per line, or print the given ones with "
                                    "their type, needed tier and traps. Never prints the answers.",
                        epilog="examples:\n  uv run ste questions | grep -i roas\n  uv run ste questions q05 q22")
    questions.add_arguments(qp)
    qp.set_defaults(func=questions.run)

    sp = sub.add_parser("summary", formatter_class=fmt, help="how well the agent did, per question and tier",
                        description="Grade the logged runs against the answer key and print accuracy per tier, kind, trap and "
                                    "question. Only runs on the current warehouse build are graded.",
                        epilog="examples:\n  uv run ste summary\n  uv run ste summary -f --question q05")
    summary.add_arguments(sp)
    sp.set_defaults(func=summary.run)

    ep = sub.add_parser("export", formatter_class=fmt, help="write the graded results to results/results.json",
                        description="Grade every logged run like the summary does, with the hand grades of the rubric runs, and "
                                    "write the results, with bootstrap confidence intervals, to one JSON file for the report. "
                                    "Makes no model calls.")
    export.add_arguments(ep)
    ep.set_defaults(func=export.run)

    fp = sub.add_parser("fetch-data", formatter_class=fmt, help="download the warehouse",
                        description="Download the warehouse, which is too big for git, and check its sha256 against "
                                    "data/warehouse.sha256. Does nothing when the right file is already there.")
    data.add_arguments(fp)
    fp.set_defaults(func=data.run)
    return p


def main(argv: list[str] | None = None) -> None:
    load_env()
    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "needs_model", False) and not args.model:
        parser.error("no model: pass --model or set ANTHROPIC_MODEL in .env")
    args.func(args)


if __name__ == "__main__":
    main()
