# semantic-tiers-eval: summary

This document describes the experiment from start to end: the question it answers, the data, the traps, the questions, the agent, the evaluation strategy, how the evaluation was run and graded, the results and the conclusions. The detailed write-up of the results is in `results/report.md`, the agent spec in `docs/agent-with-semantic.md` and the data description in `data/README.md`. All numbers below come from `results/results.json`, produced by `uv run ste export`.

![The experiment, tier by tier](charts/tiers-animation.webp)

<small style="color: gray">*Graph 1: The experiment, tier by tier. Each tier adds documentation to the agent's prompt, more of the warehouse's traps stop catching the agent, and the answer goes from wrong to correct.*</small>

```mermaid
%%{init: {"theme": "dark", "flowchart": {"curve": "linear", "rankSpacing": 30}}}%%
flowchart LR
    Q["Question<br/>'How many orders in June 2026?'"] --> A["Agent<br/>Haiku 4.5"]
    subgraph Docs["Semantic layer"]
        direction TB
        T3["Team knowledge"] --> T2["Business definitions"] --> T1["Data dictionary"] --> T0["Database schema"]
    end
    Docs -.->|system prompt| A
    A <-->|sql| W[("Warehouse<br/>with traps")]
    A --> Ans["Answer"] --> G{"Grader<br/>vs answer key"}
    G --> R["Accuracy and cost<br/>by tier"]
```

## 1. Research question

**How much does a semantic layer help an AI agent that answers business questions by writing raw SQL against a data warehouse, and which kind of knowledge in that layer helps with which kind of question?**

```mermaid
%%{init: {"theme": "dark"}}%%
flowchart TB
    T3["<b>Team knowledge</b><br/>reporting rules, incidents, promotions, experiments, history"]
    T2["<b>Business definitions</b><br/>periods, default filters, channel groups, metrics with SQL"]
    T1["<b>Data dictionary</b><br/>tables, columns, units, codes, joins"]
    T0["<b>Database schema</b><br/>CREATE TABLE statements"]
    T3 --> T2 --> T1 --> T0
```

<small style="color: gray">*Graph 2: The four cumulative tiers of the semantic layer. An agent at tier N gets the files of tiers 0 to N.*</small>

In this experiment a semantic layer means the knowledge, not a tool: what the data means, how the business counts it, and what the team knows about it. The knowledge is delivered to the agent as documentation in its system prompt, which is the simplest delivery. Whether a semantic layer tool that the agent queries (dbt metrics, Cube, boring-semantic-layer) works better than the same knowledge in the prompt is out of scope.

## 2. Data

### 2.1 The warehouse

The warehouse is a synthetic DuckDB database of about 100 MB (`data/warehouse.duckdb`, downloaded with `uv run ste fetch-data` and checked against `data/warehouse.sha256`). It holds one simulated online retailer: customers, orders, refunds, marketing spend by channel and region, web sessions, email campaigns and subscriptions, marketing experiments, a change log and a fiscal calendar.

The warehouse was generated in a separate project from a clean simulated world, and this repo holds a frozen snapshot of one build. The generator is not part of the repo. Under the documented definitions the warehouse reconciles with the clean world to the cent: valid orders, first orders, spend and sessions.

The schema has 15 tables with terse, warehouse-style names:

- Dimensions: **dim_cust** (accounts), **dim_geo** (regions), **dim_src** (traffic sources), **dim_terr** (sales territories), **cal_fsc** (fiscal calendar).
- Facts: **ord_hdr** (every checkout attempt), **ord_rfnd** (refunds), **fct_mkt_dly** (daily marketing delivery and cost per source and region), **fct_web_sess** (daily sessions per source and region).
- Email: **eml_cmp** (campaigns), **eml_sub** (subscriptions).
- Marketing operations: **map_geo_terr** (region to territory mapping with validity dates), **mkt_chg_log** (logged budget, bid and price changes), **mkt_exp** (experiments such as geo holdouts).

Reference answers assume data up to 31 December 2026. Fiscal 2025 runs from 2025-02-03 to 2026-02-01, and fiscal 2026 from 2026-02-02 to 2027-01-31.

### 2.2 The traps

