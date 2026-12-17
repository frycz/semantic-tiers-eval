# Semantic Tiers Evaluation

**[Read the full summary](results/summary.md)**: the data, the traps, the questions, the agent, the evaluation and all the results.

![The experiment, tier by tier](results/charts/tiers-animation.webp)

<small style="color: gray">*Graph 1: Each tier defuses more traps until the answer is correct.*</small>

## The experiment

**How much does a semantic layer help an AI agent that answers business questions by writing raw SQL against a data warehouse, and which kind of knowledge in that layer helps with which kind of question?**

One agent (Claude Haiku 4.5) answers 36 business questions about a synthetic retail warehouse by writing SQL. The warehouse has the traps a real one has, such as staff and cancelled orders in the order table, or Google cost in micros.

Only one thing changes between runs: how much documentation is in the agent's system prompt. Each tier adds to the ones below it:

![The four tiers of the semantic layer](results/charts/semantic-layers.webp)

<small style="color: gray">*Graph 2: The four cumulative tiers of the semantic layer.*</small>

- **Tier 0, database schema**: the table definitions and nothing else.
- **Tier 1, data dictionary**: what each table and column holds, units, codes and joins.
- **Tier 2, business definitions**: default filters, fiscal periods and metrics with their SQL.
- **Tier 3, team knowledge**: incidents, reporting rules and history.

Every question ran 3 times at every tier: 432 runs, about $10 in API usage.

## The results

Correct answers on the 29 automatically graded questions, and the cost of each correct answer:

| Tier | Documentation | Correct answers | Cost per correct answer |
|:---:|:---:|:---:|:---:|
| 0 | Database schema | 23% | $0.083 |
| 1 | + Data dictionary | 25% | $0.102 |
| 2 | + Business definitions | 74% | $0.012 |
| 3 | + Team knowledge | **87%** | **$0.012** |

What they show:

- **Business definitions help the most** (+48 points). They turn descriptions of columns into rules the agent applies.
- **A data dictionary alone barely helps** (+2 points, within noise).
- **Team knowledge adds another 14 points**, half of them from the two reporting-rule questions, which the agent got right only with it. No table records this knowledge.
- **More documentation makes a correct answer cheaper**, through higher accuracy, fewer queries and prompt caching.
- **Wrong answers are confident.** On these 29 questions the agent never declined to answer, and nearly every mistake was a wrong number submitted as if it were right.

This is one model on one synthetic warehouse, and the same author wrote the traps, the documentation, the questions and the answer key. The results show whether the agent applies documented rules, not how much a typical company's documentation would help. The [limitations](results/summary.md#8-limitations) are in the summary.

## Quick start

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```sh
uv sync
uv run ste fetch-data          # the warehouse, about 100 MB
uv run ste summary             # the graded results, free, no API key needed
```

Asking the agent questions calls the Anthropic API and costs money:

```sh
cp .env.example .env           # then set ANTHROPIC_API_KEY
uv run ste ask q05 --tier 1    # one question at one tier, with the full trace
```

All commands, including how to run the whole experiment again, are under [Reproduction](results/summary.md#11-reproduction).

## More

- [Summary](results/summary.md): the whole experiment from start to end.
- [Data](data/README.md): the warehouse, the questions and the answer key.
- [Agent spec](docs/agent-with-semantic.md): how the agent is built.

## License

- Code, in `src/`, `scripts/` and `tests/`: [MIT](LICENSE).
- Everything else, including the data, the warehouse download, the logs, the results, the charts and the texts: [CC BY 4.0](LICENSE-CC-BY-4.0).
