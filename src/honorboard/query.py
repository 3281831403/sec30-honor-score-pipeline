"""Question checking and answer assembly.

A question names one season, a floor on the standing and a take.
The check is strict: exactly the three keys, a season shaped like the ones
on the wire, a floor inside the scale and a take inside the documented window.
A refused question is not a request and moves nothing.

Assembly walks the season bucket, already ordered, and stops at the first
record past the floor or once the take is filled.
"""

from __future__ import annotations

import re

from . import Budget

TAKE_MAX = 26
BOUND_MAX = 3000

_BUCKET = re.compile('^S\\d{2}$')


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def check(spec):
    """Return ``(ok, reason)`` for a question."""
    if not isinstance(spec, dict):
        return False, "bad_shape"
    if set(spec) != {'season', 'min_honor', "want"}:
        return False, "bad_fields"
    season = spec['season']
    if not isinstance(season, str) or not _BUCKET.match(season):
        return False, "bad_season"
    bound = spec['min_honor']
    if not _is_int(bound) or not 0 <= bound <= BOUND_MAX:
        return False, "bad_bound"
    want = spec["want"]
    if not _is_int(want) or not 1 <= want <= TAKE_MAX:
        return False, "bad_take"
    return True, ""


def hit_of(row):
    """The copy of a record a caller receives."""
    return {"id": row["id"], "day": row["day"], "season": row["season"],
            "player": row["player"], "bracket": row["bracket"],
            "kills": row["kills"], "assists": row["assists"],
            "honor": row["honor"]}


def run(index, cache, spec, budget=None):
    """Assemble the answer for an already checked question."""
    budget = budget if budget is not None else Budget()
    key = (spec['season'], spec['min_honor'], spec["want"])
    cached = cache.fetch(key)
    if cached is not None:
        return cached
    budget.spend(1)
    hits = []
    for row in index["postings"].get(spec['season'], ()):
        if row['honor'] < spec['min_honor']:
            break
        hits.append(hit_of(row))
        if len(hits) >= spec["want"]:
            break
    budget.spend(len(hits))
    cache.store(key, hits)
    return hits
