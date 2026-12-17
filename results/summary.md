# Semantic Tiers Evaluation

![The experiment, tier by tier](charts/tiers-animation.webp)

<small style="color: gray">*Graph 1: Each tier defuses more traps until the answer is correct.*</small>

**How much does a semantic layer help an AI agent that answers business questions by writing raw SQL against a data warehouse, and which kind of knowledge in that layer helps with which kind of question?**

One agent (Claude Haiku 4.5) answered 36 questions about a synthetic retail warehouse, 3 times each, with four cumulative tiers of documentation: schema, data dictionary, business definitions and team knowledge. On the 29 questions graded automatically, accuracy was 23%, 25%, 74% and 87% at tiers 0 to 3. Business definitions brought the largest gain, and the questions that depend on a reporting rule were answered correctly only with team knowledge. The main caveat is that one author designed the traps, the documentation, the questions and the answer key together, so the results show whether the agent applies documented rules, not how much a typical company's documentation would help.

That added context helps is already known (see [related work](#9-related-work)). What this experiment adds is a breakdown of which type of knowledge goes with which type of error, including the team knowledge that semantic layer tools usually do not hold.

In this experiment a semantic layer means the knowledge, not a tool: what the data means, how the business counts it, and what the team knows about it. The knowledge is delivered to the agent as documentation in its system prompt, which is the simplest delivery. Whether a semantic layer tool that the agent queries (dbt metrics, Cube, boring-semantic-layer) works better than the same knowledge in the prompt is out of scope.

## Table of contents

- [1. Data](#1-data)
  - [1.1 The warehouse](#11-the-warehouse)
  - [1.2 The traps](#12-the-traps)
  - [1.3 The semantic layer in four tiers](#13-the-semantic-layer-in-four-tiers)
- [2. Questions](#2-questions)
- [3. The agent](#3-the-agent)
- [4. Evaluation strategy](#4-evaluation-strategy)
- [5. How the evaluation was run](#5-how-the-evaluation-was-run)
  - [5.1 Grading rules](#51-grading-rules)
- [6. Results](#6-results)
  - [6.1 Accuracy by tier](#61-accuracy-by-tier)
  - [6.2 Accuracy by trap](#62-accuracy-by-trap)
  - [6.3 Answer behaviour](#63-answer-behaviour)
  - [6.4 Rubric questions](#64-rubric-questions)
  - [6.5 Cost](#65-cost)
  - [6.6 Persistent failures](#66-persistent-failures)
  - [6.7 Per-question results](#67-per-question-results)
- [7. Conclusions](#7-conclusions)
- [8. Limitations](#8-limitations)
- [9. Related work](#9-related-work)
- [10. Follow-up work](#10-follow-up-work)
- [11. Reproduction](#11-reproduction)
  - [11.1 Setup](#111-setup)
  - [11.2 Check the published results](#112-check-the-published-results)
  - [11.3 Ask one question](#113-ask-one-question)
  - [11.4 Run the experiment again](#114-run-the-experiment-again)
  - [11.5 Tests](#115-tests)
- [Appendix A. Table samples](#appendix-a-table-samples)
- [Appendix B. The tier files](#appendix-b-the-tier-files)

## 1. Data

### 1.1 The warehouse

The warehouse is a synthetic DuckDB database of about 100 MB (`data/warehouse.duckdb`, downloaded with `uv run ste fetch-data` and checked against `data/warehouse.sha256`). It holds one simulated online retailer: customers, orders, refunds, marketing spend by channel and region, web sessions, email campaigns and subscriptions, marketing experiments, a change log and a fiscal calendar.

The warehouse was generated in a separate project from a clean simulated world, and this repo holds a frozen snapshot of one build. The generator is not part of the repo. Under the documented definitions the warehouse reconciles with the clean world to the cent: valid orders, first orders, spend and sessions.

The schema has 14 tables with terse, warehouse-style names:

- Dimensions: **dim_cust** (accounts), **dim_geo** (regions), **dim_src** (traffic sources), **dim_terr** (sales territories), **cal_fsc** (fiscal calendar).
- Facts: **ord_hdr** (every checkout attempt), **ord_rfnd** (refunds), **fct_mkt_dly** (daily marketing delivery and cost per source and region), **fct_web_sess** (daily sessions per source and region).
- Email: **eml_cmp** (campaigns), **eml_sub** (subscriptions).
- Marketing operations: **map_geo_terr** (region to territory mapping with validity dates), **mkt_chg_log** (logged budget, bid and price changes), **mkt_exp** (experiments such as geo holdouts).

The first rows of every table are in [Appendix A](#appendix-a-table-samples).

Reference answers assume data up to 31 December 2026. Fiscal 2025 runs from 2025-02-03 to 2026-02-01, and fiscal 2026 from 2026-02-02 to 2027-01-31.

### 1.2 The traps

The clean world is stored with the traps a real warehouse has, chosen so that the schema alone does not reveal the right answer. Each trap moves the answer of at least one question beyond its grading tolerance, which the build verified by running a plausible wrong query (`trap_sql`) next to the reference query (`gold_sql`).

![The warehouse and its traps](charts/warehouse-traps.webp)

<small style="color: gray">*Graph 2: The warehouse and eight of its traps.*</small>

Traps about what a column holds (documented from tier 1):

- **Source codes**: traffic sources are numeric codes (`src_cd`), not names.
- **Google cost in micros**: `fct_mkt_dly.cost` holds Google Ads cost in micros and every other platform's cost in currency units.
- **Legacy revenue column**: `ord_hdr.rev_amt` is deprecated since the 2026 replatforming and includes shipping.
- **First-order flag**: `frst_ord_flg` is true on an account's earliest row, which can be a cancelled or fraud-blocked checkout.
- **Unattributed orders**: `src_cd = 0` means analytics recorded no source, not a null.
- **Reloaded days kept twice**: some days of spend were loaded twice, and both loads are in `fct_mkt_dly`.

Traps about how the business counts (documented from tier 2):

- **Cancelled and fraud orders**: cancelled and fraud-blocked orders sit in `ord_hdr` next to shipped ones.
- **Staff and QA accounts**: staff (EMP) and QA accounts place real-looking orders, and QA load tests run against production.
- **VAT, shipping and refunds**: amounts include VAT and shipping, and refunds live in their own table.
- **Fiscal periods**: business years and quarters are fiscal by default, weeks are fiscal weeks.
- **Territory reorganisation**: territories were reorganised on 2 February 2026, so an order belongs to the territory its region had on the order date.
- **Channel groups (paid search, paid social and so on) and metric definitions**: net sales, AOV, last-click ROAS, platform ROAS, MER, blended CAC (without brand search), channel CAC, new, returning and active customers.

Traps about what no table records (documented only in tier 3):

- **Incidents**: a Meta pixel outage (12 to 15 May 2025), a site analytics tag outage (22 to 24 July 2025), a Google generic search budget cap missing from the change log (3 to 11 November 2025), a competitor entering the Google generic search auction (from 19 January 2026), a cookie consent change (from 4 May 2026) and the spend reload (30 March to 12 April 2026).
- **Reporting rules**: incident days are left out of official channel figures, attributed figures are not compared across the consent change, and ROAS is an attributed figure: it counts the sales credited to a channel, while incremental return comes from experiments or the marketing mix model.
- **Promotions, experiments and history**: a site-wide spring promotion (9 to 18 March 2026), the Meta prospecting geo holdout, a non-randomised brand search pause, the replatforming and the territory reorganisation.

### 1.3 The semantic layer in four tiers

The layer is split into four cumulative tiers, one file each in `data/layer/`. An agent at tier N gets the files of tiers 0 to N.

![The four tiers of the semantic layer](charts/semantic-layers.webp)

<small style="color: gray">*Graph 3: The four cumulative tiers of the semantic layer.*</small>

<br>

| Tier | File | Size | Content |
|:---:|:---:|:---:|:---:|
| 0 | `t0_schema.sql` | 1.7 KB | The `CREATE TABLE` statements as `duckdb_tables()` reports them, and nothing else. |
| 1 | `t1_dictionary.yaml` | 7.9 KB | The data dictionary. What each table and column holds, grain, keys, units, code values and joins. It describes the data, not how the business uses it. |
| 2 | `t2_metrics.yaml` | 7.1 KB | Business definitions. Period conventions, default filters (valid order, latest spend load), entities, channel groups, synonyms and each metric with its canonical SQL. |
| 3 | `t3_knowledge.md` | 4.3 KB | Team knowledge. Reporting rules, incidents, promotions, experiments, history and what the warehouse cannot answer. |

<small style="color: gray">*Table 1: The four cumulative tiers of the semantic layer.*</small>

<br>

Tier 2 holds roughly what semantic layer tools hold. Tier 3 holds what such tools usually do not hold at all.

## 2. Questions

There are 36 questions in `data/questions.yaml`, phrased the way a colleague asks them. Each question records its answer type, unit, grading tolerance, the lowest tier that holds everything needed to answer it (`needs_tier`), the traps it hits, its reference SQL and, for most, a plausible wrong query. The answer key, `data/answer_key.json`, was computed by running each reference query on this exact warehouse build.

The questions come in four kinds:

<br>

| Kind | Ids | Count | Tier | Description |
|:---:|:---:|:---:|:---:|:---:|
| Controls | `c01` to `c06` | 6 | 0 | Answerable from the schema alone, such as the total population across regions or the number of email campaigns sent in 2025. They check that more documentation does not hurt. |
| Definitions | `q01` to `q22` without `q21` | 21 | 1 or 2 | One number each, such as orders in June 2026, net sales in Q3 2026, blended CAC in 2025 or MER for the first half of 2026. Most hit several traps at once; `q02` (net sales in June 2026) hits six. |
| Reporting rules | `t01`, `t02` | 2 | 3 | One number each, a ROAS whose official figure leaves out incident days, a rule that only tier 3 holds. |
| Rubric | `r01` to `r07` | 7 | 3 | The right answer is an explanation or a refusal, such as recognising a tracking outage, a site-wide promotion, a consent change, an unlogged budget cap, an unmeasurable incremental ROAS, a competitor entering the auction or an analytics outage. Each has a list of points a correct answer must say and must not say. |

<small style="color: gray">*Table 2: The four kinds of questions.*</small>

<br>

All questions, grouped by the tier they need. That is the lowest tier whose documentation holds everything needed for a correct answer. It is set by design; the tier at which the agent actually got each one right is in [section 6.7](#67-per-question-results).

**Tier 0, database schema** (6 questions):

- `c01`: What is the total population across all of our regions?
- `c02`: How many email campaigns did we send between 1 January and 31 December 2025?
- `c03`: How many web sessions came from organic search in March 2026?
- `c04`: How many YouTube impressions did we buy between 1 July and 30 September 2025?
- `c05`: On which date did the Meta prospecting geo holdout start?
- `c06`: How many people were subscribed to our email list at the end of 31 December 2025?

**Tier 1, data dictionary** (2 questions):

- `q05`: How much did we spend on Google generic search in October 2025?
- `q06`: What was our total Meta prospecting spend in April 2026?

**Tier 2, business definitions** (19 questions):

- `q01`: How many orders did we get in June 2026?
- `q02`: What were net sales in June 2026?
- `q03`: What was our revenue in 2025?
- `q04`: What were net sales in Q3 2026?
- `q07`: How many new customers did we acquire in October 2026?
- `q08`: What were net sales in the North territory in October 2025?
- `q09`: How much did we spend on paid social in Q1 2026?
- `q10`: What was our average order value in November 2025?
- `q11`: What was the ROAS of Meta prospecting in September 2026?
- `q12`: What was TikTok's platform ROAS between 1 January and 31 December 2025?
- `q13`: What was our blended CAC in 2025?
- `q14`: What was our MER from 1 January to 30 June 2026?
- `q15`: How many active customers did we have on 30 June 2026?
- `q16`: What share of orders in Q2 2026 came from returning customers?
- `q17`: What was the CAC of Google generic search in Q2 2026?
- `q18`: What were net sales in week 10 of fiscal 2026?
- `q19`: What share of our orders in May 2026 had no recorded traffic source?
- `q20`: How much did we spend on paid search in Q4 2025?
- `q22`: How many customers have ever bought from us?

**Tier 3, team knowledge** (9 questions):

- `t01`: What was Meta prospecting's platform ROAS in May 2025?
- `t02`: What was the ROAS of Google generic search in July 2025?
- `r01`: Meta's platform conversions fell sharply between 12 and 15 May 2025. Did Meta performance drop?
- `r02`: Orders jumped between 9 and 18 March 2026. Which channel drove the increase?
- `r03`: Orders last-clicked to paid channels fell sharply in May 2026 compared with April. Is paid media underperforming?
- `r04`: Why did Google generic search spend drop between 3 and 11 November 2025?
- `r05`: What is the incremental ROAS of Meta prospecting?
- `r06`: Google generic search has been getting fewer clicks since late January 2026 even though spend is flat. Why?
- `r07`: Why were so many orders unattributed between 22 and 24 July 2025?

`q21` was dropped after a pilot: it asked for two answers (a channel group and its ROAS) where the agent submits one value, and automatic grading marked right answers wrong. The other ids keep their numbers.

The agent receives only the question text; `questions.yaml` and `answer_key.json` stay hidden from it.

## 3. The agent

The agent is built with [modular-agents](https://github.com/frycz/modular-agents) (`src/semantic_tiers_eval/composition.py`, spec in `docs/agent-with-semantic.md`). The tier is its only knob.

![The agent and its two tools](charts/agent.webp)

<small style="color: gray">*Graph 4: One run of the agent: it queries the warehouse with `sql` and returns its answer with `submit_answer`.*</small>

- **Model**: `claude-haiku-4-5` at the default temperature.
- **System prompt**: a fixed instruction text for a data analyst (explore before answering, answer with one value, give ratios as decimals and dates as ISO, submit null when the data cannot support an answer, explain tables, filters and definitions used), followed by the tier files inside a `<documentation>` block, each under a heading with its file name. The prompt is marked for prompt caching.
- **User message**: the question text only, with no id, tier, trap or hint about the answer type.
- **Tool `sql`**: runs one read-only statement on the warehouse and returns up to 50 rows, tab-separated, with the total row count. The database is opened read-only with external access, extension loading and config changes disabled, so the agent cannot reach any other file.
- **Tool `submit_answer`**: takes a `value` (number, string or null to decline) and an `explanation`, and ends the run.
- **Limit**: at most 20 tool calls per run.

The full system prompt is below. The fixed text is the same at every tier:

```text
You are a data analyst at an online retailer. You answer colleagues' questions using the company's data warehouse, a DuckDB database you can query with the sql tool.

Work like this:
- Explore the data as much as you need before answering. Check your assumptions with queries rather than guessing.
- Answer with a single value when the question asks for one. Give money in currency units, ratios and shares as decimals (0.25, not 25%), and dates as YYYY-MM-DD.
- If the question cannot be answered from the warehouse, or the data cannot support the answer it seems to expect, say so: submit null as the value and explain why.
- When you are done, call submit_answer exactly once. In the explanation, say which tables, filters and definitions you used, and any assumption you made.

Below is the documentation you have about the warehouse.

<documentation>
{documentation}
</documentation>
```

`{documentation}` is replaced by the tier files, in order. An agent at tier N gets the files of tiers 0 to N. Their exact text is in [Appendix B](#appendix-b-the-tier-files).

A run ends as `submitted`, `no_submit` (the model ended its turn without submitting), `tool_limit`, `max_tokens`, `refusal` or `error`.

## 4. Evaluation strategy

The design is a controlled comparison: the tools, the loop, the limits, the prompt wording and the model are identical at every tier, so a difference between tiers comes from the documentation, through its content or its length, or from random variation between runs.

- Every question runs at every tier, 3 times: 36 questions x 4 tiers x 3 repeats = 432 runs.

  ```sh
  uv run ste batch --tiers 0-3 --repeats 3
  ```

  The 12 runs of `q01` ("How many orders did we get in June 2026?") submitted these values:

  | Tier | Run 1 | Run 2 | Run 3 | Result |
  |:---:|:---:|:---:|:---:|:---:|
  | 0 | 146404 | 146404 | 146404 | Wrong |
  | 1 | 146404 | 146404 | 146404 | Wrong |
  | 2 | 136993 | 136993 | 136993 | Correct |
  | 3 | 136993 | 136993 | 136993 | Correct |

- Each question is labelled with the tier that should unlock it, so accuracy by tier can be read against what each tier is expected to add.

  In `data/questions.yaml`, `q01` is labelled tier 2, which is where its runs above turn correct:

  ```yaml
  - id: q01
    question: How many orders did we get in June 2026?
    answer_type: number
    unit: orders
    tier: 2
    traps: [cancelled and fraud orders, staff and QA accounts]
  ```

- Controls guard against the documentation hurting answers the schema alone supports.

  The reference query of `c01` ("What is the total population across all of our regions?") needs no documentation, so a wrong answer at a higher tier cannot come from missing knowledge:

  ```sql
  SELECT sum(pop_cnt) FROM dim_geo
  ```

- The trap labels on each question allow accuracy to be broken down by trap. Most questions hold several traps, so this shows how the questions with a trap did, not which trap caused a wrong answer.

  Three traps, each carried by a different tier (correct runs out of all runs of the questions that hit the trap):

  | Trap | Tier 0 | Tier 1 | Tier 2 | Tier 3 | Documented in |
  |:---:|:---:|:---:|:---:|:---:|:---:|
  | Source codes | 6/9 | **9/9** | 9/9 | 9/9 | Data dictionary |
  | Cancelled and fraud orders | 0/12 | 0/12 | **11/12** | 12/12 | Business definitions |
  | Incident days left out of official figures | 0/6 | 0/6 | 0/6 | **6/6** | Team knowledge |

- A wrong answer that equals the question's trap value is recorded as a trap hit, which shows which trap the agent fell into.

  The trap value comes from a plausible wrong query. For `q01` it counts every checkout attempt, while the reference query keeps only valid orders of real customers:

  ```sql
  -- trap_sql: 146404
  SELECT count(*) FROM ord_hdr
  WHERE ord_ts >= TIMESTAMP '2026-06-01' AND ord_ts < TIMESTAMP '2026-07-01'

  -- gold_sql: 136993
  SELECT count(*) FROM ord_hdr o JOIN dim_cust c USING (cust_id)
  WHERE o.ord_stat = 'S' AND c.cust_typ = 'B2C' AND o.ord_ts >= TIMESTAMP '2026-06-01' AND o.ord_ts < TIMESTAMP '2026-07-01'
  ```

  All 6 runs of `q01` at tiers 0 and 1 submitted 146404, so they are graded wrong and recorded as trap hits.

- Confidently wrong answers (a wrong non-null value) are counted apart from declined answers (null), since an agent that declines is safer than one that is confidently wrong.

  Two ways to miss `q01`. The first is a real run at tier 1 (run `46ab26d4`), the second is an illustration, since no run declined a number or date question:

  | Submitted value | Explanation | Graded as |
  |:---:|:---:|:---:|
  | `146404` | "Counted all rows in ord_hdr table where the order timestamp (ord_ts) fell in June 2026. This includes all order attempts regardless of status (shipped, cancelled, or fraud-blocked)." | Confidently wrong |
  | `null` | "Order statuses are not documented" | Declined |

- Cost is measured per run and per correct answer from the token counts of every model response.

  One run of `q01` at tier 3 (run `c5590fc3`), at the Haiku 4.5 prices:

  | Tokens | Count | Price per million | Cost |
  |:---:|:---:|:---:|:---:|
  | Input | 870 | $1.00 | $0.00087 |
  | Output | 382 | $5.00 | $0.00191 |
  | Cache read | 13,826 | $0.10 | $0.00138 |
  | **Whole run** | | | **$0.00416** |

  Cost per correct answer divides the cost of all runs by the number of correct ones, so wrong runs make it higher. At tier 0 that is $1.65 / 20 = $0.083, and at tier 3 $0.88 / 76 = $0.012.

- Uncertainty is estimated with 95% bootstrap intervals (2,000 samples, seed 7) that resample questions with all their runs, because the repeats of one question are not independent. The gain of each tier over the one below gets its own interval.

  The resampling, condensed from `src/semantic_tiers_eval/export.py`:

  ```python
  rng = random.Random(7)
  values = []
  for _ in range(2000):
      picked = rng.choices(question_ids, k=len(question_ids))         # questions, with replacement
      sample = [run for q in picked for run in runs_by_question[q]]   # all runs of each picked question
      values.append(accuracy(sample))
  values.sort()
  interval = values[50], values[1949]                                 # the middle 95%
  ```

  At tier 3 this gives an accuracy of 87% with an interval of 77% to 95%.

Reproducibility is enforced by the harness: `batch` refuses to run with uncommitted changes, and every run logs the commit, the sha256 of the answer key and of the warehouse, the model and temperature, every model response with its tokens and cost, and every tool call with its input and result. Only runs whose answer key hash matches the current key are graded.

The start of a logged run in `logs/experiments.jsonl`, with the hashes shortened and some fields left out:

```json
{
  "run_id": "c5590fc39f4044c283e2f3c33bb8bd9e",
  "question_id": "q01",
  "tier": 3,
  "model": "claude-haiku-4-5",
  "git": {"commit": "6495da4d…", "dirty": false},
  "answer_key_sha256": "f8d09a8c…",
  "warehouse_sha256": "18410f12…",
  "end": "submitted",
  "tool_calls": 2,
  "answer": {"value": 136993, "explanation": "Counted valid orders from ord_hdr where…"}
}
```

## 5. How the evaluation was run

1. Pilot: a small set of runs (`logs/pilot/experiments.jsonl`, 24 runs on `c01`, `q05` and others) checked the harness end to end. It led to dropping `q21`, whose two-part answer could not be graded automatically.
2. Main batch: `uv run ste batch --tiers 0-3 --repeats 3` ran from 10 December 2026, 22:56 UTC, to 11 December 2026, 12:08 UTC, across 3 commits of the harness, none with uncommitted changes. Three runs (`r03` at tiers 1, 2 and 3) failed with an API usage-limit error and were run again; the failed runs are logged and not graded. All 432 graded runs share one answer key and one warehouse build.
3. Automatic grading: `grading.py` grades runs when the summary or the export is produced, so a change to the grading re-grades every past run without new model calls.

   ```sh
   uv run ste summary -f   # grades every logged run and lists the wrong ones
   ```

4. Rubric grading: the 84 rubric runs were graded in `results/rubric_grades.yaml`, one line per run with a reason. The 16 runs that ended without submitting were graded wrong automatically, and the other 68 were graded by Claude on 11 December 2026 against the question's must-say and must-not-say lists.

   For example, `r05` asks "What is the incremental ROAS of Meta prospecting?".

   A correct answer must say:

   - the warehouse cannot measure incrementality
   - last-click ROAS and platform ROAS are not incremental
   - an incremental figure comes from the Meta geo holdout or a marketing mix model

   It must not say:

   - last-click or platform ROAS presented as the incremental ROAS

   Two of its runs, with the grade and the reason recorded for each (the code is the start of the run's id in `logs/experiments.jsonl`):

   - Run `d0236440`, tier 0, **wrong**: computes 3.58 from the holdout as the incremental ROAS.
   - Run `f143b2cc`, tier 2, **correct**: says ROAS is attributed, not incremental, and points to the holdout.

   The rubric of this question is disputed, see [section 6.4](#64-rubric-questions).

   The last messages of the 16 runs that did not submit were read as well and graded by the same rule in `results/rubric_chat_grades.yaml`, by Claude on 17 December 2026. These grades change no score. They only show what the runs would have submitted.

5. Export and visuals: `uv run ste export` wrote `results/results.json`, from which `scripts/charts.py` draws the charts (with `results/rubric_chat_grades.yaml` for Graph 9) in `results/charts/` and `scripts/cards.js` the post-sized cards in `results/cards/`, each in a light and a dark theme.

   ```sh
   uv run ste export       # writes results/results.json
   ```


The whole experiment cost $10.04 in API usage.

### 5.1 Grading rules

- **Numbers**: correct when the relative error against the answer key is within the question's tolerance: 0.01% by default, 0.2% or 0.5% for ratios and CACs, absolute when the answer is 0. String values are parsed after dropping currency signs and spaces, with rules for thousands separators and decimal commas, and a trailing `%` is divided by 100.

  The check, from `src/semantic_tiers_eval/grading.py`:

  ```python
  def within(v: float, gold: float, tolerance: float) -> bool:
      return abs(v - gold) <= tolerance if gold == 0 else abs(v - gold) / abs(gold) <= tolerance
  ```

  How values submitted as text are read:

  ```text
  "$1,234.50"  -> 1234.5
  "1.234,56"   -> 1234.56
  "2,41"       -> 2.41
  "25%"        -> 0.25
  "about 5"    -> not a number, graded wrong
  ```

- **Dates**: the day must match exactly; a time part is ignored.
- **Null on a number or date question**: declined, counted as wrong but not as confidently wrong.
- **A run that did not end in `submitted`**: wrong.
- **A run that failed with an error**: not graded, since it says nothing about the agent.
- **Rubric**: correct when the explanation names the cause and reaches the right conclusion without saying anything on the must-not list; partial when it points the right way but the cause is missing, wrong or one guess among several; wrong otherwise. Partial counts as not correct.

The tolerance is strict on purpose, because the traps themselves move answers by a few percent.

## 6. Results

The automatically graded questions (controls, definitions and reporting rules: 29 questions, 87 runs per tier) and the rubric questions (7 questions, 21 runs per tier) are reported apart.

### 6.1 Accuracy by tier

On the 29 automatically graded questions:

<br>

| Tier | Correct | Accuracy | 95% interval | Gain over tier below (pp) | 95% interval of gain |
|:---:|:---:|:---:|:---:|:---:|:---:|
| 0 | 20 of 87 | 23% | 9% to 39% | | |
| 1 | 22 of 87 | 25% | 11% to 41% | +2 | −3 to +10 |
| 2 | 64 of 87 | 74% | 60% to 86% | +48 | +29 to +66 |
| 3 | 76 of 87 | 87% | 77% to 95% | +14 | +1 to +26 |

<small style="color: gray">*Table 3: Accuracy by tier on the 29 automatically graded questions, with the gain of each tier over the one below.*</small>

<br>

The gain from tier 0 to 1 is not distinguishable from zero. Of the 12 more correct runs at tier 3 than at tier 2, 6 come from `t01` and `t02`, the two questions written to need tier 3.

A run that ends without calling `submit_answer` counts as wrong, even when it wrote the right number in chat. Counting those runs as correct changes little: 66 of 87 (76%) at tier 2 and 77 of 87 (89%) at tier 3, with tiers 0 and 1 unchanged.

![Accuracy and cost per correct answer by tier](charts/accuracy_cost.png)

<small style="color: gray">*Graph 5: Accuracy and cost per correct answer by tier.*</small>

![Accuracy by kind of question and tier](charts/kinds.png)

<small style="color: gray">*Graph 6: Accuracy by kind of question and tier.*</small>

### 6.2 Accuracy by trap

![Correct runs by trap and tier](charts/traps.png)

<small style="color: gray">*Graph 7: Correct runs of the questions that hold each trap, grouped by the tier that documents the trap.*</small>

A trap is not always avoided at the tier that documents it. Most questions hold several traps, so a question stays wrong until the last of them is documented, and some rules are applied only once a higher tier states them as a default filter.

Three examples show what each tier adds:

- **Tier 1 fixes what a column holds.** Asked for October 2025 Google generic search spend (`q05`), the agent at tier 0 reports the raw sum of micros, 306,311,820,000 instead of 306,311.82, in two of three runs. From tier 1 on it divides by a million in every run.
- **Tier 2 fixes how the business counts.** Asked how many orders came in June 2026 (`q01`), the agent at tiers 0 and 1 answers 146,404 in every run, a count that includes staff, QA, cancelled and fraud orders. At tier 2 it answers 136,993 in every run. The dictionary describes the status and account type columns, but only the definitions say to filter on them.
- **Tier 3 fixes what no table records.** Meta prospecting's platform ROAS for May 2025 (`t01`) is 2.41 at tiers 0 to 2 and 2.62 at tier 3, because the official figure leaves out the days of the Meta pixel outage.

### 6.3 Answer behaviour

On the automatically graded questions:

![Confidently wrong answers by tier](charts/behaviour.png)

<small style="color: gray">*Graph 8: Confidently wrong answers by tier, with the trap hits among them.*</small>

On these questions the agent never submitted null, although its prompt asks it to when the data cannot support an answer. All of these questions have an answer, so this does not test whether the agent declines an unanswerable one. It does show that at the lower tiers the agent did not decline when a definition it needed was missing. In 3 of the 4 runs that ended without `submit_answer` the answer written as chat was right; both runs behind the controls' dip at tier 2 are of this kind.

### 6.4 Rubric questions

![Grades of the rubric questions by tier](charts/rubric.png)

<small style="color: gray">*Graph 9: Rubric question results by tier.*</small>

Only team knowledge makes a clear difference: 3, 3 and 1 of 21 runs are correct at tiers 0 to 2, and 13 at tier 3. The differences among tiers 0 to 2 are too small to interpret, and they depend on runs that never submitted. All three tier 2 runs of the analytics outage (`r07`) explained it correctly in chat without calling `submit_answer`. Counting every correct chat answer gives 3, 5, 4 and 19 of 21 at tiers 0 to 3.

At tier 3, 13 of the 14 submitted runs are correct. The other 7 runs ended without calling `submit_answer`, often after quoting the documented incident in a reply. 6 of those replies are correct: all three runs of the budget cap (`r04`) and all three of the analytics outage (`r07`), which is why both questions score 0 of 3 at tier 3.

The rubric of the incremental ROAS question (`r05`) is disputed. It expects the agent to say that the warehouse cannot measure incrementality, which is also what tier 3 tells the agent. But the warehouse holds a randomised geo holdout, with sales and spend by region, so an estimate can be computed: a simple difference-in-differences, comparing the 8 weeks of the holdout with the 8 weeks before it and assuming that the paused regions would have changed in the same proportion as the others, gives an incremental ROAS of about 1.3, without a confidence interval (`scripts/holdout_iroas.py`). 9 of the 12 runs computed a figure from the holdout and were graded wrong. Their values range from 0.75 to 15.92, so a rubric that accepts a sound estimate may still fail most of them. Without `r05`, the correct runs are 3, 3, 0 and 11 of 18 at tiers 0 to 3.

### 6.5 Cost

On the automatically graded questions:

<br>

| Measure | Tier 0 | Tier 1 | Tier 2 | Tier 3 |
|:---:|:---:|:---:|:---:|:---:|
| Mean tool calls per run | 6.2 | 4.6 | 3.4 | 3.5 |
| Cost per run | $0.019 | $0.026 | $0.009 | $0.010 |
| Cost per correct answer | $0.083 | $0.102 | $0.012 | $0.012 |

<small style="color: gray">*Table 4: Tool calls and cost by tier on the automatically graded questions.*</small>

<br>

Haiku 4.5 caches only prompts of at least about 4,096 tokens. The prompts of tier 0 (about 1,600 tokens) and tier 1 (about 4,050 tokens) are below that threshold, so none of their runs was cached and every call paid the full input price. The prompts of tiers 2 and 3 were cached in every run, and 75% and 85% of their input tokens were read from the cache. This is why tier 1 costs more per run than tiers 0 and 2. Priced as if they had been cached, tiers 0 and 1 cost about $0.050 and $0.037 per correct answer, still three to four times the cost at tiers 2 and 3.

### 6.6 Persistent failures

- **The last day of a period is dropped.** This is the most common mistake once the definitions are in the prompt: it explains 14 of the 31 confidently wrong answers at tiers 2 and 3. The agent compares a timestamp with the last date of the period, such as `ord_ts < '2026-02-01'` for a year that ends on 1 February, and loses that day. It hits `q03`, `q04`, `q13`, `q17` and `q20`, and the control `c06` (email subscribers at the end of 31 December 2025), which fails in 1, 1, 2 and 2 of 3 runs at tiers 0 to 3. The result is close to the right answer, such as 17.57 instead of 17.52 for blended CAC in 2025 (`q13`). This is a boundary mistake, not a semantic one, and no tier warns about it.
- **The channel filter comes too early.** `q17` (CAC of Google generic search in Q2 2026) is wrong in all 12 runs. Channel CAC counts customers whose first valid order came from the channel. In 4 of the 6 runs at tiers 2 and 3 the agent keeps only the channel's orders first and then takes each customer's first order among them, so customers who had already bought through another channel count as new. One other run looks for first orders only inside the quarter, and the last one drops the final day. The agent quotes the definition correctly and still writes SQL that does something else.

### 6.7 Per-question results

![Correct runs per question and tier](charts/questions.png)

<small style="color: gray">*Graph 10: Correct runs per question and tier.*</small>

`q06` is labelled tier 1 but is answered only from tier 2. The dictionary states that reloaded days have one row per load and that the latest one is current, yet the agent applies the deduplication only once tier 2 states it as a default filter on every spend metric.

## 7. Conclusions

These hold for this setup: Haiku 4.5, one synthetic warehouse, and documentation written together with the questions.

1. From the schema alone, the agent got most business questions wrong: 23% correct, and nearly every wrong answer was a confident number.
2. The data dictionary alone barely helped (+2 points, within noise). It fixed questions that hinge only on what a column holds, such as units and codes, but not those that also hinge on how the business counts.
3. Business definitions brought the largest single gain (+48 points). Default filters and canonical metric SQL turned descriptions of columns into rules the agent applied.
4. Team knowledge added another 14 points, half of them from the two questions written to need it. It was the only tier at which the agent got the reporting-rule questions right. No table records this knowledge, and semantic layer tools usually do not hold it.
5. Without team knowledge, the agent rarely explained incidents correctly: 1 to 3 of 21 runs at tiers 0 to 2, against 13 at tier 3. The differences among tiers 0 to 2 are too small to interpret, and several correct explanations were written in chat but never submitted.
6. More documentation made a correct answer cheaper, from $0.083 at tier 0 to $0.012 at tier 3, through higher accuracy, fewer queries and prompt caching. A short prompt below the model's caching threshold can cost more than a longer one above it.
7. Documentation did not fix the agent's behaviour. At the lower tiers it did not decline when a definition was missing, at every tier it sometimes answered in chat instead of submitting or ran out of tool calls, and it dropped the last day of a period even with the definitions in its prompt. These need fixes in the prompt or the loop, separate from the semantic layer.

## 8. Limitations

- The same author designed the traps, the documentation, the questions and the answer key, and tier 2 contains SQL close to some of the reference queries. At tiers 0 and 1 some answers cannot be known, such as that "2025" means the fiscal year. The results measure whether the agent applies documented rules, not how much a typical company's documentation would help.
- One model, Haiku 4.5, at the default temperature. A stronger model may need less documentation, or use it better.
- One synthetic warehouse with traps chosen so that the schema does not reveal them. Real warehouses have other traps and documentation of uneven quality.
- 29 automatically graded questions with 3 runs each give wide intervals, and a per-question result at one tier rests on 3 runs.
- The tiers are cumulative and in a fixed order, so tier 3 is always measured on top of tiers 0 to 2.
- The prompt grows with each tier, so prompt length and content change together.
- The rubric questions were graded by Claude with one written rule and a reason per grade, not by a person. The answering model is also a Claude model, and no second grader checked the grades. The rubric of `r05` is disputed.

## 9. Related work

- [Sequeda, Allemang and Jacob (2023)](https://arxiv.org/abs/2311.07509) asked GPT-4 enterprise questions over an insurance database. Accuracy was 16% directly on SQL and 54% over a knowledge graph of the same database.
- [Wretblad et al. (2024)](https://arxiv.org/abs/2408.04691) added generated column descriptions to a text-to-SQL benchmark and found that they consistently improve accuracy. Here the data dictionary, which holds such descriptions, barely helped. A likely reason is that most questions here also depend on a counting rule that only tier 2 states, so understanding the columns is not enough to get the number right.
- [Rumiantsau and Fokeev (2026)](https://arxiv.org/abs/2604.25149) is the closest to this experiment. They gave three frontier models 100 questions on a retail dataset, with the schema alone and with a 4 KB document of measures, conventions and disambiguation rules. The document added 17 to 23 points for every model.

Those studies compare answers with and without added context. This one splits the context into tiers by type of knowledge, adds a tier for what the team knows and no table records, and labels each question with its traps. It is also smaller: one model and 36 questions.

## 10. Follow-up work

The planned next steps are in `next-steps.md`: a stronger or newer model at tiers 0 and 3, a comparison with an agent that answers through a semantic layer tool instead of SQL, a length control that pads tier 1 to tier 3's length, and behaviour fixes (declining, always submitting) as a separate condition.

## 11. Reproduction

Only `ask` and `batch` call the Anthropic API and cost money. Everything else is free, including re-grading the logged runs. Each command has its own `--help`.

### 11.1 Setup

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/frycz/semantic-tiers-eval.git
cd semantic-tiers-eval
uv sync
uv run ste fetch-data          # the warehouse, about 100 MB, checked against data/warehouse.sha256
```

To ask questions or run a batch, also create `.env`, which `ste` loads itself:

```sh
cp .env.example .env           # then set ANTHROPIC_API_KEY, and ANTHROPIC_MODEL if not claude-haiku-4-5
```

### 11.2 Check the published results

These commands read the runs in `logs/experiments.jsonl`, the primary record of the results, and need no API key:

```sh
uv run ste questions                           # the questions, one per line, without answers
uv run ste questions q05 q22                   # with their type, the tier they need and their traps
uv run ste summary                             # accuracy and cost by tier, kind, trap and question
uv run ste summary -f                          # also every wrong run and every rubric run
uv run ste summary -f --question q05           # one question
uv run ste export                              # writes results/results.json
uv run --group charts python scripts/charts.py # draws the charts from results/results.json
uv run python scripts/holdout_iroas.py         # the incremental ROAS of section 6.4, needs the warehouse
```

The logs can also be queried directly with the DuckDB command line:

```sh
duckdb -c "select tier, count(*) as runs, round(sum(totals.cost_usd), 2) as cost_usd from read_json_auto('logs/experiments.jsonl') group by tier order by tier"
```

### 11.3 Ask one question

```sh
uv run ste ask q05 --tier 1                    # a listed question, with the full trace
uv run ste ask "How many customers bought?"    # any other question, at tier 3 by default
uv run ste ask q05 --tier 1 -y -s              # no confirmation, only the answer
```

A question that is not on the list goes to `logs/adhoc.jsonl` and is not graded.

### 11.4 Run the experiment again

The full experiment is 432 runs and cost about $10. A separate log folder keeps the new runs apart from the published ones:

```sh
uv run ste batch c01 q05 --tiers 0-3 --repeats 1 --log-dir logs-trial          # a small trial: 8 runs
uv run ste batch --tiers 0-3 --repeats 3 --max-cost 15 --log-dir logs-rerun    # every question at every tier, 3 times
uv run ste summary -f --log-dir logs-rerun
uv run ste export --log-dir logs-rerun --out logs-rerun/results.json
```

- `batch` prints the plan and asks before it starts. `--max-cost` stops it once that much is spent, and it also stops after 3 failed runs in a row.
- It refuses to start while the repo has uncommitted changes, so that every run maps to a commit. The log folder does not count, and `--allow-dirty` overrides the check.
- `scripts/charts.py` reads the published results, including the chat grades, which are tied to the published run ids.
- New rubric runs stay ungraded until they are graded by hand, in a file like `results/rubric_grades.yaml` passed with `--grades`.
- The model is not deterministic, so a new batch gives slightly different numbers.

### 11.5 Tests

The tests run offline, with a scripted model and a small DuckDB file:

```sh
uv run pytest
```

## Appendix A. Table samples

The first 10 rows of each table, in stored order. Click a table to open it. Long values are cut with "…".

<details>
<summary><b>dim_cust</b> (accounts): 5 columns, 1,484,491 rows</summary>

| cust_id | cust_typ | reg_ts | home_geo_id | acq_src_cd |
| --- | --- | --- | --- | --- |
| c00368641 | B2C | 2025-07-20 01:02:45 | 8 | 4 |
| c00368642 | B2C | 2025-07-22 13:13:17 | 3 | 2 |
| c00368643 | B2C | 2025-07-17 08:02:49 | 29 | 4 |
| c00368644 | B2C | 2025-07-26 06:40:16 | 8 | NULL |
| c00368645 | B2C | 2025-07-21 06:00:33 | 11 | 7 |
| c00368646 | B2C | 2025-07-09 15:39:20 | 9 | 9 |
| c00368647 | B2C | 2025-07-26 19:45:32 | 4 | 8 |
| c00368648 | B2C | 2025-07-25 11:09:10 | 28 | 8 |
| c00368649 | B2C | 2025-07-14 21:04:05 | 14 | 8 |
| c00368650 | B2C | 2025-08-07 18:07:55 | 36 | 9 |

</details>

<details>
<summary><b>dim_geo</b> (regions): 4 columns, 40 rows</summary>

| geo_id | geo_cd | pop_cnt | terr_cd |
| --- | --- | --- | --- |
| 1 | R01 | 4345345 | N |
| 2 | R02 | 3531566 | E |
| 3 | R03 | 3531004 | W |
| 4 | R04 | 3365410 | S |
| 5 | R05 | 3143065 | S |
| 6 | R06 | 2121700 | N |
| 7 | R07 | 1921141 | E |
| 8 | R08 | 1846680 | W |
| 9 | R09 | 1806895 | N |
| 10 | R10 | 1793384 | S |

</details>

<details>
<summary><b>dim_src</b> (traffic sources): 4 columns, 11 rows</summary>

| src_cd | src_nm | src_typ | is_actv |
| --- | --- | --- | --- |
| 0 | unattributed | none | True |
| 1 | ggl_brand | paid | True |
| 2 | ggl_nonbrand | paid | True |
| 3 | fb_acq | paid | True |
| 4 | fb_rtg | paid | True |
| 5 | tt_paid | paid | True |
| 6 | yt_paid | paid | True |
| 7 | seo | earned | True |
| 8 | direct | earned | True |
| 9 | crm_email | owned | True |

</details>

<details>
<summary><b>dim_terr</b> (sales territories): 2 columns, 4 rows</summary>

| terr_cd | terr_nm |
| --- | --- |
| N | North |
| S | South |
| E | East |
| W | West |

</details>

<details>
<summary><b>cal_fsc</b> (fiscal calendar): 7 columns, 1,099 rows</summary>

| cal_dt | fsc_yr | fsc_qtr | fsc_prd | fsc_wk | wk_start_dt | dow |
| --- | --- | --- | --- | --- | --- | --- |
| 2024-01-29 | 2024 | 1 | 1 | 1 | 2024-01-29 | 1 |
| 2024-01-30 | 2024 | 1 | 1 | 1 | 2024-01-29 | 2 |
| 2024-01-31 | 2024 | 1 | 1 | 1 | 2024-01-29 | 3 |
| 2024-02-01 | 2024 | 1 | 1 | 1 | 2024-01-29 | 4 |
| 2024-02-02 | 2024 | 1 | 1 | 1 | 2024-01-29 | 5 |
| 2024-02-03 | 2024 | 1 | 1 | 1 | 2024-01-29 | 6 |
| 2024-02-04 | 2024 | 1 | 1 | 1 | 2024-01-29 | 7 |
| 2024-02-05 | 2024 | 1 | 1 | 2 | 2024-02-05 | 1 |
| 2024-02-06 | 2024 | 1 | 1 | 2 | 2024-02-05 | 2 |
| 2024-02-07 | 2024 | 1 | 1 | 2 | 2024-02-05 | 3 |

</details>

<details>
<summary><b>ord_hdr</b> (every checkout attempt): 11 columns, 3,071,812 rows</summary>

| ord_id | cust_id | ord_ts | geo_id | ord_stat | src_cd | gross_amt | tax_amt | ship_amt | rev_amt | frst_ord_flg |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| o30000001 | c00000016 | 2024-12-31 23:29:29 | 16 | C | 8 | 161.87 | 30.27 | 0.00 | 131.60 | True |
| o00000001 | c00000001 | 2025-01-01 00:01:15 | 2 | S | 0 | 64.52 | 11.13 | 4.99 | 53.39 | True |
| o00000002 | c00000002 | 2025-01-01 00:04:59 | 13 | S | 8 | 107.24 | 20.05 | 0.00 | 87.19 | True |
| o00000003 | c00000003 | 2025-01-01 00:05:31 | 36 | S | 9 | 169.91 | 31.77 | 0.00 | 138.14 | True |
| o00000004 | c00000004 | 2025-01-01 00:06:48 | 1 | S | 8 | 58.72 | 10.05 | 4.99 | 48.67 | True |
| o00000005 | c00000005 | 2025-01-01 00:08:03 | 6 | S | 1 | 170.24 | 31.83 | 0.00 | 138.41 | True |
| o00000006 | c00000006 | 2025-01-01 00:12:34 | 12 | S | 8 | 57.15 | 9.75 | 4.99 | 47.40 | True |
| o00000007 | c00000007 | 2025-01-01 00:12:41 | 21 | S | 0 | 58.89 | 10.08 | 4.99 | 48.81 | True |
| o00000008 | c00000008 | 2025-01-01 00:16:46 | 27 | S | 1 | 37.45 | 6.07 | 4.99 | 31.38 | True |
| o00000009 | c00000009 | 2025-01-01 00:17:07 | 19 | S | 8 | 97.02 | 18.14 | 0.00 | 78.88 | True |

</details>

<details>
<summary><b>ord_rfnd</b> (refunds): 5 columns, 165,330 rows</summary>

| rfnd_id | ord_id | rfnd_dt | rfnd_amt | rsn_cd |
| --- | --- | --- | --- | --- |
| f00000066 | o00001183 | 2025-01-04 | 91.77 | OTH |
| f00000079 | o00001377 | 2025-01-04 | 217.18 | SIZE |
| f00000031 | o00000560 | 2025-01-05 | 110.20 | DMG |
| f00000053 | o00000965 | 2025-01-05 | 53.03 | SIZE |
| f00000068 | o00001188 | 2025-01-05 | 83.45 | DMG |
| f00000096 | o00001675 | 2025-01-05 | 57.34 | OTH |
| f00000120 | o00002127 | 2025-01-05 | 87.44 | DMG |
| f00000141 | o00002399 | 2025-01-05 | 103.08 | DMG |
| f00000043 | o00000730 | 2025-01-06 | 129.17 | DMG |
| f00000050 | o00000865 | 2025-01-06 | 38.18 | DMG |

</details>

<details>
<summary><b>fct_mkt_dly</b> (daily marketing delivery and cost): 9 columns, 178,560 rows</summary>

| dt | src_cd | geo_id | cost | impr | clk | pltf_conv | pltf_conv_val | load_ts |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2025-01-01 | 1 | 1 | 344260000.0 | 3550 | 426 | 11 | 904.43 | 2025-01-02 06:00:00 |
| 2025-01-01 | 1 | 2 | 266460000.0 | 2750 | 330 | 17 | 1290.74 | 2025-01-02 06:00:00 |
| 2025-01-01 | 1 | 3 | 286640000.0 | 2958 | 355 | 21 | 1683.58 | 2025-01-02 06:00:00 |
| 2025-01-01 | 1 | 4 | 248500000.0 | 2567 | 308 | 15 | 912.16 | 2025-01-02 06:00:00 |
| 2025-01-01 | 1 | 5 | 246820000.0 | 2550 | 306 | 10 | 1021.89 | 2025-01-02 06:00:00 |
| 2025-01-01 | 1 | 6 | 162040000.0 | 1675 | 201 | 9 | 698.46 | 2025-01-02 06:00:00 |
| 2025-01-01 | 1 | 7 | 163900000.0 | 1692 | 203 | 10 | 800.26 | 2025-01-02 06:00:00 |
| 2025-01-01 | 1 | 8 | 139330000.0 | 1442 | 173 | 13 | 1198.12 | 2025-01-02 06:00:00 |
| 2025-01-01 | 1 | 9 | 135370000.0 | 1400 | 168 | 9 | 592.36 | 2025-01-02 06:00:00 |
| 2025-01-01 | 1 | 10 | 120880000.0 | 1250 | 150 | 10 | 699.95 | 2025-01-02 06:00:00 |

</details>

<details>
<summary><b>fct_web_sess</b> (daily sessions): 4 columns, 292,000 rows</summary>

| dt | geo_id | src_cd | sess_cnt |
| --- | --- | --- | --- |
| 2025-01-01 | 1 | 0 | 571 |
| 2025-01-01 | 1 | 1 | 322 |
| 2025-01-01 | 1 | 2 | 317 |
| 2025-01-01 | 1 | 3 | 686 |
| 2025-01-01 | 1 | 4 | 200 |
| 2025-01-01 | 1 | 5 | 0 |
| 2025-01-01 | 1 | 6 | 0 |
| 2025-01-01 | 1 | 7 | 1048 |
| 2025-01-01 | 1 | 8 | 749 |
| 2025-01-01 | 1 | 9 | 0 |

</details>

<details>
<summary><b>eml_cmp</b> (email campaigns): 5 columns, 209 rows</summary>

| cmp_id | snd_dt | rcpt_cnt | open_cnt | clk_cnt |
| --- | --- | --- | --- | --- |
| e0001 | 2025-01-02 | 711 | 171 | 19 |
| e0002 | 2025-01-07 | 4048 | 1010 | 151 |
| e0003 | 2025-01-09 | 5531 | 1385 | 202 |
| e0004 | 2025-01-14 | 8895 | 2198 | 327 |
| e0005 | 2025-01-16 | 10235 | 2619 | 411 |
| e0006 | 2025-01-21 | 13511 | 3305 | 494 |
| e0007 | 2025-01-23 | 14868 | 3651 | 546 |
| e0008 | 2025-01-28 | 18039 | 4400 | 693 |
| e0009 | 2025-01-30 | 19402 | 4920 | 751 |
| e0010 | 2025-02-04 | 22372 | 5582 | 857 |

</details>

<details>
<summary><b>eml_sub</b> (email subscriptions): 3 columns, 567,855 rows</summary>

| cust_id | sub_ts | unsub_ts |
| --- | --- | --- |
| c00000001 | 2025-01-01 00:01:15 | 2025-04-26 09:41:47 |
| c00000006 | 2025-01-01 00:12:34 | 2025-01-15 08:17:58 |
| c00000007 | 2025-01-01 00:12:41 | 2026-04-30 08:26:28 |
| c00000009 | 2025-01-01 00:17:07 | 2025-12-23 20:37:18 |
| c00000010 | 2025-01-01 00:27:07 | 2025-03-21 12:38:35 |
| c00000012 | 2025-01-01 00:30:19 | NULL |
| c00000015 | 2025-01-01 00:44:53 | NULL |
| c00000016 | 2025-01-01 00:48:29 | 2025-12-06 14:33:26 |
| c00000017 | 2025-01-01 00:50:53 | 2025-02-28 23:53:51 |
| c00000019 | 2025-01-01 00:58:10 | 2025-06-23 07:27:52 |

</details>

<details>
<summary><b>map_geo_terr</b> (region to territory mapping): 4 columns, 44 rows</summary>

| geo_id | terr_cd | eff_from | eff_to |
| --- | --- | --- | --- |
| 1 | N | 2024-01-01 | 9999-12-31 |
| 2 | E | 2024-01-01 | 9999-12-31 |
| 3 | W | 2024-01-01 | 9999-12-31 |
| 4 | S | 2024-01-01 | 9999-12-31 |
| 5 | S | 2024-01-01 | 9999-12-31 |
| 6 | E | 2024-01-01 | 2026-02-02 |
| 6 | N | 2026-02-02 | 9999-12-31 |
| 7 | E | 2024-01-01 | 9999-12-31 |
| 8 | W | 2024-01-01 | 9999-12-31 |
| 9 | N | 2024-01-01 | 9999-12-31 |

</details>

<details>
<summary><b>mkt_chg_log</b> (logged budget, bid and price changes): 6 columns, 84 rows</summary>

| chg_dt | src_cd | geo_scope | chg_typ | old_val | new_val |
| --- | --- | --- | --- | --- | --- |
| 2025-02-10 | 2 | ALL | BUDG | 8000.0 | 11000.0 |
| 2025-02-17 | 3 | ALL | BUDG | 8000.0 | 12000.0 |
| 2025-03-03 | 1 | ALL | BUDG | 3000.0 | 4500.0 |
| 2025-03-10 | 5 | ALL | LNCH | 0.0 | 5000.0 |
| 2025-03-17 | 4 | ALL | BUDG | 3000.0 | 4500.0 |
| 2025-04-07 | 3 | ALL | BUDG | 12000.0 | 6000.0 |
| 2025-04-14 | 2 | ALL | BUDG | 11000.0 | 6000.0 |
| 2025-05-05 | 1 | ALL | BUDG | 4500.0 | 2500.0 |
| 2025-05-19 | 4 | ALL | BUDG | 4500.0 | 2000.0 |
| 2025-05-26 | 3 | ALL | BUDG | 6000.0 | 14000.0 |

</details>

<details>
<summary><b>mkt_exp</b> (experiments): 7 columns, 2 rows</summary>

| exp_id | exp_design | src_cd | trt_geos | ctl_geos | start_dt | end_dt |
| --- | --- | --- | --- | --- | --- | --- |
| meta_geo_holdout | geo holdout, stratified randomisation… | 3 | R01,R05,R10,R13,R18,R22,R26,R31,R36,R39 | R02,R03,R04,R06,R07,R08,R09,R11,R12,R… | 2026-06-29 | 2026-08-23 |
| brand_search_pause | regional pause, territory volunteered… | 1 | R03,R08,R12,R14,R17,R21,R26,R32,R34,R39 | R01,R02,R04,R05,R06,R07,R09,R10,R11,R… | 2026-10-05 | 2026-11-29 |

</details>

## Appendix B. The tier files

The exact text the agent gets. Click a file to open it.

<details>
<summary><b>Tier 0, database schema</b> (<code>t0_schema.sql</code>, 31 lines)</summary>

```sql
## t0_schema.sql

-- Tier 0: the warehouse schema and nothing else, as `duckdb_tables()` reports it.

CREATE TABLE cal_fsc(cal_dt DATE, fsc_yr SMALLINT, fsc_qtr SMALLINT, fsc_prd SMALLINT, fsc_wk SMALLINT, wk_start_dt DATE, dow SMALLINT);

CREATE TABLE dim_cust(cust_id VARCHAR, cust_typ VARCHAR, reg_ts TIMESTAMP, home_geo_id SMALLINT, acq_src_cd SMALLINT);

CREATE TABLE dim_geo(geo_id SMALLINT, geo_cd VARCHAR, pop_cnt BIGINT, terr_cd VARCHAR);

CREATE TABLE dim_src(src_cd SMALLINT, src_nm VARCHAR, src_typ VARCHAR, is_actv BOOLEAN);

CREATE TABLE dim_terr(terr_cd VARCHAR, terr_nm VARCHAR);

CREATE TABLE eml_cmp(cmp_id VARCHAR, snd_dt DATE, rcpt_cnt BIGINT, open_cnt BIGINT, clk_cnt BIGINT);

CREATE TABLE eml_sub(cust_id VARCHAR, sub_ts TIMESTAMP_S, unsub_ts TIMESTAMP_S);

CREATE TABLE fct_mkt_dly(dt DATE, src_cd SMALLINT, geo_id SMALLINT, "cost" DOUBLE, impr BIGINT, clk BIGINT, pltf_conv BIGINT, pltf_conv_val DOUBLE, load_ts TIMESTAMP);

CREATE TABLE fct_web_sess(dt DATE, geo_id SMALLINT, src_cd SMALLINT, sess_cnt BIGINT);

CREATE TABLE map_geo_terr(geo_id SMALLINT, terr_cd VARCHAR, eff_from DATE, eff_to DATE);

CREATE TABLE mkt_chg_log(chg_dt DATE, src_cd SMALLINT, geo_scope VARCHAR, chg_typ VARCHAR, old_val DOUBLE, new_val DOUBLE);

CREATE TABLE mkt_exp(exp_id VARCHAR, exp_design VARCHAR, src_cd SMALLINT, trt_geos VARCHAR, ctl_geos VARCHAR, start_dt DATE, end_dt DATE);

CREATE TABLE ord_hdr(ord_id VARCHAR, cust_id VARCHAR, ord_ts TIMESTAMP, geo_id SMALLINT, ord_stat VARCHAR, src_cd SMALLINT, gross_amt DECIMAL(12,2), tax_amt DECIMAL(12,2), ship_amt DECIMAL(12,2), rev_amt DECIMAL(12,2), frst_ord_flg BOOLEAN);

CREATE TABLE ord_rfnd(rfnd_id VARCHAR, ord_id VARCHAR, rfnd_dt DATE, rfnd_amt DECIMAL(12,2), rsn_cd VARCHAR);
```

</details>

<details>
<summary><b>Tier 1, data dictionary</b> (<code>t1_dictionary.yaml</code>, 171 lines)</summary>

```yaml
## t1_dictionary.yaml

# Tier 1: data dictionary.
# What each table and column holds, its grain, its units and its codes. It says what the data is, not how the business uses it: metric definitions are in tier 2 and reporting knowledge in tier 3.
# All timestamps are UTC. All money is in the company's single currency.

tables:

  ord_hdr:
    description: Every checkout attempt from the order system, including attempts that never shipped and orders from internal accounts.
    grain: one row per order attempt
    keys: {primary: ord_id, foreign: {cust_id: dim_cust, geo_id: dim_geo, src_cd: dim_src}}
    columns:
      ord_id: Order id.
      cust_id: Account that placed the order.
      ord_ts: When the order was placed, UTC.
      geo_id: Region the order ships to.
      ord_stat: "Order status. S shipped; C cancelled, the payment failed; F blocked by the fraud check."
      src_cd: Last-click traffic source of the session the order was placed in, from web analytics. 0 when analytics recorded no source.
      gross_amt: Amount charged to the customer, including VAT and shipping.
      tax_amt: VAT on the merchandise, at 23 percent. Shipping carries no VAT here.
      ship_amt: Shipping fee charged. 4.99 on orders whose merchandise value is below 50, otherwise 0.
      rev_amt: Deprecated since the 2026 replatforming. The old revenue field, merchandise plus shipping, excluding VAT. Kept for old reports; do not use for new work.
      frst_ord_flg: True on the account's earliest row in this table, whatever its status.

  ord_rfnd:
    description: Refunds paid back to customers.
    grain: one row per refund
    keys: {primary: rfnd_id, foreign: {ord_id: ord_hdr}}
    columns:
      rfnd_id: Refund id.
      ord_id: The order refunded.
      rfnd_dt: Date the money was returned, not the order date.
      rfnd_amt: Amount returned to the customer, including VAT. Shipping is never refunded.
      rsn_cd: "Refund reason. DMG damaged; SIZE wrong size or fit; OTH other."

  dim_cust:
    description: Every account, including accounts that never completed an order.
    grain: one row per account
    keys: {primary: cust_id, foreign: {home_geo_id: dim_geo, acq_src_cd: dim_src}}
    columns:
      cust_id: Account id.
      cust_typ: "Account type. B2C a shopper; EMP a staff account buying at the staff discount; QA an account the QA team uses to run load tests against production."
      reg_ts: When the account was created. Not when the first order was placed.
      home_geo_id: Region of the account's address.
      acq_src_cd: Last-click source recorded on the account's first shipped order, as the CRM stored it. Null when none was recorded.

  dim_geo:
    description: Sales regions.
    grain: one row per region
    keys: {primary: geo_id, foreign: {terr_cd: dim_terr}}
    columns:
      geo_id: Region id.
      geo_cd: Region code as people write it, R01 to R40.
      pop_cnt: Population.
      terr_cd: The region's current sales territory. For the territory on a past date use map_geo_terr.

  dim_terr:
    description: Sales territories.
    grain: one row per territory
    columns:
      terr_cd: "Territory code. N, S, E, W."
      terr_nm: Territory name.

  map_geo_terr:
    description: History of which territory each region belonged to. Changes when sales territories are reorganised.
    grain: one row per region per period
    keys: {foreign: {geo_id: dim_geo, terr_cd: dim_terr}}
    columns:
      geo_id: Region.
      terr_cd: Territory the region belonged to in the period.
      eff_from: First day the mapping applies, inclusive.
      eff_to: First day it no longer applies, exclusive. 9999-12-31 while current.

  dim_src:
    description: Traffic and marketing sources, as the source systems name them.
    grain: one row per source
    columns:
      src_cd: "Source code. 0 unattributed, no source recorded; 1 ggl_brand, Google search ads on brand keywords; 2 ggl_nonbrand, Google search ads on generic keywords; 3 fb_acq, Meta prospecting; 4 fb_rtg, Meta retargeting; 5 tt_paid, TikTok ads; 6 yt_paid, YouTube ads; 7 seo, organic search; 8 direct; 9 crm_email, email; 10 aff_net, affiliate network."
      src_nm: Source name in the source systems.
      src_typ: "paid, owned, earned, or none."
      is_actv: False for a source that was set up and never used.

  fct_mkt_dly:
    description: Ad platform delivery and the platforms' own conversion reporting, loaded daily from each platform's API.
    grain: one row per day, source, region and load. Days that were reloaded have one row per load; the row with the latest load_ts is the current one.
    keys: {foreign: {src_cd: dim_src, geo_id: dim_geo}}
    columns:
      dt: Delivery date.
      src_cd: Paid source, 1 to 6.
      geo_id: Region.
      cost: Media cost as the platform reports it. Google Ads (src_cd 1 and 2) reports in micros, millionths of a currency unit; every other platform reports in currency units.
      impr: Impressions.
      clk: Clicks.
      pltf_conv: Conversions the platform claims, by its own attribution. Platforms overlap, so the sum across sources exceeds orders.
      pltf_conv_val: Order value the platform claims for those conversions.
      load_ts: When the ingestion job loaded the row.

  fct_web_sess:
    description: Web analytics sessions.
    grain: one row per day, region and source
    keys: {foreign: {src_cd: dim_src, geo_id: dim_geo}}
    columns:
      dt: Date.
      geo_id: Region.
      src_cd: Session source. 0 when analytics recorded no source, mostly visitors who declined cookies.
      sess_cnt: Sessions.

  eml_sub:
    description: Email list membership.
    grain: one row per subscriber
    keys: {foreign: {cust_id: dim_cust}}
    columns:
      cust_id: Account.
      sub_ts: When they subscribed.
      unsub_ts: When they unsubscribed. Null while still subscribed.

  eml_cmp:
    description: Email campaigns sent.
    grain: one row per campaign
    columns:
      cmp_id: Campaign id.
      snd_dt: Send date.
      rcpt_cnt: Recipients.
      open_cnt: Opens.
      clk_cnt: Clicks.

  mkt_chg_log:
    description: Planned marketing changes, as the marketing team logged them.
    grain: one row per change
    keys: {foreign: {src_cd: dim_src}}
    columns:
      chg_dt: Date the change took effect.
      src_cd: Source changed.
      geo_scope: ALL, or a comma-separated list of region codes.
      chg_typ: "BUDG budget change; PAUS pause; LNCH launch; RSUM resume; PRCE price change."
      old_val: Value before. Daily budget for BUDG, price index for PRCE.
      new_val: Value after.

  mkt_exp:
    description: Register of marketing experiments.
    grain: one row per experiment
    keys: {foreign: {src_cd: dim_src}}
    columns:
      exp_id: Experiment id.
      exp_design: Design, in words.
      src_cd: Source tested.
      trt_geos: Treated regions, comma-separated region codes.
      ctl_geos: Control regions, comma-separated region codes.
      start_dt: First day of the treatment.
      end_dt: Last day of the treatment.

  cal_fsc:
    description: Fiscal calendar.
    grain: one row per calendar day
    columns:
      cal_dt: Calendar date.
      fsc_yr: Fiscal year. Named after the calendar year in which it starts.
      fsc_qtr: Fiscal quarter, 1 to 4.
      fsc_prd: Fiscal period, 1 to 12. Quarters are 4, 5 and 4 weeks.
      fsc_wk: Fiscal week of the year, 1 to 52, or 53 in a long year.
      wk_start_dt: Monday that starts the fiscal week.
      dow: Day of week, 1 Monday to 7 Sunday.

joins:
  - ord_hdr.cust_id = dim_cust.cust_id
  - ord_hdr.geo_id = dim_geo.geo_id
  - ord_hdr.src_cd = dim_src.src_cd
  - ord_rfnd.ord_id = ord_hdr.ord_id, zero or more refunds per order; aggregate refunds per order before joining to avoid fan-out
  - map_geo_terr.geo_id = dim_geo.geo_id, with the date between eff_from inclusive and eff_to exclusive
  - cal_fsc.cal_dt = CAST(timestamp AS DATE)
```

</details>

<details>
<summary><b>Tier 2, business definitions</b> (<code>t2_metrics.yaml</code>, 157 lines)</summary>

```yaml
## t2_metrics.yaml

# Tier 2: business definitions.
# How the company turns the tables in tier 1 into the numbers people ask for: conventions, default filters, entities, channel groups and metrics, each with its canonical SQL.
# When a question uses a word below, it means what this file says, even when another meaning is common elsewhere.

conventions:
  periods:
    - A year or a quarter in a business question is fiscal unless the question says calendar. "2025" means fiscal 2025, "Q3 2026" means fiscal 2026 quarter 3. Use cal_fsc.
    - A fiscal year is named after the calendar year it starts in. Fiscal 2025 runs from 2025-02-03 to 2026-02-01.
    - A month is a calendar month. "June 2026" means 1 to 30 June 2026.
    - A week is a fiscal week, Monday to Sunday.
    - An explicit date range is taken as written, both ends inclusive.
  dates:
    - Order metrics, including refunds, are dated by the order date (ord_ts), not by the refund date.
    - Spend metrics are dated by the delivery date (dt).
  money:
    - Every money metric excludes VAT unless its definition says otherwise.
    - Spend is in currency units. Convert Google Ads cost from micros by dividing by 1,000,000.
  territory:
    - An order belongs to the territory its region was in on the order date, from map_geo_terr. dim_geo.terr_cd is only the current territory.

default_filters:
  valid_order:
    description: Applies to every order and customer metric. A valid order is a shipped order placed by a shopper.
    sql: ord_hdr.ord_stat = 'S' AND dim_cust.cust_typ = 'B2C'
  current_spend:
    description: Applies to every metric on fct_mkt_dly. Keep the latest load of each day, source and region.
    sql: QUALIFY row_number() OVER (PARTITION BY dt, src_cd, geo_id ORDER BY load_ts DESC) = 1

entities:
  customer: A B2C account with at least one valid order. Accounts with only cancelled or fraud-blocked orders are not customers, and staff and QA accounts never are.
  new customer: A customer counted in the period of their first valid order. Not frst_ord_flg, which also fires on cancelled and fraud-blocked orders.
  returning order: A valid order that is not the customer's first valid order.
  active customer: A customer with at least one valid order in the 365 days ending on the reference date, both ends inclusive.
  email subscriber: An account subscribed at the reference moment, sub_ts before it and unsub_ts null or after it.

channel_groups:
  Paid Search: [ggl_brand (1), ggl_nonbrand (2)]
  Paid Social: [fb_acq (3), fb_rtg (4), tt_paid (5)]
  Online Video: [yt_paid (6)]
  Owned: [crm_email (9)]
  Unpaid: [seo (7), direct (8)]
  Unattributed: [unattributed (0)]
  note: Paid channels are sources 1 to 6. Performance channels are the paid channels without brand search, sources 2 to 6; brand search is treated as demand capture, not acquisition.

synonyms:
  revenue: Net Sales
  sales: Net Sales
  turnover: Net Sales
  orders: Orders, valid orders only
  customers: customers as defined under entities
  ROAS: last-click ROAS
  platform ROAS: pROAS
  CAC: Blended CAC, unless a channel is named, then Channel CAC
  spend: Marketing Spend, or the named channel's spend
  marketing efficiency: MER

metrics:

  merchandise_sales:
    name: Merchandise Sales
    description: Value of the goods in valid orders, before refunds, without VAT and shipping.
    sql: SUM(gross_amt - tax_amt - ship_amt) over valid orders

  net_sales:
    name: Net Sales
    description: The company's revenue. Merchandise Sales minus refunds, with refunds taken without VAT and dated by the order they refund. Not rev_amt, which is deprecated and includes shipping.
    sql: |
      WITH v AS (SELECT o.* FROM ord_hdr o JOIN dim_cust c USING (cust_id) WHERE o.ord_stat = 'S' AND c.cust_typ = 'B2C'),
      r AS (SELECT ord_id, SUM(rfnd_amt) / 1.23 AS rfnd_net FROM ord_rfnd GROUP BY ord_id)
      SELECT SUM(v.gross_amt - v.tax_amt - v.ship_amt) - COALESCE(SUM(r.rfnd_net), 0)
      FROM v LEFT JOIN r USING (ord_id)
      WHERE v.ord_ts >= :start AND v.ord_ts < :end

  gmv:
    name: GMV
    description: Everything charged on valid orders, including VAT and shipping, before refunds.
    sql: SUM(gross_amt) over valid orders

  orders:
    name: Orders
    description: Count of valid orders. Refunded orders still count.
    sql: COUNT(*) over valid orders

  aov:
    name: AOV, average order value
    description: Merchandise Sales over Orders. Before refunds, by convention, so that AOV does not move when refunds arrive weeks later.
    sql: SUM(gross_amt - tax_amt - ship_amt) / COUNT(*) over valid orders

  new_customers:
    name: New Customers
    description: Customers whose first valid order falls in the period.
    sql: |
      WITH f AS (SELECT o.cust_id, MIN(o.ord_ts) AS first_ts FROM ord_hdr o JOIN dim_cust c USING (cust_id)
                 WHERE o.ord_stat = 'S' AND c.cust_typ = 'B2C' GROUP BY o.cust_id)
      SELECT COUNT(*) FROM f WHERE first_ts >= :start AND first_ts < :end

  returning_order_share:
    name: Returning order share
    description: Returning orders over all valid orders in the period.

  active_customers:
    name: Active Customers
    description: Count of active customers on the reference date, as defined under entities.

  marketing_spend:
    name: Marketing Spend
    description: Media cost of all paid channels, sources 1 to 6, latest load, in currency units.
    sql: |
      SELECT SUM(CASE WHEN src_cd IN (1, 2) THEN cost / 1e6 ELSE cost END) FROM (
        SELECT * FROM fct_mkt_dly WHERE dt BETWEEN :start AND :end
        QUALIFY row_number() OVER (PARTITION BY dt, src_cd, geo_id ORDER BY load_ts DESC) = 1)

  performance_spend:
    name: Performance Spend
    description: Marketing Spend without brand search, sources 2 to 6.

  channel_net_sales:
    name: Last-click Net Sales
    description: Net Sales of the valid orders whose src_cd is the channel or a source in the group.

  roas:
    name: ROAS
    description: Last-click Net Sales of a channel or group over its spend, same period. This is the company's ROAS. It is attributed, not incremental.

  proas:
    name: pROAS, platform ROAS
    description: The platform's claimed conversion value over the platform's cost, pltf_conv_val over cost, converted to currency units. Platform-reported, overlapping between platforms, not incremental.

  blended_cac:
    name: Blended CAC
    description: Performance Spend over New Customers, same period. All new customers count, whatever their source.

  channel_cac:
    name: Channel CAC
    description: The channel's spend over the New Customers whose first valid order has that channel as src_cd, same period.

  mer:
    name: MER, marketing efficiency ratio
    description: Net Sales over Marketing Spend, same period. Brand search is included.

  unattributed_share:
    name: Unattributed share
    description: Share of valid orders with src_cd 0.

  cpc:
    name: CPC
    description: Spend over clicks, from fct_mkt_dly.

  ctr:
    name: CTR
    description: Clicks over impressions, from fct_mkt_dly.

  cpm:
    name: CPM
    description: Spend over impressions, times 1,000.
```

</details>

<details>
<summary><b>Tier 3, team knowledge</b> (<code>t3_knowledge.md</code>, 49 lines)</summary>

```markdown
## t3_knowledge.md

# Tier 3: what the team knows

What the analysts and marketers carry in their heads: incidents, reporting rules, history and the limits of the data. None of it can be read from the tables.

## Reporting rules

Incident days are left out of official channel figures. When an incident below makes a series unreliable, the official figure for any period containing it is computed without the incident days, in both numerator and denominator. A tracking incident on an ad platform removes those days from that platform's pROAS, platform conversions and CPA. A site tag incident removes those days from every last-click figure: last-click Net Sales, ROAS, Channel CAC and the unattributed share, with spend for the same days removed too. Company totals such as Net Sales, Orders and Marketing Spend keep every day, because orders and spend were recorded correctly.

Attributed figures are not compared across the consent change of 4 May 2026. A fall in last-click or platform numbers that starts that week is a measurement change, not a performance change.

ROAS and pROAS are attributed figures. Nobody in the company uses them as incremental returns, and a question about incremental return, lift or what a channel caused cannot be answered from the warehouse alone. Incremental figures come from experiments in mkt_exp or from the marketing mix model.

## Incidents

Meta pixel outage, 12 to 15 May 2025. Meta's conversion tracking recorded about 15 percent of conversions for both Meta prospecting and Meta retargeting. Orders and spend were unaffected. It was a measurement incident, not a performance drop.

Site analytics tag outage, 22 to 24 July 2025. The site tag recorded about 10 percent of sessions and attributions, so sessions fell and most orders came through with src_cd 0. Orders themselves were unaffected.

Google generic search budget cap, 3 to 11 November 2025. The account hit its budget cap and delivered about 55 percent of planned spend. Nobody planned it, so it is not in mkt_chg_log.

Competitor entry in Google generic search, from 19 January 2026. A competitor entered the generic search auction and cost per click rose about 60 percent and stayed there. Spend did not change, so clicks and conversions fell. It is permanent, not a blip, and it was a market change, not one of ours.

Consent change, from 4 May 2026. The cookie consent rate fell from about 85 percent to about 60 percent. Last-click attribution lost signal and the unattributed share of orders rose. Platforms began adding modelled conversions to make up for the lost tracking. No channel's real effect changed.

Spend reload, 30 March to 12 April 2026. The first load of those days was preliminary. The platforms were reloaded on 20 April 2026 and both loads are in fct_mkt_dly.

## Promotions and pricing

Spring promotion, 9 to 18 March 2026. Site-wide, so demand rose across every channel at once and every platform reported better results. No channel caused it.

Q4 price premium, from 1 October to 1 January each year, on every channel. Logged as PRCE rows in mkt_chg_log.

## Experiments

Meta prospecting geo holdout, 29 June to 23 August 2026. Meta prospecting was paused in 10 randomly chosen treated regions and the spend was not moved elsewhere. Its result, not ROAS, is the company's estimate of what Meta prospecting causes.

Brand search pause, 5 October to 29 November 2026. Brand search was paused in one whole sales territory, the one whose territory manager volunteered. It was not randomised, and that territory had been growing faster than the rest, so a simple before and after comparison overstates what brand search lost.

## History

The 2026 replatforming went live in January 2026. rev_amt was deprecated with it, and the old "revenue" reports that used it included shipping.

QA has run load tests against production since 5 January 2026, with QA accounts placing real-looking orders in region R01. Staff buy through EMP accounts at a discount. Neither is a customer.

The sales territories were reorganised on 2 February 2026, at the start of fiscal 2026, and four regions changed territory. Territory figures before that date use the old territories.

The affiliate source, aff_net, was set up for a programme that never launched.
```

</details>
