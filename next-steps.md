# Next steps

What remains after the batch runs and `results/report.md`, in the order worth doing. The rubric questions are graded, the report's cost section explains the caching threshold, and the report defines what it means by a semantic layer: the knowledge, delivered as documentation in the prompt.

## 1. Visuals

- Hero chart: accuracy by tier with 95% intervals, next to cost per correct answer. The two lines crossing (accuracy from 23% to 87%, cost per correct answer from $0.083 to $0.012) tell the whole story in one image.
- Trap by tier heatmap: one row per trap, one column per tier, showing which tier fixes what: micros at tier 1, staff and cancelled orders at tier 2, the pixel outage at tier 3. This is the most convincing figure. `by_trap` in `results/results.json` already holds the data.
- "Same question, four tiers" cards: the question, the answer at each tier and the one line of documentation that fixed it. Three examples carry the argument better than any statistic:
  - June orders: 146,404 at tier 1, 136,993 at tier 2.
  - `q05` Google spend: 306,311,820,000 at tier 0, 306,311.82 from tier 1.
  - `t01` Meta ROAS: 2.41 at tiers 0 to 2, 2.62 at tier 3.

  This is the most attention-catching format and it works as a LinkedIn carousel.
- Optional explorer page: choose a question and a tier to see the agent's queries and answer, built from the logs. Impressive, but the most work for the least extra insight.

## 2. Follow-up experiments

1. A current model. The runs used `claude-haiku-4-5`, and the first reader question is likely "what about a stronger or newer model?". A Sonnet or current Haiku at tiers 0 and 3 only is cheap and answers whether a smarter model needs less documentation.
2. A semantic layer tool against tier 3. The semantic agent in composite-agents (`da --agent semantic`, built on boring-semantic-layer) answers through a semantic layer, never SQL. Comparing "SQL plus full documentation" with "semantic layer tool, no SQL" on the same questions answers the question the report leaves open: whether the delivery matters, not only the knowledge.
3. A length control. Tier 1 padded with irrelevant text up to tier 3's length separates the effect of content from prompt length, which the report lists as a limitation.
4. Behaviour fixes as a separate condition. The agent never declines a question, and sometimes answers in chat instead of calling `submit_answer`. A fix belongs in its own condition, kept apart from the tier experiment so it does not muddy it.

## 3. Packaging

- The `## Results` section of `README.md` describes the export but states no result. The headline numbers and the hero chart belong there, since the repo is what people land on.
- Publish the report as a page, and write a short post that leads with the June orders example.

## Order

The heatmap and hero chart, then the stronger-model run, then the semantic layer tool comparison.
