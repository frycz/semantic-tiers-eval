"""Draw the report's charts from results/results.json into results/charts/, as SVG and PNG, in a light and a dark
theme: <name>.svg and <name>-dark.svg.

    uv run --group charts python scripts/charts.py

- accuracy_cost: accuracy by tier with 95% intervals, and cost per correct answer, with what tiers 0 and 1 would cost had
  their prompts been cached. That estimate reads logs/experiments.jsonl.
- kinds: accuracy by kind of question and tier.
- traps: correct runs by trap and tier, grouped by the tier that first gets the trap right.
- behaviour: confidently wrong answers by tier, with the part that fell into the question's trap.
- rubric: how the runs of the rubric questions were graded, by tier.
- questions: correct runs by question and tier, grouped by the tier the question needs.
"""

import json
from pathlib import Path
from textwrap import shorten

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results" / "results.json"
LOGS = ROOT / "logs" / "experiments.jsonl"
OUT = ROOT / "results" / "charts"
TIERS = ["0", "1", "2", "3"]
TIER_NAMES = ["Schema", "+ Dictionary", "+ Definitions", "+ Team knowledge"]
TIER_TICKS = [f"Tier {i}\n{n}" for i, n in enumerate(TIER_NAMES)]

# Haiku 4.5 prices in USD per million tokens: input, and cache read at a tenth of it.
INPUT_PRICE, CACHE_READ_PRICE = 1.0, 0.1
QUESTION_TOKENS = 60  # roughly the question's share of the first call's input, the rest is the cacheable prompt

# Each theme: surface, text, secondary text, grid, the two series, a muted orange, text on a bar, and the heatmap ramp from 0% to 100%
# with the share above which a cell's text turns light.
THEMES = {
    "light": dict(SURFACE="#ffffff", TEXT="#191919", TEXT_2="#666666", GRID="#e6e6e6", BLUE="#257de0",
                  ORANGE="#f47230", ORANGE_2="#fbcdb0", ON_BAR="#ffffff", RAMP_TEXT_AT=0.55,
                  RAMP=["#f4f8fd", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]),
    "dark": dict(SURFACE="#191919", TEXT="#efefef", TEXT_2="#9c9c9c", GRID="#333333", BLUE="#338ced",
                 ORANGE="#e76624", ORANGE_2="#7d3c1b", ON_BAR="#ffffff", RAMP_TEXT_AT=0.0,
                 RAMP=["#24272c", "#162d4d", "#0f3d7a", "#0f4a96", "#1757ac", "#1b64be", "#2370cd", "#338ced"]),
}
SUFFIX = ""


def set_theme(name):
    global SUFFIX
    globals().update(THEMES[name])
    SUFFIX = "" if name == "light" else f"-{name}"
    plt.rcParams.update({
        "font.family": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
        "font.size": 11,
        "text.color": TEXT,
        "axes.labelcolor": TEXT_2,
        "axes.edgecolor": GRID,
        "xtick.color": TEXT_2,
        "ytick.color": TEXT_2,
        "figure.facecolor": SURFACE,
        "axes.facecolor": SURFACE,
        "savefig.facecolor": SURFACE,
        "svg.fonttype": "none",
    })


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    for ext in ("svg", "png"):
        fig.savefig(OUT / f"{name}{SUFFIX}.{ext}", dpi=200, bbox_inches="tight", pad_inches=0.25)
    plt.close(fig)


