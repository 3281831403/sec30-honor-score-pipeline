"""season postings over accepted records.

A question names one season, so every record is filed under the season it
names.  Each bucket is ordered so a reader may stop as soon as the floor is
crossed or the take is filled.

The payload is one JSON document: rows are positional arrays and the season
table is the only map, which keeps the bytes close to the data.  It carries no
clock and no run identity, so the same batch always writes the same bytes.
"""

from __future__ import annotations

import json

from . import Budget

_MAGIC = 'HB1'
_FIELDS = ('id', 'day', 'season', 'player', 'bracket', 'kills', 'assists', 'honor',)
_DAY_BASE = 20260101


def bucket_of(row):
    """The season one record belongs to."""
    return row['season']


def rank_key(row):
    """Ordering key of one record: the standing first, then the tie breakers."""
    return (-row['honor'], row['day'], row['id'])


def build(records, budget=None):
    """File every record under its season; one unit per record and per
    filing."""
    budget = budget if budget is not None else Budget()
    postings = {}
    for row in records:
        budget.spend(1)
        bucket = bucket_of(row)
        budget.spend(1)
        postings.setdefault(bucket, []).append(row)
    by_id = {row["id"]: row for row in records}
    for bucket_rows in postings.values():
        bucket_rows.sort(key=rank_key)
    return {
        "records": list(records),
        "records_by_id": by_id,
        "postings": postings,
        "vocab": sorted(postings),
    }


def _row_out(row, seasons):
    """Compact positional form of one record."""
    return [
        row["day"] - _DAY_BASE,
        seasons.index(row["season"]),
        row["player"][1:],
        row["bracket"],
        row["kills"],
        row["assists"],
        row["honor"],
    ]


def serialize(index):
    """Write the index out as bytes; deterministic for a fixed input."""
    seasons = list(index["vocab"])
    payload = {
        "m": _MAGIC,
        "s": seasons,
        "r": [_row_out(row, seasons) for row in index["records"]],
        "p": [[row["id"] for row in index["postings"][bucket]] for bucket in seasons],
    }
    return json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")


def deserialize(data):
    """Rebuild an index from :func:`serialize` output."""
    payload = json.loads(data.decode("utf-8"))
    if payload.get("m") != _MAGIC:
        raise ValueError("unknown index payload")
    seasons = list(payload["s"])
    records = []
    for position, row in enumerate(payload["r"]):
        day_off, season_idx, player, bracket, kills, assists, honor = row
        records.append({
            "id": position,
            "day": day_off + _DAY_BASE,
            "season": seasons[season_idx],
            "player": "P" + player,
            "bracket": bracket,
            "kills": kills,
            "assists": assists,
            "honor": honor,
        })
    postings = {}
    for season, row_ids in zip(seasons, payload["p"]):
        postings[season] = [records[rid] for rid in row_ids]
    return {
        "records": records,
        "records_by_id": {row["id"]: row for row in records},
        "postings": postings,
        "vocab": sorted(postings),
    }
