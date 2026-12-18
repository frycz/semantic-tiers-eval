# Does a semantic layer help AI agents write SQL?

I have been experimenting with data agents a lot recently. Semantic layers are necessary for the agents to work, that's for sure. What I was more interested in is how different knowledge tiers influence data agent accuracy. Instead of guessing, I ran a small experiment where I asked an agent questions while providing access to one or more layers of knowledge: database schema, data dictionary, business definitions and team knowledge. Does a semantic layer help AI agents write SQL?

In this experiment, yes, and the type of documentation mattered. An AI agent (Claude Haiku 4.5) answered business questions by writing SQL against a retail warehouse. With the database schema alone, 23% of its answers were correct. Accuracy barely moved with a data dictionary (25%), jumped to 74% once business definitions were added, and reached 87% with team knowledge. The experiment consisted of 432 runs. Its main limitation was that the warehouse was synthetic and that the traps, the documentation, the questions and the answer key shared one author (me :)). The results therefore showed whether an agent applied documented rules, not how much the documentation of a typical company would help.

The code, data and logs are in the [semantic-tiers-eval repository](https://github.com/frycz/semantic-tiers-eval). The [full summary](https://github.com/frycz/semantic-tiers-eval/blob/main/results/summary.md) covers the method and all results.

## One question, two answers

One of the questions was: "How many orders did we get in June 2026?"

- With the schema, the agent answered 146,404 in all 3 runs.
- With the data dictionary added, it answered 146,404 in all 3 runs.
- With the business definitions added, it answered 136,993 in all 3 runs.
- With the team knowledge added, it answered 136,993 in all 3 runs.

The correct answer was 136,993. The order table stored every checkout attempt, including cancelled orders, orders blocked by the fraud check, and orders placed by staff and QA accounts. This query counted all of them and returned 146,404:

```sql
SELECT count(*) FROM ord_hdr
WHERE ord_ts >= TIMESTAMP '2026-06-01' AND ord_ts < TIMESTAMP '2026-07-01'
```

This one counted only shipped orders placed by shoppers and returned 136,993:

```sql
SELECT count(*) FROM ord_hdr o JOIN dim_cust c USING (cust_id)
WHERE o.ord_stat = 'S' AND c.cust_typ = 'B2C'
  AND o.ord_ts >= TIMESTAMP '2026-06-01' AND o.ord_ts < TIMESTAMP '2026-07-01'
```

Both queries were valid SQL and both returned a plausible number. The wrong result was about 7% too high, and nothing in the output signalled an error.

## Experiment setup

In this experiment, "semantic layer" wasn't a tool but the knowledge needed to query the warehouse correctly: what each table and column contained, how the business calculated its metrics, and what the team knew about past events that affected the numbers, such as tracking outages. The knowledge was delivered as text in the agent's system prompt.

The documentation was split into four cumulative tiers. Each tier included the ones before it:

- **Tier 0, database schema:** the `CREATE TABLE` statements and nothing else.
- **Tier 1, data dictionary:** the content of each table and column, units, code values and joins.
- **Tier 2, business definitions:** default filters, fiscal periods, channel groups, and metrics, some of them with SQL.
- **Tier 3, team knowledge:** incidents, reporting rules, promotions, experiments and history.

![Diagram of the four cumulative tiers of documentation: database schema, data dictionary, business definitions and team knowledge](results/charts/semantic-layers.webp)

The warehouse was a DuckDB database with 14 tables that described one simulated online retailer. It contained traps modelled on real warehouses. For example, Google Ads cost was stored in micros while other platforms used currency units, some days of spend were loaded twice, and a deprecated revenue column was still present.

The agent had two tools: one ran read-only SQL, the other submitted the final answer. The model, the tools, the instructions and the limits were identical at every tier. Only the documentation changed.

The test set had 36 questions, each run 3 times at every tier:

- 29 questions had a single number or date as the answer and were graded automatically against reference queries.
- 7 questions required an explanation, such as the cause of a sudden drop in conversions, and were graded against a written rubric.

The accuracy figures below refer to the 29 automatically graded questions, unless stated otherwise.

## How much did each tier of documentation add?

![Two charts by documentation tier. Correct answers on questions with a number answer: 23%, 25%, 74% and 87% at tiers 0 to 3. Cost per correct answer: $0.083, $0.102, $0.012 and $0.012](results/charts/accuracy_cost.png)

Accuracy, with the 95% interval in brackets:

- **Schema:** 23% (9% to 39%).
- **Data dictionary added:** 25% (11% to 41%), a gain of 2 points.
- **Business definitions added:** 74% (60% to 86%), a gain of 48 points.
- **Team knowledge added:** 87% (77% to 95%), a gain of 14 points.

Gains were calculated from unrounded values. The intervals were wide because the test set was small.

## Does a data dictionary improve text-to-SQL accuracy?

In this experiment, a data dictionary alone barely improved accuracy. The gain was 2 points, with an interval of -3 to +10, so it was not distinguishable from zero.

The dictionary did fix errors about what a column held. One question asked for Google generic search spend in October 2025. With the schema alone, the agent reported 306,311,820,000 in 2 of 3 runs, because the column stored micros. With the dictionary, it reported the correct 306,311.82 in every run.

Most questions also depended on how the business calculated metrics, and the dictionary did not explain how. In the June orders example, it explained that status `C` meant cancelled and that account type `QA` meant a test account. It did not say that such orders had to be excluded, and the agent did not exclude them.

## What did business definitions change?

Business definitions brought the largest gain. The relevant entry for the June orders question was one default filter:

```yaml
valid_order:
  description: Applies to every order and customer metric. A valid order is a shipped order placed by a shopper.
  sql: ord_hdr.ord_stat = 'S' AND dim_cust.cust_typ = 'B2C'
```

The dictionary described the two columns. The definition turned that description into a rule, and the agent applied it.

The same pattern appeared with duplicated spend data. The dictionary stated that reloaded days had one row per load and that the latest load was current. The agent still did not answer the affected question correctly until tier 2 stated the deduplication as a default filter.

## What did team knowledge add?

Some facts were not recorded in any table. One example was a tracking outage from 12 to 15 May 2025, combined with a reporting rule that excluded incident days from official channel figures. The platform-reported return on ad spend of one channel in May 2025 was 2.41 at tiers 0 to 2 and the correct 2.62 at tier 3.

Two questions were written to depend on this reporting rule. The agent answered both correctly in every run at tier 3 and in no run at lower tiers. These two questions accounted for half of the gain from tier 2 to tier 3.

Team knowledge also made the difference on the 7 explanation questions. Correct runs were 3, 3, 1 and 13 of 21 at tiers 0 to 3. At tier 3, a further 6 runs gave a correct explanation in chat but never submitted it, so they counted as wrong.

## Where did the agent still fail?

### Correct definition, incorrect SQL

One question asked for the customer acquisition cost (CAC) of Google generic search in Q2 2026. It was answered incorrectly in all 12 runs, including the 6 runs with the business definitions in the prompt.

The definition divided channel spend by the number of new customers whose first valid order came from that channel. The agent restated this definition correctly in its explanations. In 4 of the 6 runs at tiers 2 and 3, however, the SQL applied the steps in the wrong order. In simplified form:

```sql
-- Submitted logic: the first order within the channel
SELECT cust_id, min(ord_ts) FROM valid_orders
WHERE src_cd = 2
GROUP BY cust_id

-- Defined logic: the first order overall, kept only if it came from the channel
SELECT cust_id, ord_ts FROM valid_orders
QUALIFY row_number() OVER (PARTITION BY cust_id ORDER BY ord_ts) = 1 AND src_cd = 2
```

The submitted logic counted customers who had already bought through another channel as new. This inflated the number of new customers and lowered the CAC. Three of these runs submitted 58.92, while the correct value was 99.37.

An explanation that quoted the right definition was therefore not evidence that the query implemented it.

### Missing last day

The most common error at tiers 2 and 3 was a dropped final day. For a year that ended on 1 February 2026, the agent wrote `ord_ts < '2026-02-01'`, which excluded that day. This error explained 14 of the 31 confidently wrong answers at these tiers. The results were close to correct, such as 17.57 instead of 17.52, which made the error hard to notice.

### No declined answers

The system prompt instructed the agent to submit an empty value when the data could not support an answer. On the 29 automatically graded questions, it never did so, even at the lower tiers, where the required definitions were missing. Nearly every wrong answer was a specific number submitted as if it were correct.

## Does more documentation cost more?

Overall, no. The cost per correct answer rose slightly from $0.083 at tier 0 to $0.102 at tier 1, then fell to $0.012 at tiers 2 and 3. Three factors explain the drop:

- **Higher accuracy:** fewer runs were spent on wrong answers.
- **Fewer queries:** the mean number of tool calls per run fell from 6.2 at tier 0 to 3.5 at tier 3.
- **Prompt caching:** the prompts at tiers 0 and 1 were too short to be cached by this model, so every call paid the full input price.

Priced as if they had been cached, tiers 0 and 1 would have cost about $0.050 and $0.037 per correct answer, still at least three times the cost at tiers 2 and 3. The whole experiment cost about $10.

## Limitations

- **One author.** The traps, the documentation, the questions and the answer key were designed together, and some tier 2 definitions contained SQL close to the reference queries.
- **One model.** All runs used Claude Haiku 4.5. A stronger model may need less documentation or use it better.
- **One synthetic warehouse.** The traps were chosen so that the schema did not reveal them. Real warehouses have other traps and documentation of uneven quality.
- **Small test set.** 29 automatically graded questions with 3 runs each produced wide intervals.
- **Cumulative tiers.** Tier 3 was never tested without tier 2, and the prompt length grew together with the content.
- **Model-based grading.** The explanation questions were graded by Claude against a written rubric, without a second grader. The rubric of one question is disputed, as described in the summary.

## Conclusions

Within these limits, the experiment supported four conclusions:

- Descriptions of columns were not enough. Accuracy rose when the documentation stated rules: which rows to exclude, which periods to use and how to calculate each metric.
- Knowledge that didn't exist in any table, such as incidents and reporting rules, changed official figures and had to be written down for the agent to use it.
- Documentation did not prevent errors in SQL logic or in date boundaries. These require separate checks.
- Wrong answers looked the same as correct ones, so a confident answer was not a sign of a correct one.

The main open questions are whether a stronger model needs less documentation, and whether the results hold for questions written independently of the documentation. I hope to answer both in the next experiments.

All 432 graded runs, including every query, are logged in the [repository](https://github.com/frycz/semantic-tiers-eval). Have a look there for more details.
