"""AnswerLoop: a StandardLoop that ends on submit_answer and enforces the tool-call limit.

state.data["end"] records how the run ended: submitted, no_submit, tool_limit, max_tokens, refusal, or the raw reason."""

from modular_agents.composites.loop.loop import StandardLoop
from modular_agents.composites.tools.tool_helpers import text_output
from modular_agents.interfaces.loop import RunContext, RunOutcome
from modular_agents.interfaces.messages import ToolCallBlock, ToolResultBlock
from modular_agents.interfaces.state import RunState
from modular_agents.interfaces.tools import ToolContext

MAX_TOOL_CALLS = 20


class AnswerLoop(StandardLoop):
    def __init__(self, max_tool_calls: int = MAX_TOOL_CALLS):
        self.max_tool_calls = max_tool_calls

    async def call_tool(self, call: ToolCallBlock, tool_ctx: ToolContext, ctx: RunContext) -> ToolResultBlock:
        data = tool_ctx.state.data
        data["tool_calls"] = data.get("tool_calls", 0) + 1
        refusal = ("the answer was already submitted" if "answer" in data
                   else "tool call limit reached" if data["tool_calls"] > self.max_tool_calls else None)
        if refusal:
            out = text_output(refusal, is_error=True)
            return {"type": "tool_result", "call_id": call["id"], "content": out.content, "is_error": True}
        return await super().call_tool(call, tool_ctx, ctx)

    async def step(self, state: RunState, ctx: RunContext) -> RunOutcome | None:
        outcome = await super().step(state, ctx)
        if outcome is None and "answer" in state.data:
            state.data["end"] = "submitted"
            return RunOutcome("end_turn", self._final_message(state), state)
        if outcome is None and state.data.get("tool_calls", 0) >= self.max_tool_calls:
            state.data["end"] = "tool_limit"
            return RunOutcome("budget_exhausted", self._final_message(state), state)
        if outcome is not None:
            state.data.setdefault("end", "submitted" if "answer" in state.data
                                  else {"end_turn": "no_submit", "budget_exhausted": "tool_limit"}.get(outcome.reason, outcome.reason))
        return outcome
