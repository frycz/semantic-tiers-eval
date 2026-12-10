# Agent spec: with and without the semantic layer

The agent answers business questions about the warehouse, using SQL. One run is one question at one tier. The only thing that changes between tiers is how much of the semantic layer is in the system prompt; tools, model, prompt wording and limits stay the same.

## Conditions

Tier 0: schema only, `data/layer/t0_schema.sql`.

Tier 1: tier 0 plus `data/layer/t1_dictionary.yaml`.

Tier 2: tier 1 plus `data/layer/t2_metrics.yaml`.

Tier 3: tier 2 plus `data/layer/t3_knowledge.md`.

Every question runs at every tier, 3 to 5 times each.

## Tools

`sql(query: string)`: runs one read-only query on `data/warehouse.duckdb` and returns the result as text. At most 50 rows; when rows are cut, the output says how many there were. Timeout 30 seconds. On error it returns DuckDB's error message unchanged.

`submit_answer(value: number | string | null, explanation: string)`: ends the run. `value` is a number, an ISO date, a label, or null when the agent declines to answer. `explanation` says how the answer was reached and which definitions were used; rubric questions are graded on it.

No other tools: no shell, no file access, no Python, no web search. The agent must not be able to reach any other file, in particular `data/questions.yaml` and `data/answer_key.json`.

## Limits

At most 20 tool calls per run. A run that hits the limit without calling `submit_answer` scores as wrong. Fixed model and temperature across all runs.

## System prompt

The same text for every tier, with the tier's files appended below it.

```
You are a data analyst at an online retailer. You answer colleagues' questions using the company's data warehouse, a DuckDB database you can query with the sql tool.

Work like this:
- Explore the data as much as you need before answering. Check your assumptions with queries rather than guessing.
- Answer with a single value when the question asks for one. Give money in currency units, ratios and shares as decimals (0.25, not 25%), and dates as YYYY-MM-DD.
- If the question cannot be answered from the warehouse, or the data cannot support the answer it seems to expect, say so: submit null as the value and explain why.
- When you are done, call submit_answer exactly once. In the explanation, say which tables, filters and definitions you used, and any assumption you made.

Below is the documentation you have about the warehouse.

<documentation>
{tier files, each under a heading with its file name, in order t0, t1, t2, t3}
</documentation>
```

## User message

The question's `question` text from `data/questions.yaml`, nothing else. No id, no tier, no traps, no hint about the answer type.

## Questions

All 37 in `data/questions.yaml`.

Controls, c01 to c06: answerable from the schema alone; they check that the layer does not hurt.

Definitions, q01 to q22: one number each (q21 a label and a number), needing the dictionary or the metric definitions.

Reporting rules, t01 and t02: one number each, needing a rule found only in tier 3.

Rubric, r01 to r07: an explanation or a refusal, graded on the explanation.

## Grading

Numbers: correct when the relative error against `value` in `data/answer_key.json` is within `tolerance`.

Dates: exact match.

q21: the label must equal the first row's `grp`, and its ROAS is graded as a number.

Rubric: the explanation must cover every `must_say` point and none of the `must_not_say` points, judged by hand or by a judge model.

A wrong answer that equals `trap_value` is worth noting separately: it says which trap the agent fell into.

## Log per run

Question id, tier, repeat number, every tool call with its input and output, the submitted value and explanation, correct or not, number of tool calls, input and output tokens.

## Report

Accuracy by tier, overall and by question kind. Accuracy by trap, from the `traps` field. Mean tool calls and tokens by tier. Rate of confidently wrong answers, meaning a wrong non-null value, by tier.
