# semantic-tiers-eval

The command line is `ste`, run from the repo root with `uv run ste`. It loads `.env` itself. `results/summary.md` covers every command, under Reproduction.

`uv run ste ask` and `uv run ste batch` call the Anthropic API and cost money, so do not run them without the user asking. `questions`, `summary` and the tests are free.

The logs in `logs/` are the experiment's results: never edit or delete them.

Never show `data/questions.yaml` answers or `data/answer_key.json` values in the agent's prompt or tools.

Run the tests with `uv run pytest`.
