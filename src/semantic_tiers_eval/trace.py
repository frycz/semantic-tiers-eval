"""TraceBus: prints the run as it happens, one block per model call, with its tokens and cost."""

import json
import os
import sys

from modular_agents.interfaces.events import Decision, EventBus, InterceptableEvent, LoopEvent

COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
CODES = {"bold": "1", "dim": "2", "red": "31", "green": "32", "yellow": "33", "blue": "34", "magenta": "35", "cyan": "36"}


def paint(text: str, *styles: str) -> str:
    """Wraps text in ANSI styles, or returns it unchanged when stdout is not a terminal or NO_COLOR is set."""
    return f"\033[{';'.join(CODES[s] for s in styles)}m{text}\033[0m" if COLOR and styles else text


def section(title: str) -> str:
    return paint(f"── {title} ──", "bold", "blue")


class TraceBus(EventBus):
    def __init__(self):
        self.calls = 0
        self.cost_usd = 0.0
        self.text: list[str] = []
        self.thinking: list[str] = []

    def emit(self, e: LoopEvent) -> None:
        match e["type"]:
            case "delta":
                d = e["delta"]
                if d["type"] == "text_delta":
                    self.text.append(d["text"])
                elif d["type"] == "thinking_delta":
                    self.thinking.append(d["text"])
            case "response":
                self.calls += 1
                u = e["usage"]
                self.cost_usd += u["cost_usd"]
                stats = paint(
                    f"{e['stop_reason']} · in {u['input_tokens']} · cache read {u.get('cache_read_tokens', 0)}"
                    f" · cache write {u.get('cache_write_tokens', 0)} · out {u['output_tokens']} · {u['elapsed_ms'] / 1000:.1f}s", "dim")
                cost = paint(f"${u['cost_usd']:.4f}", "cyan") + paint(f" (total ${self.cost_usd:.4f})", "dim")
                print(f"\n{section(f'model call {self.calls}')} {stats} · {cost}", flush=True)
                if thinking := "".join(self.thinking).strip():
                    print(f"{paint('[thinking]', 'magenta')} {paint(thinking, 'dim')}")
                if text := "".join(self.text).strip():
                    print(f"{paint('[model]', 'bold', 'green')} {text}")
                self.text, self.thinking = [], []
            case "tool_call":
                body = e["input"].get("query") or json.dumps(e["input"])
                print(f"\n{paint(f'[{e['name']}]', 'bold', 'yellow')} {paint(body.strip(), 'yellow')}", flush=True)
            case "tool_result":
                text = "".join(b.get("text", "") for b in e["content"])
                print(paint(f"[error] {text}", "red") if e["is_error"] else paint(text, "dim"), flush=True)

    async def intercept(self, e: InterceptableEvent) -> Decision:
        return "allow"