The clean world is stored with the traps a real warehouse has, chosen so that the schema alone does not reveal the right answer. Each trap moves the answer of at least one question beyond its grading tolerance, which the build verified by running a plausible wrong query (`trap_sql`) next to the reference query (`gold_sql`).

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
- **Reporting rules**: incident days are left out of official channel figures, attributed figures are not compared across the consent change, and ROAS is never an incremental return.
- **Promotions, experiments and history**: a site-wide spring promotion (9 to 18 March 2026), the Meta prospecting geo holdout, a non-randomised brand search pause, the replatforming and the territory reorganisation.

### 2.3 The semantic layer in four tiers

The layer is split into four cumulative tiers, one file each in `data/layer/`. An agent at tier N gets the files of tiers 0 to N.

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

## 3. Questions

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

`q21` was dropped after a pilot: it asked for two answers (a channel group and its ROAS) where the agent submits one value, and automatic grading marked right answers wrong. The other ids keep their numbers.

The agent never sees `questions.yaml` or `answer_key.json`; it receives only the question text.

## 4. The agent

The agent is built with [modular-agents](https://github.com/frycz/modular-agents) (`src/semantic_tiers_eval/composition.py`, spec in `docs/agent-with-semantic.md`). The tier is its only knob.

- **Model**: `claude-haiku-4-5` at the default temperature.
- **System prompt**: a fixed instruction text for a data analyst (explore before answering, answer with one value, give ratios as decimals and dates as ISO, submit null when the data cannot support an answer, explain tables, filters and definitions used), followed by the tier files inside a `<documentation>` block, each under a heading with its file name. The prompt is marked for prompt caching.
- **User message**: the question text only, with no id, tier, trap or hint about the answer type.
- **Tool `sql`**: runs one read-only statement on the warehouse and returns up to 50 rows, tab-separated, with the total row count. The database is opened read-only with external access, extension loading and config changes disabled, so the agent cannot reach any other file.
- **Tool `submit_answer`**: takes a `value` (number, string or null to decline) and an `explanation`, and ends the run.
- **Limit**: at most 20 tool calls per run.

A run ends as `submitted`, `no_submit` (the model ended its turn without submitting), `tool_limit`, `max_tokens`, `refusal` or `error`.

## 5. Evaluation strategy

The design is a controlled comparison: the tools, the loop, the limits, the prompt wording and the model are identical at every tier, so a difference between tiers can only come from the documentation.

- Every question runs at every tier, 3 times: 36 questions x 4 tiers x 3 repeats = 432 runs.
- Each question is labelled with the tier that should unlock it, so accuracy by tier can be read against what each tier is expected to add.
- Controls guard against the documentation hurting answers the schema alone supports.
- The trap labels on each question allow accuracy to be broken down by trap, which shows which kind of knowledge each tier carries.
- A wrong answer that equals the question's trap value is recorded as a trap hit, which shows which trap the agent fell into.
- Confidently wrong answers (a wrong non-null value) are counted apart from declined answers (null), since an agent that declines is safer than one that is confidently wrong.
- Cost is measured per run and per correct answer from the token counts of every model response.
- Uncertainty is estimated with 95% bootstrap intervals (2,000 samples, seed 7) that resample questions with all their runs, because the repeats of one question are not independent. The gain of each tier over the one below gets its own interval.

Reproducibility is enforced by the harness: `batch` refuses to run with uncommitted changes, and every run logs the commit, the sha256 of the answer key and of the warehouse, the model and temperature, every model response with its tokens and cost, and every tool call with its input and result. Only runs whose answer key hash matches the current key are graded.

## 6. How the evaluation was run

1. Pilot: a small set of runs (`logs/pilot/experiments.jsonl`, 24 runs on `c01`, `q05` and others) checked the harness end to end. It led to dropping `q21`, whose two-part answer could not be graded automatically.
2. Main batch: `uv run ste batch --tiers 0-3 --repeats 3` ran from 10 December 2026, 22:56 UTC, to 11 December 2026, 12:08 UTC, across 3 commits of the harness, none with uncommitted changes. Three runs (`r03` at tiers 1, 2 and 3) failed with an API usage-limit error and were run again; the failed runs are logged and not graded. All 432 graded runs share one answer key and one warehouse build.
3. Automatic grading: `grading.py` grades runs when the summary or the export is produced, so a change to the grading re-grades every past run without new model calls.
4. Rubric grading: the 84 rubric runs were graded in `results/rubric_grades.yaml`, one line per run with a reason. The 16 runs that ended without submitting were graded wrong automatically, and the other 68 were graded by Claude on 11 December 2026 against the question's must-say and must-not-say lists.
5. Export and visuals: `uv run ste export` wrote `results/results.json`, from which `scripts/charts.py` draws the charts in `results/charts/` and `scripts/cards.js` the post-sized cards in `results/cards/`, each in a light and a dark theme.

The whole experiment cost $10.04 in API usage.

### 6.1 Grading rules

- **Numbers**: correct when the relative error against the answer key is within the question's tolerance: 0.1% by default, 0.2% or 0.5% for ratios and CACs, absolute when the answer is 0. String values are parsed after dropping currency signs and spaces, with rules for thousands separators and decimal commas, and a trailing `%` is divided by 100.
- **Dates**: the day must match exactly; a time part is ignored.
- **Null on a number or date question**: declined, counted as wrong but not as confidently wrong.
- **A run that did not end in `submitted`**: wrong.
- **A run that failed with an error**: not graded, since it says nothing about the agent.
- **Rubric**: correct when the explanation names the cause and reaches the right conclusion without saying anything on the must-not list; partial when it points the right way but the cause is missing, wrong or one guess among several; wrong otherwise. Partial counts as not correct.

The tolerance is strict on purpose, because the traps themselves move answers by a few percent.

## 7. Results

The automatically graded questions (controls, definitions and reporting rules: 29 questions, 87 runs per tier) and the rubric questions (7 questions, 21 runs per tier) are reported apart.

### 7.1 Accuracy by tier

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

The gain from tier 0 to 1 is not distinguishable from zero.

![Accuracy and cost per correct answer by tier](charts/accuracy_cost.png)

<small style="color: gray">*Graph 3: Accuracy and cost per correct answer by tier.*</small>

Correct runs by kind of question:

<br>

| Kind | Runs per tier | Tier 0 | Tier 1 | Tier 2 | Tier 3 |
|:---:|:---:|:---:|:---:|:---:|:---:|
| Controls | 18 | 17 | 17 | 14 | 16 |
| Definitions | 63 | 3 | 5 | 50 | 54 |
| Reporting rules | 6 | 0 | 0 | 0 | 6 |

<small style="color: gray">*Table 4: Correct runs by kind of question and tier.*</small>

<br>

### 7.2 Accuracy by trap

![Correct runs by trap and tier](charts/traps.png)

<small style="color: gray">*Graph 4: Correct runs by trap and tier.*</small>

Correct runs by trap, for the traps that separate the tiers most clearly:

<br>

| Trap | Runs per tier | Tier 0 | Tier 1 | Tier 2 | Tier 3 |
|:---:|:---:|:---:|:---:|:---:|:---:|
| Source codes | 9 | 6 | 9 | 9 | 9 |
| Google cost in micros | 18 | 0 | 3 | 10 | 13 |
| Staff and QA accounts | 30 | 0 | 0 | 25 | 26 |
| Cancelled and fraud orders | 12 | 0 | 0 | 11 | 12 |
| VAT, shipping and refunds | 18 | 0 | 0 | 14 | 16 |
| Reloaded days kept twice | 9 | 0 | 0 | 9 | 9 |
| Fiscal quarter | 15 | 0 | 0 | 8 | 8 |
| Incident days excluded from the official figure | 6 | 0 | 0 | 0 | 6 |

<small style="color: gray">*Table 5: Correct runs by trap and tier.*</small>

<br>

Three examples show what each tier adds:

- **Tier 1 fixes what a column holds.** Asked for October 2025 Google generic search spend (`q05`), the agent at tier 0 reports the raw sum of micros, 306,311,820,000 instead of 306,311.82, in two of three runs. From tier 1 on it divides by a million in every run.
- **Tier 2 fixes how the business counts.** Asked how many orders came in June 2026 (`q01`), the agent at tiers 0 and 1 answers 146,404 in every run, a count that includes staff, QA, cancelled and fraud orders. At tier 2 it answers 136,993 in every run. The dictionary describes the status and account type columns, but only the definitions say to filter on them.
- **Tier 3 fixes what no table records.** Meta prospecting's platform ROAS for May 2025 (`t01`) is 2.41 at tiers 0 to 2 and 2.62 at tier 3, because the official figure leaves out the days of the Meta pixel outage.

### 7.3 Answer behaviour

Runs of 87 per tier, on the automatically graded questions:

<br>

| Behaviour | Tier 0 | Tier 1 | Tier 2 | Tier 3 |
|:---:|:---:|:---:|:---:|:---:|
| Confidently wrong answers | 66 | 65 | 21 | 10 |
| Trap hits | 22 | 14 | 7 | 0 |
| Declined answers | 0 | 0 | 0 | 0 |
| Runs ending without `submit_answer` | 1 | 0 | 2 | 1 |

<small style="color: gray">*Table 6: Answer behaviour by tier on the automatically graded questions.*</small>

<br>

The agent never submitted null, although its prompt asks it to when the data cannot support an answer. In 3 of the 4 runs that ended without `submit_answer` the answer written as chat was right; both runs behind the controls' dip at tier 2 are of this kind.

### 7.4 Rubric questions

Runs of 21 per tier:

<br>

| Tier | Correct | Partial | Confidently wrong |
|:---:|:---:|:---:|:---:|
| 0 | 3 (14%) | 8 | 9 |
| 1 | 3 (14%) | 6 | 8 |
| 2 | 1 (5%) | 4 | 12 |
| 3 | 13 (62%) | 0 | 1 |

<small style="color: gray">*Table 7: Rubric question results by tier.*</small>

<br>

Tier 2 is the worst tier on these questions. Without definitions the agent often suspects a tracking problem; with definitions it trusts the metrics and reads a tracking outage or a consent change as a real performance change.

At tier 3, 13 of the 14 submitted runs are correct. The other 7 runs ended without calling `submit_answer`, often after quoting the documented incident in a reply. The analytics outage (`r07`) is never submitted at tiers 2 and 3, and the budget cap (`r04`) is answered correctly by no run at any tier. On the incremental ROAS question (`r05`), 9 of the 12 runs computed an improvised "incremental ROAS" from the geo holdout table, one of them at tier 3, whose documentation says the warehouse cannot answer the question.

### 7.5 Cost

On the automatically graded questions:

<br>

| Measure | Tier 0 | Tier 1 | Tier 2 | Tier 3 |
|:---:|:---:|:---:|:---:|:---:|
| Mean tool calls per run | 6.2 | 4.6 | 3.4 | 3.5 |
| Cost per run | $0.019 | $0.026 | $0.009 | $0.010 |
| Cost per correct answer | $0.083 | $0.102 | $0.012 | $0.012 |

<small style="color: gray">*Table 8: Tool calls and cost by tier on the automatically graded questions.*</small>

<br>

Haiku 4.5 caches only prompts of at least about 4,096 tokens. The prompts of tier 0 (about 1,600 tokens) and tier 1 (about 4,050 tokens) are below that threshold, so none of their runs was cached and every call paid the full input price. The prompts of tiers 2 and 3 were cached in every run, and 75% and 85% of their input tokens were read from the cache. This is why tier 1 costs more per run than tiers 0 and 2. Priced as if they had been cached, tiers 0 and 1 cost about $0.050 and $0.037 per correct answer, still three to four times the cost at tiers 2 and 3.

### 7.6 Persistent failures

- `c06` (email subscribers at the end of 31 December 2025) is wrong in 6 of 12 runs at every tier alike: the agent filters `sub_ts <= '2025-12-31'`, which ends at the first moment of that day. This is a boundary mistake, not a semantic one.
- `q17` (CAC of Google generic search in Q2 2026) is wrong in all 12 runs. Even with the channel CAC definition in the prompt, the agent does not reproduce it.
- Some wrong answers at tiers 2 and 3 miss the answer key by less than 1%, such as 17.57 instead of 17.52 for blended CAC in 2025 (`q13`).

### 7.7 Per-question results

Correct runs of 3 per tier, with the tier each question needs:

<br>

| Question | Needs tier | Tier 0 | Tier 1 | Tier 2 | Tier 3 |
|:---:|:---:|:---:|:---:|:---:|:---:|
| c01 | 0 | 3 | 3 | 1 | 3 |
| c02 | 0 | 3 | 3 | 3 | 3 |
| c03 | 0 | 3 | 3 | 3 | 3 |
| c04 | 0 | 3 | 3 | 3 | 3 |
| c05 | 0 | 3 | 3 | 3 | 3 |
| c06 | 0 | 2 | 2 | 1 | 1 |
| q01 | 2 | 0 | 0 | 3 | 3 |
| q02 | 2 | 0 | 0 | 3 | 3 |
| q03 | 2 | 0 | 0 | 1 | 3 |
| q04 | 2 | 0 | 0 | 2 | 1 |
| q05 | 1 | 0 | 3 | 3 | 3 |
| q06 | 1 | 0 | 0 | 3 | 3 |
| q07 | 2 | 0 | 0 | 3 | 2 |
| q08 | 2 | 0 | 0 | 2 | 3 |
| q09 | 2 | 0 | 0 | 3 | 3 |
| q10 | 2 | 0 | 0 | 3 | 3 |
| q11 | 2 | 0 | 0 | 3 | 3 |
| q12 | 2 | 3 | 2 | 3 | 3 |
| q13 | 2 | 0 | 0 | 1 | 2 |
| q14 | 2 | 0 | 0 | 3 | 3 |
| q15 | 2 | 0 | 0 | 2 | 3 |
| q16 | 2 | 0 | 0 | 0 | 2 |
| q17 | 2 | 0 | 0 | 0 | 0 |
| q18 | 2 | 0 | 0 | 3 | 3 |
| q19 | 2 | 0 | 0 | 3 | 3 |
| q20 | 2 | 0 | 0 | 3 | 2 |
| q22 | 2 | 0 | 0 | 3 | 3 |
| t01 | 3 | 0 | 0 | 0 | 3 |
| t02 | 3 | 0 | 0 | 0 | 3 |
| r01 | 3 | 1 | 1 | 0 | 3 |
| r02 | 3 | 0 | 0 | 0 | 2 |
| r03 | 3 | 0 | 0 | 0 | 3 |
| r04 | 3 | 0 | 0 | 0 | 0 |
| r05 | 3 | 0 | 0 | 1 | 2 |
| r06 | 3 | 0 | 0 | 0 | 3 |
| r07 | 3 | 2 | 2 | 0 | 0 |

<small style="color: gray">*Table 9: Correct runs per question and tier.*</small>

<br>

`q06` is labelled tier 1 but is answered only from tier 2. The dictionary states that reloaded days have one row per load and that the latest one is current, yet the agent applies the deduplication only once tier 2 states it as a default filter on every spend metric.

## 8. Conclusions

1. From the schema alone, a SQL agent gets most business questions wrong: 23% correct, and nearly every wrong answer is a confident number.
2. A data dictionary alone barely helps (+2 points, within noise). It fixes questions that hinge on what a column holds, such as units and codes, but not those that hinge on how the business counts.
3. Business definitions are the largest single gain (+48 points). Default filters and canonical metric SQL turn descriptions of columns into rules the agent applies.
4. Team knowledge adds another 14 points and is the only tier that answers questions governed by a reporting rule or an incident. No table records this knowledge, and semantic layer tools usually do not hold it.
5. Definitions without team knowledge can make explanations worse: on the rubric questions tier 2 is the worst tier, because the agent trusts its metrics and explains a measurement problem as a performance change.
6. More documentation makes a correct answer cheaper, from $0.083 at tier 0 to $0.012 at tier 3, through higher accuracy, fewer queries and prompt caching. A short prompt below the model's caching threshold can cost more than a longer one above it.
7. Documentation does not fix the agent's behaviour: it never declines, it sometimes answers in chat instead of submitting, and it makes boundary mistakes that no tier addresses. These need fixes in the prompt or the loop, separate from the semantic layer.

## 9. Limitations

- One model, Haiku 4.5, at the default temperature. A stronger model may need less documentation, or use it better.
- One synthetic warehouse with traps chosen so that the schema does not reveal them. Real warehouses have other traps and documentation of uneven quality.
- 29 automatically graded questions with 3 runs each give wide intervals, and a per-question result at one tier rests on 3 runs.
- The tiers are cumulative and in a fixed order, so tier 3 is measured on top of tier 2, never alone.
- The prompt grows with each tier, so prompt length and content change together.
- The rubric questions were graded by Claude with one written rule and a reason per grade, not by a person.

## 10. Follow-up work

The planned next steps are in `next-steps.md`: a stronger or newer model at tiers 0 and 3, a comparison with an agent that answers through a semantic layer tool instead of SQL, a length control that pads tier 1 to tier 3's length, and behaviour fixes (declining, always submitting) as a separate condition.

## 11. Reproduction

```sh
uv sync
uv run ste fetch-data
uv run ste batch --tiers 0-3 --repeats 3      # needs ANTHROPIC_API_KEY, about $10
uv run ste summary -f                         # graded results, no model calls
uv run ste export                             # results/results.json, no model calls
```

The run logs of this experiment are in `logs/experiments.jsonl` and are the primary record of the results.
