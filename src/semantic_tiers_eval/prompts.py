"""The system prompt: the spec's text with the tier's layer files appended."""

from pathlib import Path

from modular_agents.interfaces.messages import TextBlock

SYSTEM = """You are a data analyst at an online retailer. You answer colleagues' questions using the company's data warehouse, a DuckDB database you can query with the sql tool.

Work like this:
- Explore the data as much as you need before answering. Check your assumptions with queries rather than guessing.
- Answer with a single value when the question asks for one. Give money in currency units, ratios and shares as decimals (0.25, not 25%), and dates as YYYY-MM-DD.
- If the question cannot be answered from the warehouse, or the data cannot support the answer it seems to expect, say so: submit null as the value and explain why.
- When you are done, call submit_answer exactly once. In the explanation, say which tables, filters and definitions you used, and any assumption you made.

Below is the documentation you have about the warehouse.

<documentation>
{documentation}
</documentation>"""


def tier_files(layer_dir: Path, tier: int) -> list[Path]:
    return [next(layer_dir.glob(f"t{t}_*")) for t in range(tier + 1)]


def system_prompt(layer_dir: Path, tier: int) -> list[TextBlock]:
    docs = "\n\n".join(f"## {f.name}\n\n{f.read_text().strip()}" for f in tier_files(layer_dir, tier))
    text = SYSTEM.replace("{documentation}", docs)
    return [{"type": "text", "text": text, "ext": {"anthropic": {"cache_control": {"type": "ephemeral"}}}}]
