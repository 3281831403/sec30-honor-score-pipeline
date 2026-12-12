"""Run summary.

A handful of counters an operator copies into a ticket, the store counters and
the busiest bracket values.  The text form is the same document with sorted keys.
"""

from __future__ import annotations

from collections import Counter

import json


def _top_brackets(records):
    """The busiest bracket values, three at most, ties broken by bracket."""
    counts = Counter(row["bracket"] for row in records)
    return [bracket for bracket, _ in sorted(
        counts.items(), key=lambda item: (-item[1], item[0]))[:3]]


def build(state):
    """Collect the counters for a run."""
    stats = state["stats"]
    records = state["records"]
    return {
        "accepted": int(stats.get("accepted", 0)),
        "rejected": int(stats.get("rejected", 0)),
        "reject_reasons": dict(stats.get("reject_reasons", {})),
        "entries": len(records),
        "seasons": len(state["index"]["vocab"]),
        "lookups": int(stats.get("lookups", 0)),
        "shown": int(stats.get("shown", 0)),
        "warm_hits": int(state["cache"].hits),
        "warm_misses": int(state["cache"].misses),
        "top_brackets": _top_brackets(records),
        "version": "1",
    }


def render(report):
    """Render a summary as text."""
    return json.dumps(report, indent=1, sort_keys=True)
