# What a semantic layer gives a SQL agent

Draft. The numbers below come from `results/results.json` (`uv run ste export`). The rubric questions are not graded yet, so their section is a placeholder.

## Summary

An agent answering business questions with raw SQL gets most of them wrong from the schema alone, and a data dictionary barely helps. Business definitions are what change the result, and the team's knowledge adds the rest.

- With the schema only (tier 0), the agent answers 23% of the automatically graded questions correctly. With the full semantic layer (tier 3) it answers 87%.
- The data dictionary (tier 1) adds 2 points, within noise. It fixes questions that hinge on what a column holds, such as Google cost stored in micros, but not those that hinge on how the business counts, such as leaving out staff accounts and cancelled orders.
- Business definitions (tier 2) add 48 points, the largest step by far.
- Team knowledge (tier 3) adds 14 more, and is the only tier that answers the questions governed by a reporting rule (0 of 6 correct below tier 3, 6 of 6 at tier 3).
- Wrong answers are confident: the agent never declined a question it could not answer correctly. Confidently wrong answers fall from 66 of 87 runs at tier 0 to 10 at tier 3.
- More documentation makes the agent cheaper, not dearer: a correct answer costs $0.083 at tier 0 and $0.012 at tier 3, because the agent explores less and the documentation sits in the cached part of the prompt.

## Setup