def recessive(ax):
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.tick_params(length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def cached_cost_per_run():
    """Cost per run on the automatically graded questions, actual and as if the whole prompt had been read from cache."""
    actual, saving, runs = {t: 0.0 for t in TIERS}, {t: 0.0 for t in TIERS}, {t: 0 for t in TIERS}
    for line in LOGS.read_text().splitlines():
        run = json.loads(line)
        if run["question_id"].startswith("r") or not run.get("responses"):
            continue
        t = str(run["tier"])
        runs[t] += 1
        actual[t] += run["totals"]["cost_usd"]
        first = run["responses"][0]
        if first.get("cache_read_tokens", 0) == 0 and first.get("cache_write_tokens", 0) == 0:
            prefix = first["input_tokens"] - QUESTION_TOKENS
            saving[t] += run["totals"]["model_calls"] * prefix * (INPUT_PRICE - CACHE_READ_PRICE) / 1e6
    return {t: (actual[t] - saving[t]) / runs[t] for t in TIERS if saving[t] > 0}


def accuracy_cost(results):
    tiers, rubric = results["tiers"], results["rubric_tiers"]
    fig, (left, right) = plt.subplots(1, 2, figsize=(12.5, 4.8), gridspec_kw={"wspace": 0.28})
    x = range(4)

    offsets = {BLUE: [(-10, 9, "right"), (-10, 9, "right"), (-12, 6, "right"), (12, -4, "left")],
               ORANGE: [(-10, -10, "right"), (-10, -10, "right"), (12, -4, "left"), (12, -4, "left")]}
    for data, color, label, dodge in ((tiers, BLUE, "Questions with a number answer", -0.04),
                                      (rubric, ORANGE, "Questions with an explanation answer", 0.04)):
        acc = [data[t]["accuracy"] * 100 for t in TIERS]
        lo = [acc[i] - data[t]["accuracy_ci95"][0] * 100 for i, t in enumerate(TIERS)]
        hi = [data[t]["accuracy_ci95"][1] * 100 - acc[i] for i, t in enumerate(TIERS)]
        xs = [i + dodge for i in x]
        left.errorbar(xs, acc, yerr=[lo, hi], color=color, linewidth=2, marker="o", markersize=8,
                      markeredgecolor=SURFACE, markeredgewidth=2, elinewidth=1.2, capsize=0, alpha=1, label=label)
        for i, v in enumerate(acc):
            dx, dy, ha = offsets[color][i]
            left.annotate(f"{v:.0f}%", (xs[i], v), textcoords="offset points", xytext=(dx, dy), ha=ha, va="center",
                          fontsize=10, color=TEXT, fontweight="bold" if i in (0, 3) else "normal")
    left.set_yticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    left.set_xticks(list(x), TIER_TICKS, fontsize=9.5)
    left.set_xlim(-0.6, 3.55)
    left.set_ylim(-6, 100)
    left.set_title("Correct answers", loc="left", fontsize=13, fontweight="bold", pad=34)
    left.text(0, 1.04, "Share of runs correct, with 95% intervals", transform=left.transAxes, color=TEXT_2, fontsize=10)
    left.legend(loc="upper left", frameon=False, fontsize=9.5, handlelength=1.6)
    recessive(left)

    cost = [tiers[t]["cost_per_correct_usd"] for t in TIERS]
    per_run_cached = cached_cost_per_run()
    bars = right.bar(x, cost, width=0.55, color=BLUE)
    for b, v in zip(bars, cost):
        right.annotate(f"${v:.3f}", (b.get_x() + b.get_width() / 2, v), textcoords="offset points", xytext=(0, 4),
                       ha="center", fontsize=10, color=TEXT)
    cached = {t: per_run_cached[t] * tiers[t]["graded"] / tiers[t]["correct"] for t in per_run_cached}
    for t, v in cached.items():
        i = TIERS.index(t)
        right.plot([i - 0.275, i + 0.275], [v, v], color=ON_BAR, linewidth=1.8, linestyle=(0, (3, 2)))
        right.annotate(f"${v:.3f}", (i, v), textcoords="offset points", xytext=(0, 5), ha="center", fontsize=9.5,
                       color=ON_BAR)
    right.set_xticks(list(x), TIER_TICKS, fontsize=9.5)
    right.set_ylim(0, max(cost) * 1.18)
    right.yaxis.set_major_formatter(lambda v, _: f"${v:.2f}")
    right.set_title("Cost per correct answer", loc="left", fontsize=13, fontweight="bold", pad=34)
    right.text(0, 1.04, "Questions with a number answer, USD. Dashed: if the prompt had been cached", transform=right.transAxes, color=TEXT_2, fontsize=10)
    recessive(right)

    s = results["setup"]
    fig.text(0.125, -0.1, f"{s['runs']} runs of {', '.join(s['models'])}, each question 3 times per tier. "
             "The prompts of tiers 0 and 1 are below the model's minimum cacheable length.",
             color=TEXT_2, fontsize=9)
    save(fig, "accuracy_cost")


def traps(results):
    by_trap = results["by_trap"]
    rubric_traps = {t for q in results["questions"] if q["id"].startswith("r") for t in q["traps"]}

    def acc(trap, t):
        c = by_trap[trap][t]
        return c["correct"] / c["graded"] if c["graded"] else 0.0

    def fixed_by(trap):
        return next((i for i, t in enumerate(TIERS) if acc(trap, t) >= 0.75), 4)

    groups = [(0, "Right from the schema"), (1, "Fixed by the dictionary (tier 1)"),
              (2, "Fixed by the definitions (tier 2)"), (3, "Fixed only by team knowledge (tier 3)"),
              (4, "Not fixed by any tier")]
    rows = []  # (label, trap or None)
    for g, title in groups:
        members = sorted((t for t in by_trap if fixed_by(t) == g), key=lambda t: (t in rubric_traps, t.lower()))
        if members:
            rows.append((title, None))
            rows.extend((t + (" *" if t in rubric_traps else ""), t) for t in members)

    heatmap("traps", rows, by_trap, "Which tier fixes which trap",
            "Correct runs of the questions that hold each trap. A question with several traps counts for each of them.",
            "A trap counts as fixed at the first tier where at least 75% of its runs are correct. "
            "* a question with an explanation answer.")


def heatmap(name, rows, cells, title, subtitle, note):
    """One row per (label, key), one column per tier, each cell correct/graded from cells[key][tier]. A row without a key
    is a group title."""
    cmap = LinearSegmentedColormap.from_list("blue", RAMP)
    row_h, top, bottom, label_w, grid_w = 0.3, 1.25, 0.6, 4.6, 5.0
    height = row_h * len(rows) + top + bottom
    width = label_w + grid_w + 0.2
    fig = plt.figure(figsize=(width, height))
    ax = fig.add_axes([label_w / width, bottom / height, grid_w / width, row_h * len(rows) / height])
    for r, (label, key) in enumerate(rows):
        if key is None:
            ax.text(-0.02, r + 0.62, label, transform=ax.get_yaxis_transform(), ha="right", va="center", fontsize=10,
                    fontweight="bold", color=TEXT)
            continue
        ax.text(-0.02, r + 0.5, label, transform=ax.get_yaxis_transform(), ha="right", va="center", fontsize=9.5,
                color=TEXT)
        for i, t in enumerate(TIERS):
            c = cells[key][t]
            a = c["correct"] / c["graded"] if c["graded"] else 0.0
            ax.add_patch(plt.Rectangle((i + 0.03, r + 0.06), 0.94, 0.88, color=cmap(a), linewidth=0))
            ax.text(i + 0.5, r + 0.5, f"{c['correct']}/{c['graded']}", ha="center", va="center", fontsize=8.5,
                    color="#ffffff" if a >= RAMP_TEXT_AT else TEXT)
    ax.set_xlim(0, 4)
    ax.set_ylim(len(rows), 0)
    ax.set_xticks([0.5, 1.5, 2.5, 3.5], TIER_TICKS, fontsize=9.5)
    ax.xaxis.tick_top()
    ax.set_yticks([])
    for side in ax.spines.values():
        side.set_visible(False)
    ax.tick_params(length=0)
    fig.text(0.2 / width, 1 - 0.3 / height, title, fontsize=13, fontweight="bold", va="center")
    fig.text(0.2 / width, 1 - 0.58 / height, subtitle, color=TEXT_2, fontsize=10, va="center")
    fig.text(0.2 / width, 0.25 / height, note, color=TEXT_2, fontsize=9, va="center")
    save(fig, name)


def questions(results):
    rows = []
    for tier, name in enumerate(("the schema", "the dictionary", "the definitions", "team knowledge")):
        rows.append((f"Needs {name} (tier {tier})", None))
        for q in results["questions"]:
            if q["needs_tier"] == tier:
                rows.append((f"{shorten(q['question'], 62, placeholder='…')}  {q['id']}", q["id"]))
    heatmap("questions", rows, {q["id"]: q["tiers"] for q in results["questions"]}, "Correct runs by question",
            "Each question ran 3 times per tier, grouped by the lowest tier that holds everything it needs.",
            "Questions r01 to r07 ask for an explanation and were graded against a rubric.")


def kinds(results):
    panels = [("controls", "Controls", "the schema is enough"), ("definitions", "Definitions", "need tier 1 or 2"),
              ("reporting rules", "Reporting rules", "need tier 3")]
    fig, axes = plt.subplots(1, 3, figsize=(12.5, 3.8), sharey=True, gridspec_kw={"wspace": 0.1})
    for ax, (kind, title, needs) in zip(axes, panels):
        cells = [results["by_kind"][kind][t] for t in TIERS]
        for i, c in enumerate(cells):
            v = 100 * c["correct"] / c["graded"]
            ax.bar(i, v, width=0.6, color=BLUE)
            ax.annotate(f"{v:.0f}%", (i, v), textcoords="offset points", xytext=(0, 4), ha="center", fontsize=10, color=TEXT)
        ax.set_xticks(range(4), [f"Tier {t}" for t in TIERS], fontsize=9.5)
        ax.set_ylim(0, 110)
        ax.set_yticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
        ax.set_title(title, loc="left", fontsize=13, fontweight="bold", pad=28)
        ax.text(0, 1.04, f"{needs}, {cells[0]['graded']} runs per tier", transform=ax.transAxes, color=TEXT_2, fontsize=10)
        recessive(ax)
    save(fig, "kinds")


def stacked(name, parts, title, subtitle, total=None):
    """One bar per tier made of parts: (label, counts per tier, colour, text colour). total labels the bars' full height."""
    fig, ax = plt.subplots(figsize=(8.2, 4.4))
    base = [0] * 4
    for label, counts, color, text in parts:
        ax.bar(range(4), counts, bottom=base, width=0.6, color=color, edgecolor=SURFACE, linewidth=1.2, label=label)
        for i, n in enumerate(counts):
            if n:
                ax.text(i, base[i] + n / 2, str(n), ha="center", va="center", fontsize=10, color=text)
        base = [b + n for b, n in zip(base, counts)]
    if total:
        for i, n in enumerate(base):
            ax.annotate(f"{n} {total}", (i, n), textcoords="offset points", xytext=(0, 4), ha="center", fontsize=10,
                        fontweight="bold", color=TEXT)
    ax.set_xticks(range(4), TIER_TICKS, fontsize=9.5)
    ax.set_ylim(0, max(base) * 1.1)
    ax.yaxis.get_major_locator().set_params(integer=True)
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold", pad=34)
    ax.text(0, 1.04, subtitle, transform=ax.transAxes, color=TEXT_2, fontsize=10)
    ax.legend(loc="upper left", bbox_to_anchor=(1.0, 1.0), frameon=False, fontsize=9.5, reverse=True)
    recessive(ax)
    save(fig, name)


def behaviour(results):
    tiers = results["tiers"]
    hits = [tiers[t]["trap_hits"] for t in TIERS]
    other = [tiers[t]["confidently_wrong"] - h for t, h in zip(TIERS, hits)]
    stacked("behaviour", [("Equal to the trap value", hits, ORANGE, ON_BAR), ("Any other wrong value", other, ORANGE_2, TEXT)],
            "Confidently wrong answers", f"Runs that submitted a wrong value, of {tiers['0']['graded']} per tier", total="wrong")


def rubric(results):
    tiers = results["rubric_tiers"]
    count = lambda key: [tiers[t]["rubric"][key] for t in TIERS]
    stacked("rubric", [("Correct", count("correct"), BLUE, ON_BAR), ("Partial", count("partial"), RAMP[2], TEXT),
                       ("Wrong", count("wrong"), ORANGE, ON_BAR),
                       ("Nothing submitted", [tiers[t]["not_submitted"] for t in TIERS], GRID, TEXT)],
            "Questions with an explanation answer", f"Grades of the {tiers['0']['runs']} runs per tier")


def main():
    results = json.loads(RESULTS.read_text())
    for theme in THEMES:
        set_theme(theme)
        for draw in (accuracy_cost, kinds, traps, behaviour, rubric, questions):
            draw(results)
    print(f"Wrote {', '.join(sorted(p.name for p in OUT.iterdir()))} to {OUT}")


if __name__ == "__main__":
    main()
