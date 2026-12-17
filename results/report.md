# What a semantic layer gives a SQL agent

Draft. The numbers below come from `results/results.json` (`uv run ste export`).

## Summary

In this experiment, with one model on one synthetic warehouse, an agent answering business questions with raw SQL gets most of them wrong from the schema alone, and a data dictionary barely helps. Business definitions are what change the result, and the team's knowledge adds the rest.

- With the schema only (tier 0), the agent answers 23% of the automatically graded questions correctly. With the full semantic layer (tier 3) it answers 87%.
- The data dictionary (tier 1) adds 2 points, within noise. It fixes questions that hinge on what a column holds, such as Google cost stored in micros, but not those that hinge on how the business counts, such as leaving out staff accounts and cancelled orders.
- Business definitions (tier 2) add 48 points, the largest step by far.
- Team knowledge (tier 3) adds 14 more, half of them from two questions written to need it, and is the only tier that answers the questions governed by a reporting rule (0 of 6 correct below tier 3, 6 of 6 at tier 3).
- Wrong answers are confident: on the automatically graded questions the agent never declined, even when a definition it needed was missing. Confidently wrong answers fall from 66 of 87 runs at tier 0 to 10 at tier 3.
- On the questions whose right answer is an explanation, such as recognising a tracking outage, only team knowledge makes a clear difference: 3, 3 and 1 correct runs of 21 at tiers 0 to 2, and 13 at tier 3. The differences among tiers 0 to 2 are too small to interpret.
- More documentation makes a correct answer cheaper: $0.083 at tier 0 and $0.012 at tier 3. Most of that comes from accuracy and fewer queries. Part of it comes from prompt caching: the prompts of tiers 0 and 1 are below the model's minimum cacheable length, so they pay the full input price on every call.

## Setup

