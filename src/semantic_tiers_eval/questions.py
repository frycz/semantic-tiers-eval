"""Lists the experiment questions, one `id: question` per line, or prints the given ones: uv run ste questions [q05 ...]"""

import argparse
import sys
from pathlib import Path

import yaml

from semantic_tiers_eval import runlog


def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument("ids", nargs="*", help="question ids such as q05; all questions when none are given")
    p.add_argument("--data-dir", type=Path, default=runlog.DEFAULT_DATA_DIR, help="holds questions.yaml")


def run(args: argparse.Namespace) -> None:
    questions = yaml.safe_load((args.data_dir / "questions.yaml").read_text())["questions"]
    if not args.ids:
        for q in questions:
            print(f"{q['id']}: {q['question']}")
        return
    by_id = {q["id"]: q for q in questions}
    missing = [i for i in args.ids if i.lower() not in by_id]
    for i in args.ids:
        if q := by_id.get(i.lower()):
            unit = f", in {q['unit']}" if q.get("unit") else ""
            print(f"{q['id']}: {q['question']}")
            print(f"  type: {q['answer_type']}{unit}")
            print(f"  needs tier: {q['tier']}")
            print(f"  traps: {', '.join(q.get('traps') or []) or 'none'}")
    if missing:
        sys.exit(f"not on the list: {', '.join(missing)}")
