"""Investigator: after an alert, lists the facts. Fixed text, no language model."""

from __future__ import annotations

from twin.agents.base import Agent, Offer, register
from twin.ledger import Ledger

LOOKBACK_DAYS = 28
ROUTINE = {"washed"}


@register("investigator", "fixed text")
class Investigator(Agent):
    title = "Investigator"
    role = "Lists the facts behind an alert. It proposes nothing and changes nothing."
    decides = "Nothing. A person reads the facts and decides."
    equations = (
        "Miss = measured Cs - predicted Cs, with its sign.\n"
        "Lists the misses of the recent weeks and their average.\n"
        "Lists the events of the last 28 days, with day and stage, leaving out routine ones."
    )
    inputs = {"miss": {"type": "number", "default": 0.03}}

    def report(self, day: int, client: str, ledger: Ledger, recent_weeks: list[dict]) -> str:
        lines = [f"Alert for client {client} on day {day}."]
        misses = [w["measured"] - w["predicted"] for w in recent_weeks]
        if misses:
            lines.append("Misses by week (measured - predicted, t/t):")
            lines += [
                f"  week {w['week']}: {m:+.3f}" for w, m in zip(recent_weeks, misses)
            ]
            lines.append(f"Average miss over {len(misses)} weeks: {sum(misses) / len(misses):+.3f}")
        else:
            lines.append("No weekly results yet.")
        events = [
            e
            for e in ledger.events
            if day - LOOKBACK_DAYS <= e["day"] <= day and e["kind"] not in ROUTINE
        ]
        if events:
            lines.append(f"Events in the last {LOOKBACK_DAYS} days:")
            lines += [
                f"  day {e['day']}, stage {e['stage']}: {e['text']}" for e in events
            ]
        else:
            lines.append(f"No unusual events in the last {LOOKBACK_DAYS} days.")
        return "\n".join(lines)

    def offer(self, day: int, availability: dict[str, float]) -> list[Offer]:
        return []

    def try_once(self, miss: float = 0.03) -> dict:
        ledger = Ledger()
        ledger.event(10, "washing", "outage", "Daoui washing stopped for two days")
        weeks = [
            {"week": i + 1, "predicted": 3.1, "measured": 3.1 + miss * (i >= 2)}
            for i in range(4)
        ]
        text = self.report(28, "A", ledger, weeks)
        return {
            "summary": text.splitlines()[0],
            "table": [{"line": line} for line in text.splitlines()],
            "balance_ok": True,
        }
