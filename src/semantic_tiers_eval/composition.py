"""The warehouse analyst: the whole composition in one place. The tier is the only knob."""

from pathlib import Path

from semantic_tiers_eval.loop import AnswerLoop
from semantic_tiers_eval.prompts import system_prompt
from semantic_tiers_eval.tools import SqlTool, SubmitAnswerTool
from modular_agents.composites.agent.composed_agent import ComposedAgent
from modular_agents.composites.budget.tree_budget import TreeBudget
from modular_agents.composites.tools.static_toolset import StaticToolSet
from modular_agents.interfaces.events import EventBus
from modular_agents.interfaces.harness import Harness
from modular_agents.interfaces.model import Model
from modular_agents.interfaces.state import InitialState
from modular_agents.interfaces.store import RunStore


def build_warehouse_analyst(db_path: Path, layer_dir: Path, tier: int, model: Model,
                            events: EventBus | None = None, store: RunStore | None = None) -> ComposedAgent:
    tools = StaticToolSet([SqlTool(db_path), SubmitAnswerTool()])
    harness = Harness(AnswerLoop(), TreeBudget({"steps": 30}), tools, events=events, store=store)  # steps: backstop only
    return ComposedAgent(model, harness, InitialState(system=system_prompt(layer_dir, tier)))
