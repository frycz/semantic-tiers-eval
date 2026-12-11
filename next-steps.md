# Next steps

What remains after the batch runs and `results/report.md`, in the order worth doing.

## 1. Finish before anything else

- Grade the rubric questions. `results/rubric_grades.yaml` still has 69 `null` grades and the report's rubric section is a placeholder. These questions test explanations and refusals, which is the most interesting part of what tier 3 adds. Until they are graded, the headline covers only the questions with a number answer.
- Check the cost explanation. The report says the documentation "sits in the cached part of the prompt". But tier 1 costs more per run than tier 0 ($0.026 against $0.019) while using fewer tool calls (4.6 against 6.2). That fits a prompt too short to be cached: Haiku 4.5 probably caches only prompts of at least about 4,096 tokens, and tiers 0 and 1 (1.7 KB and 9.6 KB) may fall under that. The cache-read tokens per tier in `logs/experiments.jsonl` settle it without API calls. If tiers 0 and 1 were never cached, the cost section needs rewording, and the finding becomes a practical point of its own.
- Reconsider the title. The report measures documentation in the prompt, not a semantic layer in the dbt or Cube sense, where the agent queries defined metrics. Data readers are likely to raise this. Either rename the report, for example "What documentation gives a SQL agent", or address the distinction in the intro.

## 2. Visuals

- Hero chart: accuracy by tier with 95% intervals, next to cost per correct answer. The two lines crossing (accuracy from 23% to 87%, cost per correct answer from $0.083 to $0.012) tell the whole story in one image.
- Trap by tier heatmap: one row per trap, one column per tier, showing which tier fixes what: micros at tier 1, staff and cancelled orders at tier 2, the pixel outage at tier 3. This is the most convincing figure. `by_trap` in `results/results.json` already holds the data.
- "Same question, four tiers" cards: the question, the answer at each tier and the one line of documentation that fixed it. Three examples carry the argument better than any statistic:
  - June orders: 146,404 at tier 1, 136,993 at tier 2.
  - `q05` Google spend: 306,311,820,000 at tier 0, 306,311.82 from tier 1.
  - `t01` Meta ROAS: 2.41 at tiers 0 to 2, 2.62 at tier 3.

  This is the most attention-catching format and it works as a LinkedIn carousel.
- Optional explorer page: choose a question and a tier to see the agent's queries and answer, built from the logs. Impressive, but the most work for the least extra insight.

## 3. Follow-up experiments

1. A current model. The runs used `claude-haiku-4-5`, and the first reader question is likely "what about a stronger or newer model?". A Sonnet or current Haiku at tiers 0 and 3 only is cheap and answers whether a smarter model needs less documentation.
2. A real semantic layer against tier 3. The semantic agent in composite-agents (`da --agent semantic`, built on boring-semantic-layer) answers through a semantic layer, never SQL. Comparing "SQL plus full documentation" with "semantic layer tool, no SQL" on the same questions is the natural sequel, and it matches the current title.
3. A length control. Tier 1 padded with irrelevant text up to tier 3's length separates the effect of content from prompt length, which the report lists as a limitation.
4. Behaviour fixes as a separate condition. The agent never declines a question, and sometimes answers in chat instead of calling `submit_answer`. A fix belongs in its own condition, kept apart from the tier experiment so it does not muddy it.

## 4. Packaging

- The `## Results` section of `README.md` describes the export but states no result. The headline numbers and the hero chart belong there, since the repo is what people land on.
- Publish the report as a page, and write a short post that leads with the June orders example.

## Order

Rubric grading, then the cache check, then the heatmap and hero chart, then the stronger-model run.