One agent, built with [modular-agents](https://pypi.org/project/modular-agents/), answers questions about a synthetic retail data warehouse in DuckDB. It has two tools: `sql`, which runs one read-only query and returns up to 50 rows, and `submit_answer`, which takes a value and an explanation and ends the run. It may use at most 20 tool calls.

The only thing that changes between conditions is the documentation in its system prompt, in four cumulative tiers:

- Tier 0: the schema (1.7 KB).
- Tier 1: plus the data dictionary: what each table and column holds, units, code values, joins (7.9 KB).
- Tier 2: plus business definitions: period conventions, default filters, channel groups and each metric with its canonical SQL (7.1 KB).
- Tier 3: plus team knowledge: incidents, reporting rules, promotions, history and what the warehouse cannot answer (4.3 KB).

The warehouse holds the traps a real one has and that the schema does not reveal: codes instead of names, cancelled and fraud-blocked orders, staff and QA accounts, VAT and shipping inside the amount, refunds in their own table, a deprecated revenue column, Google cost in micros, reloaded days kept twice, a territory reorganisation and a fiscal calendar.

There are 36 questions: 6 controls answerable from the schema, 21 definition questions, 2 reporting-rule questions and 7 rubric questions graded on the explanation. Each ran 3 times at each tier: 432 runs, on `claude-haiku-4-5` with the default temperature, between 10 and 11 December 2026. The whole experiment cost $10.04.

Numbers are graded against an answer key computed from reference SQL, within a relative tolerance of 0.1% (0.5% for one question). A run that ends without calling `submit_answer` counts as wrong. The intervals are 95% bootstrap intervals that resample questions with all their runs, since the repeats of one question are not independent.

## Accuracy by tier

On the 29 automatically graded questions, 87 runs per tier:

- Tier 0: 20 of 87 correct, 23% (9% to 39%).
- Tier 1: 22 of 87 correct, 25% (11% to 41%).
- Tier 2: 64 of 87 correct, 74% (60% to 86%).
- Tier 3: 76 of 87 correct, 87% (77% to 95%).

What each tier adds, in percentage points:

- Tier 0 to 1: +2 (−3 to +10). Not distinguishable from zero.
- Tier 1 to 2: +48 (+29 to +66).
- Tier 2 to 3: +14 (+1 to +26).

By kind of question:

- Controls: 17, 17, 14 and 16 of 18 correct at tiers 0 to 3. The documentation does not hurt; the dip at tier 2 is explained under failures.
- Definitions: 3, 5, 50 and 54 of 63.
- Reporting rules: 0, 0, 0 and 6 of 6.

## Where each tier helps

The trap grid shows which kind of knowledge each tier carries.

What tier 1 fixes is what a column holds. Google cost is stored in micros: at tier 0 the agent never converts it, and reports October's Google generic search spend (`q05`) as 306,311,820,000 instead of 306,311.82 in two of three runs. From tier 1 on it divides by a million, in every run. Source codes go from 6 of 9 to 9 of 9.

What tier 2 fixes is how the business counts. Leaving out staff and QA accounts goes from 0 of 30 at tiers 0 and 1 to 25 of 30 at tier 2. The same holds for cancelled and fraud orders (0 of 12 to 11 of 12), reloaded days kept twice (0 of 9 to 9 of 9) and VAT, shipping and refunds inside amounts (0 of 18 to 14 of 18). The dictionary describes these columns, but only the definitions say to filter on them: with the dictionary, "How many orders did we get in June 2026?" still gets 146,404, the count with staff, QA, cancelled and fraud orders, in every run; with the definitions it gets 136,993 in every run.

What tier 3 fixes is what no table records. Meta prospecting's platform ROAS for May 2025 (`t01`) is 2.41 at tiers 0 to 2 and 2.62 at tier 3, because the official figure leaves out the days of a Meta pixel outage, a rule that lives only in the team's knowledge. The same happens for Google generic search's ROAS in July 2025 (`t02`).

## Cost

Per run and per correct answer, on the automatically graded questions:

- Tier 0: 6.2 tool calls per run, $0.019 per run, $0.083 per correct answer.
- Tier 1: 4.6 tool calls, $0.026 per run, $0.102 per correct answer.
- Tier 2: 3.4 tool calls, $0.009 per run, $0.012 per correct answer.
- Tier 3: 3.5 tool calls, $0.010 per run, $0.012 per correct answer.

The prompt grows with each tier (15,000 tokens per run at tier 0, 28,000 at tier 3, counting cache reads), but the documentation is the cached part of the prompt, read at a tenth of the input price, and the agent needs fewer queries. Tier 1 is the most expensive per correct answer: a longer prompt and almost no gain.

## Failures worth knowing

The agent never declines. Its system prompt says to submit null when the data cannot support an answer, and across 348 graded runs on number and date questions it did so 0 times. Every wrong answer is a confident number.

Answers written as chat. In 4 runs on automatically graded questions the agent ended its turn with an answer in text instead of calling `submit_answer`; in 3 of them the answer in the text was right. Both runs behind the controls' dip at tier 2 are of this kind: they found the right total population and wrote it as text. On the rubric questions the pattern grows with the tier: 1, 4, 4 and 7 of 21 runs at tiers 0 to 3 end without submitting. At tier 3 the agent often finds the documented incident, quotes it in a reply and stops. These runs count as wrong.

A boundary mistake at every tier. "How many people were subscribed at the end of 31 December 2025?" (`c06`) is wrong in 6 of 12 runs, at every tier alike: the agent filters `sub_ts <= '2025-12-31'`, which ends at the first moment of the day and drops that day's subscriptions (161,970 instead of 162,348). No tier documents this, and it is not a semantic question.

One question no tier answers. The CAC of Google generic search in Q2 2026 (`q17`) is wrong in all 12 runs. Channel CAC is defined as channel spend over the new customers whose first valid order the channel last-clicked. Even with that definition in the prompt, the agent does not reproduce it: it answers 102.12 at tier 1, 58.92 at tier 2 and between 56 and 101 at tier 3, against 99.37.

Close misses. Some wrong answers at tiers 2 and 3 differ from the answer key by less than 1%, such as 17.57 instead of 17.52 for blended CAC in 2025 (`q13`). The tolerance is strict on purpose: the traps move answers by a few percent too.

## Rubric questions

Not graded yet. Seven questions, `r01` to `r07`, where the right answer is an explanation or a refusal, such as recognising a tracking outage, or declining to give an incremental ROAS from attributed data. 84 runs: 16 ended without submitting and count as wrong, and 68 are being graded by hand against what each answer must and must not say.

## Limitations

- One model, Haiku 4.5, at the default temperature. A stronger model may need less documentation, or use it better.
- One synthetic warehouse, built with traps chosen so that the schema does not reveal them. Real warehouses have other traps, and documentation of uneven quality.
- 29 automatically graded questions with 3 runs each. The intervals are wide, and per-question results at one tier rest on 3 runs.
- The tiers are cumulative, so tier 3 is measured on top of tier 2, never alone. The order of tiers is fixed.
- The prompt grows with each tier, so length and content change together.
- The rubric questions are graded by one person.

## Reproduce

```sh
uv sync
uv run ste fetch-data
uv run ste batch --tiers 0-3 --repeats 3      # needs ANTHROPIC_API_KEY, about $10
uv run ste export                             # results/results.json, free
```

The run logs of this experiment are in `logs/experiments.jsonl`, with the commit, the answer key and the warehouse checksum of every run. `uv run ste summary` grades them without new model calls.
