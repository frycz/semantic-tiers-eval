# data

The warehouse, the semantic layer in four tiers, the questions and the answer key. They belong together: the answer key was computed by running each question's reference SQL on this exact warehouse build.

- `warehouse.duckdb`: the warehouse, about 100 MB, so not in git. `uv run ste fetch-data` downloads it from the repo's `data-v1` release and checks it against `warehouse.sha256`. `ask` and `batch` refuse to run on any other build.
- `layer/`: the semantic layer, one file per tier. The tiers are cumulative: an agent at tier 2 gets tiers 0, 1 and 2.
- `questions.yaml`: the questions, each with its reference SQL, the tier it needs, the traps it hits, a plausible wrong answer and, for rubric questions, what a correct answer must and must not say.
- `answer_key.json`: the reference answers with their tolerances.

There is no `q21`. It asked which channel group had the highest ROAS and what it was: two answers, where the agent submits a single value. In a pilot the agent put only the ROAS in the value and the group in its explanation, so automatic grading marked right answers wrong, and the question was dropped. The other ids keep their numbers.

The agent under test sees only the question text, the warehouse and the layer tiers of its condition, never `questions.yaml` or `answer_key.json`.

## Where it comes from

The warehouse is generated from a simulated online retailer: one world of customers, orders, refunds, marketing spend and sessions, stored the way a real company's warehouse holds it. It was built in a separate project, and this folder is a frozen snapshot of one build. The generator is not part of this repo, so the warehouse cannot be rebuilt here, only downloaded.

The world is clean by design, and the warehouse adds the traps a real warehouse has, chosen so that the schema alone does not reveal the right answer. Under the documented definitions, the warehouse reconciles with the clean world to the cent: valid orders, first orders, spend and sessions.

Reference answers assume data to 31 December 2026. Dates used in the questions come from the fiscal calendar in `cal_fsc`: FY2025 runs 2025-02-03 to 2026-02-01, and FY2026 runs 2026-02-02 to 2027-01-31.
