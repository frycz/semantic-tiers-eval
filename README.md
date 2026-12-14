# semantic-tiers-eval

![The experiment, tier by tier](results/charts/tiers-animation.webp)

How much does a semantic layer help an AI agent that answers business questions with raw SQL?

One agent answers questions about a retail data warehouse by writing SQL against it. The only thing that changes between conditions is how much documentation about the warehouse is in its system prompt, in four cumulative tiers:

- Tier 0: the schema, the table definitions and nothing else.
- Tier 1: plus the data dictionary: what each table and column holds, grain, units, code values, joins.
- Tier 2: plus business definitions: period conventions, default filters, channel groups, and each metric with its canonical SQL.
- Tier 3: plus what the team knows: incidents, reporting rules, promotions, history, and what the warehouse cannot answer.

The tools, the loop, the limits and the model are the same at every tier, so a difference in the results can only come from the documentation. Each answer is graded against an answer key computed from reference SQL, and every run records its tokens and cost, so the tiers can be compared by accuracy and by cost per correct answer.

The agent is built with [modular-agents](https://pypi.org/project/modular-agents/).

## The warehouse and the questions

The warehouse is synthetic. It holds one simulated online retailer, stored the way a real company's warehouse holds it, with the traps a real warehouse has and that the schema alone does not reveal: codes instead of names, cancelled and fraud-blocked orders, staff and QA accounts, VAT and shipping inside the amount, refunds in their own table, a deprecated revenue column, a first-order flag that also fires on failed checkouts, Google cost in micros, reloaded days kept twice, a territory reorganisation, and a fiscal calendar that business questions use by default.

There are 36 questions in four kinds:

- Controls, `c01` to `c06`: answerable from the schema alone. They check that the documentation does not hurt.
- Definitions, `q01` to `q22` without `q21`: one number each, needing the dictionary or the metric definitions. Most hit several traps at once.
- Reporting rules, `t01` and `t02`: one number each, needing a rule that only tier 3 holds.
- Rubric, `r01` to `r07`: the right answer is an explanation or a refusal, such as recognising a tracking outage, graded on the explanation.

Each question names the lowest tier that holds everything needed to answer it, so accuracy by tier can be read against what each tier should unlock. More in [data/README.md](data/README.md).

## Setup

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```sh
uv sync
uv run ste fetch-data          # the warehouse, about 100 MB, checked against data/warehouse.sha256
cp .env.example .env           # then set ANTHROPIC_API_KEY and ANTHROPIC_MODEL
```

`ste` loads `.env` itself. Each command has its own `--help`.

## Running

```sh
uv run ste questions                     # the questions, one `id: question` per line, never the answers
uv run ste ask q05 --tier 1              # one question at one tier, with the full trace
uv run ste batch --tiers 0-3 --repeats 3 --max-cost 15   # every question at every tier, 3 times: 432 runs
uv run ste summary -f                    # the graded results
uv run ste export                        # the results, for the report, to results/results.json
```

`ask` and `batch` call the Anthropic API and cost money. Both ask before starting. `batch` first prints the plan and a cost estimate from earlier runs of the same model, `--max-cost` stops it once that much is spent, and it stops after 3 failed runs in a row. It refuses to start while the repo has uncommitted changes, so every run maps to a commit (`--allow-dirty` overrides this).

A question that is not on the list can be asked by its text. Its runs go to a separate ad-hoc log and are not graded.

## The agent

The code is in `src/semantic_tiers_eval/`, and the spec in [docs/agent-with-semantic.md](docs/agent-with-semantic.md).

- `prompts.py`: the system prompt, with the tier files appended under `## <file name>` headings, cached so repeated runs of a tier hit the prompt cache.
- `tools.py`: `sql` runs one statement at a time on the warehouse, opened read-only with external access, extension loading and config changes disabled, so the agent cannot reach other files or write anything. It returns up to 50 rows, tab-separated, then how many rows there were in all. `submit_answer` takes a `value` (a number, a string, or null to decline) and an `explanation`.
- `loop.py`: a loop that ends the run right after `submit_answer`, and allows at most 20 tool calls.
- `composition.py`: `build_warehouse_analyst()`, the whole agent in one place. The tier is the only knob.

A run ends in one of these ways, recorded as `end`: `submitted`, `no_submit` (the model ended its turn without submitting), `tool_limit`, `max_tokens`, `refusal`, or `error` when the run failed with an exception.

## Grading

Runs are graded when the summary is printed, so a change to the grading re-grades every past run without new model calls. Only runs whose `answer_key_sha256` matches the current answer key are graded. The code is in `grading.py`.

- Numbers: correct within the question's relative tolerance (absolute when the answer is 0). A string value is parsed after dropping currency signs and spaces. With both `,` and `.` the last one is the decimal separator (`1,234.5`, `1.234,5`). A lone comma is a thousands separator when every group after it has 3 digits (`1,234`), else a decimal comma (`2,41`). A trailing `%` is divided by 100.
- Dates: the day must match exactly. A time part is ignored, so `2026-03-01T00:00:00` counts as `2026-03-01`.
- A wrong number that equals the question's trap value is marked as a trap hit: it shows which trap the agent fell into.
- Null on a number, date or label question: declined, counted as wrong but not as confidently wrong.
- A run that did not end in `submitted`: wrong.
- A run that failed with an error, such as an API error or an interrupt: not graded, since it says nothing about the agent. The summary counts them per tier.
- Rubric questions: graded by hand in `results/rubric_grades.yaml`, one line per run: `correct`, `partial` or `wrong`, or `null` while not graded yet. Partial counts as not correct. `summary -f` prints each rubric run's explanation next to what it must and must not say, with its grade. A rubric run that ended without submitting is wrong, like any other.

The summary prints the overall accuracy, then per tier the correct count, confidently wrong answers, trap hits, declined and unsubmitted runs, and the mean tool calls and tokens per run. Then accuracy grids by question kind, by trap and by question, and the cost: in total, per tier, per run and per correct answer.

## Results

With the schema alone the agent answers 23% of the questions with a number answer correctly, and with all four tiers 87%, at $0.083 and $0.012 per correct answer. Business definitions (tier 2) make the largest step, and only the team's knowledge (tier 3) gets reporting rules and incidents right. The full write-up is in [results/report.md](results/report.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="results/charts/accuracy_cost-dark.svg">
  <img alt="Accuracy and cost per correct answer by tier" src="results/charts/accuracy_cost.svg">
</picture>

`uv run ste export` grades every run like the summary, with the hand grades, and writes `results/results.json`: the setup, accuracy per tier with 95% bootstrap intervals that resample questions, the gain of each tier over the one below, confidently wrong answers, trap hits, tool calls, tokens and cost, and grids by kind, trap and question. The automatically graded questions and the rubric questions are kept apart, since the rubric is complete only once every run is graded by hand. The report, `results/report.md`, takes its numbers from that file.

The charts and the cards are drawn from that file too, the charts into `results/charts/` and the cards, 1080x1350 PNGs for posting, into `results/cards/`, each in a light and a dark theme (`-dark` in the file name). The README and the report show the one that matches the reader's theme.

```sh
uv run --group charts python scripts/charts.py
NODE_PATH=$(npm root -g) node scripts/cards.js     # needs Playwright installed globally with npm
```

## Run logs

Every run is appended as one JSON line to `logs/experiments.jsonl` (listed questions) or `logs/adhoc.jsonl` (anything else), whether it succeeded or failed. The logs are committed: they are the results.

Each line holds the run id, the question, the tier, the model and temperature, start and end times, the commit of this repo and whether it had uncommitted changes (the logs themselves do not count), the sha256 of the answer key and of the warehouse, how the run ended, the answer, the token and cost totals, and one entry per model response with its stop reason, tokens, cost, the model's text and each tool call with its input and result.

DuckDB reads the logs directly:

```sh
duckdb -c "select question_id, tier, \"end\", answer.value, totals.cost_usd from read_json_auto('logs/experiments.jsonl')"
```

## Tests

Offline, with a scripted model and a small DuckDB file:

```sh
uv run pytest
```
