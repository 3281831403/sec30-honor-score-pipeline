"""Intake for 荣誉分赛季入账.

One line carries 6 facts between the documented separators::

    20260620#S02#P0123#3#40#80

The numeric columns are plain decimals; a negative amount keeps its sign and the
day column is at most 8 digits.  One column is printed the way the caller spelled
it and is folded to upper on the way in.

A tap forwards a clipped line now and then when the buffer wraps, so a line is
taken whole or refused under the code of the first rule it broke.
"""

from __future__ import annotations

import re

from . import Budget

_SEASON = re.compile('^S\\d{2}$')
_PLAYER = re.compile('^P\\d{4}$', re.I)

# The season calendar the wire format is defined over.
DAY_MIN = 20260101
DAY_MAX = 20261231


def score_of(row):
    """Standing of one record; it is the number its season bucket is ranked
    by, and every question names a floor on it.
    """
    return 12 * row['kills'] + 5 * row['assists'] + 40 * (row['bracket'] - 1)


def parse(lines, budget=None):
    """Split raw lines into records; returns ``(records, reasons)``."""
    budget = budget if budget is not None else Budget()
    records = []
    reasons = {}

    def refuse(code):
        reasons[code] = reasons.get(code, 0) + 1

    for line in lines:
        budget.spend(1)
        parts = line.strip().split("#")
        if len(parts) != 6:
            refuse("bad_fields")
            continue
        day, season, player, bracket, kills, assists = parts
        if not day.isdigit() or len(day) > 8:
            refuse("bad_day")
            continue
        day = int(day)
        if not DAY_MIN <= day <= DAY_MAX:
            refuse("bad_day")
            continue
        if not _SEASON.match(season):
            refuse("bad_season")
            continue
        if not _PLAYER.match(player):
            refuse("bad_player")
            continue
        player = player.upper()
        if not bracket.isdigit():
            refuse("bad_bracket")
            continue
        bracket = int(bracket)
        if not 1 <= bracket <= 5:
            refuse("bad_bracket")
            continue
        if not kills.isdigit():
            refuse("bad_kills")
            continue
        kills = int(kills)
        if not 0 <= kills <= 120:
            refuse("bad_kills")
            continue
        if not assists.isdigit():
            refuse("bad_assists")
            continue
        assists = int(assists)
        if not 0 <= assists <= 200:
            refuse("bad_assists")
            continue
        row = {"id": len(records), 'day': day, 'season': season, 'player': player,
               'bracket': bracket, 'kills': kills, 'assists': assists}
        row['honor'] = score_of(row)
        budget.spend(1)
        records.append(row)
    return records, reasons