One agent, built with [modular-agents](https://pypi.org/project/modular-agents/), answers questions about a synthetic retail data warehouse in DuckDB. It has two tools: `sql`, which runs one read-only query and returns up to 50 rows, and `submit_answer`, which takes a value and an explanation and ends the run. It may use at most 20 tool calls.

The only thing that changes between conditions is the documentation in its system prompt, in four cumulative tiers:

- Tier 0: the schema (1.7 KB).
- Tier 1: plus the data dictionary: what each table and column holds, units, code values, joins (7.9 KB).
- Tier 2: plus business definitions: period conventions, default filters, channel groups and each metric with its canonical SQL (7.1 KB).
- Tier 3: plus team knowledge: incidents, reporting rules, promotions, history and what the warehouse cannot answer (4.3 KB).

Here a semantic layer means the knowledge, not a tool: what the data means, how the business counts it, and what the team knows about it. It is given to the agent as documentation in its prompt, the simplest way to deliver it. Semantic layer tools such as dbt's metrics or Cube hold roughly what tier 2 holds, and nothing of tier 3. Whether a semantic layer tool that the agent queries works better than the same knowledge in the prompt is not measured here.

The warehouse holds the traps a real one has and that the schema does not reveal: codes instead of names, cancelled and fraud-blocked orders, staff and QA accounts, VAT and shipping inside the amount, refunds in their own table, a deprecated revenue column, Google cost in micros, reloaded days kept twice, a territory reorganisation and a fiscal calendar.

There are 36 questions: 6 controls answerable from the schema, 21 definition questions, 2 reporting-rule questions and 7 rubric questions graded on the explanation. Each ran 3 times at each tier: 432 runs, on `claude-haiku-4-5` with the default temperature, between 10 and 11 December 2026. The whole experiment cost $10.04.

Numbers are graded against an answer key computed from reference SQL, within a relative tolerance of 0.01% (0.2% for the two CAC questions, 0.5% for ratios). A run that ends without calling `submit_answer` counts as wrong. The intervals are 95% bootstrap intervals that resample questions with all their runs, since the repeats of one question are not independent.

## Accuracy by tier

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="charts/accuracy_cost-dark.svg">
  <img alt="Accuracy and cost per correct answer by tier" src="charts/accuracy_cost.svg">
</picture>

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

The trap grid groups the traps by the tier that documents them. Most questions hold several traps, so it shows how the questions with a trap did, not which trap caused a wrong answer.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="charts/traps-dark.svg">
  <img alt="Correct runs by trap and tier" src="charts/traps.svg">
</picture>

What tier 1 fixes is what a column holds. Google cost is stored in micros: at tier 0 the agent never converts it, and reports October's Google generic search spend (`q05`) as 306,311,820,000 instead of 306,311.82 in two of three runs. From tier 1 on it divides by a million, in every run. Source codes go from 6 of 9 to 9 of 9.

What tier 2 fixes is how the business counts. Leaving out staff and QA accounts goes from 0 of 30 at tiers 0 and 1 to 25 of 30 at tier 2. The same holds for cancelled and fraud orders (0 of 12 to 11 of 12), reloaded days kept twice (0 of 9 to 9 of 9) and VAT, shipping and refunds inside amounts (0 of 18 to 14 of 18). The dictionary describes these columns, but only the definitions say to filter on them: with the dictionary, "How many orders did we get in June 2026?" still gets 146,404, the count with staff, QA, cancelled and fraud orders, in every run; with the definitions it gets 136,993 in every run.

What tier 3 fixes is what no table records. Meta prospecting's platform ROAS for May 2025 (`t01`) is 2.41 at tiers 0 to 2 and 2.62 at tier 3, because the official figure leaves out the days of a Meta pixel outage, a rule that lives only in the team's knowledge. The same happens for Google generic search's ROAS in July 2025 (`t02`).

## Cost

Per run and per correct answer, on the automatically graded questions:

- Tier 0: 6.2 tool calls per run, $0.019 per run, $0.083 per correct answer.
- Tier 1: 4.6 tool calls, $0.026 per run, $0.102 per correct answer.
- Tier 2: 3.4 tool calls, $0.009 per run, $0.012 per correct answer.
- Tier 3: 3.5 tool calls, $0.010 per run, $0.012 per correct answer.

The system prompt is marked for caching at every tier, but Haiku 4.5 caches only prompts of at least about 4,096 tokens. The prompt of tier 0 is about 1,600 tokens and that of tier 1 about 4,050, so in none of their 217 runs was anything cached, and every call paid the full input price for the documentation. The prompts of tiers 2 and 3 (5,858 and 6,913 tokens of cached prefix) were cached in every run, and 75% and 85% of their input tokens were read from the cache, at a tenth of the input price.

This is why tier 1 costs more per run than tier 0 despite fewer tool calls, and more per run than tier 2: its prompt is four times longer than tier 0's and just too short to be cached. Priced as if their prompts had been cached on every call, tiers 0 and 1 would cost about $0.011 and $0.009 per run, and $0.050 and $0.037 per correct answer. The full documentation stays the cheapest per correct answer, because the agent answers correctly almost four times as often and needs fewer queries, but per run the tiers would cost about the same.

The practical point: a short prompt can cost more than a longer one that clears the caching threshold.

## Failures worth knowing

The agent never declines. Its system prompt says to submit null when the data cannot support an answer, and across 348 graded runs on number and date questions it did so 0 times. Every wrong submitted answer is a confident value. All of these questions have an answer, so this does not test whether the agent declines an unanswerable one.

Answers written as chat. In 4 runs on automatically graded questions the agent ended its turn with an answer in text instead of calling `submit_answer`; in 3 of them the answer in the text was right. Both runs behind the controls' dip at tier 2 are of this kind: they found the right total population and wrote it as text. On the rubric questions the pattern grows with the tier: 1, 4, 4 and 7 of 21 runs at tiers 0 to 3 end without submitting. At tier 3 the agent often finds the documented incident, quotes it in a reply and stops. These runs count as wrong.

The last day of a period is dropped. "How many people were subscribed at the end of 31 December 2025?" (`c06`) is wrong in 1, 1, 2 and 2 of 3 runs at tiers 0 to 3: the agent filters `sub_ts <= '2025-12-31'`, which ends at the first moment of the day and drops that day's subscriptions (161,970 instead of 162,348). No tier documents this, and it is not a semantic question. The same mistake hits `q03`, `q04`, `q13`, `q17` and `q20`, and explains 14 of the 31 confidently wrong answers at tiers 2 and 3.

One question no tier answers. The CAC of Google generic search in Q2 2026 (`q17`) is wrong in all 12 runs. Channel CAC is defined as channel spend over the new customers whose first valid order the channel last-clicked. The agent answers 102.12 at tier 1, 58.92 at tier 2 and between 56 and 101 at tier 3, against 99.37. In 4 of the 6 runs at tiers 2 and 3 it keeps only the channel's orders first and then takes each customer's first order among them, so customers who had already bought through another channel count as new.

Close misses. Some wrong answers at tiers 2 and 3 differ from the answer key by less than 1%, such as 17.57 instead of 17.52 for blended CAC in 2025 (`q13`), which is the last-day mistake again. The tolerance is strict on purpose: the traps move answers by a few percent too.

## Rubric questions

Seven questions, `r01` to `r07`, where the right answer is an explanation or a refusal: a Meta pixel outage, a site-wide promotion, a cookie consent change, a Google budget cap, an incremental ROAS, a competitor entering the search auction, and a site analytics outage. Each run is graded correct when its explanation names the cause and reaches the right conclusion without saying anything the question's rubric rules out, partial when it points the right way but the cause is missing, wrong or one guess among several, and wrong otherwise. Partial counts as not correct, and a run that ended without submitting is wrong.

Correct runs, of 21 per tier:

- Tier 0: 3 (14%, 0% to 33%), with 8 partial.
- Tier 1: 3 (14%, 0% to 33%), with 6 partial.
- Tier 2: 1 (5%, 0% to 14%), with 4 partial.
- Tier 3: 13 (62%, 29% to 90%), with none partial.

The differences among tiers 0 to 2 are too small to interpret, and they depend on runs that never submitted. All three tier 2 runs of the analytics outage (`r07`) explained it correctly in chat without calling `submit_answer`. Counting every correct chat answer, graded in `results/rubric_chat_grades.yaml`, gives 3, 5, 4 and 19 of 21 at tiers 0 to 3.

At tier 3 the knowledge is there and the problem is submitting it: 13 of the 14 submitted runs are correct, and the other 7 runs ended without calling `submit_answer`, often after quoting the documented incident in a reply. 6 of those replies are correct: all three runs of the budget cap (`r04`) and all three of the analytics outage (`r07`).

The rubric of the incremental ROAS (`r05`) is disputed. It expects the agent to say that the warehouse cannot measure incrementality, as tier 3 also says, but the warehouse holds a randomised geo holdout from which an estimate can be computed: a simple difference-in-differences gives about 1.3, without a confidence interval. 9 of the 12 runs computed a figure from the holdout, from 0.75 to 15.92, and were graded wrong. Without `r05`, the correct runs are 3, 3, 0 and 11 of 18 at tiers 0 to 3.

## Limitations

- The same author designed the traps, the documentation, the questions and the answer key, and tier 2 contains SQL close to some of the reference queries. The results measure whether the agent applies documented rules, not how much a typical company's documentation would help.
- One model, Haiku 4.5, at the default temperature. A stronger model may need less documentation, or use it better.
- One synthetic warehouse, built with traps chosen so that the schema does not reveal them. Real warehouses have other traps, and documentation of uneven quality.
- 29 automatically graded questions with 3 runs each. The intervals are wide, and per-question results at one tier rest on 3 runs.
- The tiers are cumulative, so tier 3 is measured on top of tier 2, never alone. The order of tiers is fixed.
- The prompt grows with each tier, so length and content change together.
- The rubric questions are graded by Claude, by one rule written at the top of `results/rubric_grades.yaml`, with a reason next to every grade. They have not been regraded by a person.

## Reproduce

```sh
uv sync
uv run ste fetch-data
uv run ste batch --tiers 0-3 --repeats 3      # needs ANTHROPIC_API_KEY, about $10
uv run ste export                             # results/results.json, free
```

The run logs of this experiment are in `logs/experiments.jsonl`, with the commit, the answer key and the warehouse checksum of every run. `uv run ste summary` grades them without new model calls.
