"""Print the current value of every counted target next to its threshold.

Run from the repository root::

    python tools/bench.py

The batch is generated here, so the numbers move only when the implementation
moves.  Every line is one target: current value, comparison, threshold, verdict.
The last line repeats the readings in machine readable form.
"""

from __future__ import annotations

import gc
import json
import random
import re
import sys
import tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from honorboard import Budget, index, pipeline  # noqa: E402

NAME = "sec30-honor-score-pipeline"
CORPUS = 300
BAD = 14
QUERIES = 26
CAPACITY = 8

LARGE_CORPUS = 3000
LARGE_BAD = 140
LARGE_QUERIES = 260

ACC_MIN = 0.95
QOPS_MAX = 136
QOPS_ONE_MAX = 73
WARM_RATIO_MAX = 0.05
BYTES_MAX = 13826
BUILD_MAX = 1517
LARGE_QOPS_MAX = 1837
LARGE_MEM_MAX = 1678165
ACCEPTED = 286
LARGE_ACCEPTED = 2860

CAPACITIES = (0, 2, 4, 6)

SEASONS = ('S01', 'S02', 'S03', 'S04', 'S05')
PLAYERS = ('P0109', 'P0123', 'P0138', 'P0149', 'P0206', 'P0214', 'P0227', 'P0239')

BUCKETS = SEASONS  # the buckets a question may name
BOUNDS = (0, 700, 1400, 2100)
TAKE_MAX = 26

BAD_LINES = [
    'nothing here',
    '20260620#S02#P0123#3#40#80#extra',
    '2026041#S02#P0123#3#40#80',
    '20261340#S02#P0123#3#40#80',
    '20260620#S2#P0123#3#40#80',
    '20260620#T02#P0123#3#40#80',
    '20260620#S02#P123#3#40#80',
    '20260620#S02#P0123Z#3#40#80',
    '20260620#S02#P0123#0#40#80',
    '20260620#S02#P0123#6#40#80',
    '20260620#S02#P0123#3#-1#80',
    '20260620#S02#P0123#3#121#80',
    '20260620#S02#P0123#3#40#2x0',
    '20260620#S02#P0123#3#40#201',
]

MALFORMED = BAD_LINES * 2

FIELDS = ('id', 'day', 'season', 'player', 'bracket', 'kills', 'assists', 'honor',)

EXPECTED_FIELDS = {
    'accepted',
    'rejected',
    'reject_reasons',
    'entries',
    'seasons',
    'lookups',
    'shown',
    'warm_hits',
    'warm_misses',
    'top_brackets',
    'version',
}

CODES = ('bad_fields', 'bad_day', 'bad_season', 'bad_player', 'bad_bracket', 'bad_kills', 'bad_assists')

BUCKET_KEY = 'season'
BOUND_KEY = 'min_honor'
BOUND_FIELD = 'honor'
SCORE = 'honor'
BUCKET_PLURAL = 'seasons'
TOP_KEY = 'top_brackets'
ROLLUP = 'bracket'

def make_lines(seed, n):
    """Deterministic batch of well formed 荣誉分赛季入账 records."""
    rng = random.Random(seed)

    def vary(text):
        return text.lower() if rng.random() < 0.10 else text

    out = []
    for _ in range(n):
        out.append("%s#%s#%s#%s#%s#%s" % (str(20260101 + rng.randint(0, 699)), rng.choice(SEASONS), vary(rng.choice(PLAYERS)), str(rng.randint(1, 5)), str(rng.randint(0, 120)), str(rng.randint(0, 200))))
    return out


def bad_lines():
    """Broken lines spread over the seven refusal codes."""
    return list(BAD_LINES)


def batch_with_rejects(seed, total, broken):
    """A batch of ``total`` lines that carries ``broken`` broken ones."""
    good = make_lines(seed, total - broken)
    half = len(good) // 2
    noisy = bad_lines() * (broken // len(bad_lines()))
    return good[:half] + noisy + good[half:]


def case_variant(seed, n):
    """The batch with the folded column spelled the other way."""
    out = []
    for line in make_lines(seed, n):
        parts = line.split('#')
        parts[2] = parts[2].lower()
        out.append('#'.join(parts))
    return out


_SEASON = re.compile('^S\\d{2}$')
_PLAYER = re.compile('^P\\d{4}$', re.I)


def score_of(row):
    """Standing of one record, read straight off the printed columns."""
    return 12 * row['kills'] + 5 * row['assists'] + 40 * (row['bracket'] - 1)


def parse_reference(lines):
    """Independent reading of a batch, used as ground truth."""
    records = []
    for line in lines:
        parts = line.strip().split('#')
        if len(parts) != 6:
            continue
        day, season, player, bracket, kills, assists = parts
        if not (day.isdigit() and len(day) <= 8):
            continue
        day = int(day)
        if not 20260101 <= day <= 20261231:
            continue
        if not _SEASON.match(season):
            continue
        player = player.upper()
        if not _PLAYER.match(player):
            continue
        if not bracket.isdigit():
            continue
        bracket = int(bracket)
        if not 1 <= bracket <= 5:
            continue
        if not kills.isdigit():
            continue
        kills = int(kills)
        if not 0 <= kills <= 120:
            continue
        if not assists.isdigit():
            continue
        assists = int(assists)
        if not 0 <= assists <= 200:
            continue
        row = {"id": len(records), 'day': day, 'season': season, 'player': player.upper(), 'bracket': bracket, 'kills': kills, 'assists': assists}
        row['honor'] = score_of(row)
        records.append(row)
    return records


def sort_key(row):
    return (-row['honor'], row['day'], row['id'])


def reference_hits(records, spec):
    hits = [
        {name: row[name] for name in FIELDS}
        for row in records
        if row[BUCKET_KEY] == spec[BUCKET_KEY]
        and row[BOUND_FIELD] >= spec[BOUND_KEY]
    ]
    hits.sort(key=sort_key)
    return hits[: spec["want"]]


def spec_at(bucket, bound, take):
    return {BUCKET_KEY: bucket, BOUND_KEY: bound, "want": take}


def make_specs(seed, n, take=5):
    rng = random.Random(seed)
    return [spec_at(rng.choice(BUCKETS), rng.choice(BOUNDS), take)
            for _ in range(n)]


def f1(got, want):
    got_ids = {hit["id"] for hit in got}
    want_ids = {hit["id"] for hit in want}
    if not want_ids:
        return 1.0 if not got_ids else 0.0
    if not got_ids:
        return 0.0
    common = len(got_ids & want_ids)
    if not common:
        return 0.0
    precision = common / len(got_ids)
    recall = common / len(want_ids)
    return 2 * precision * recall / (precision + recall)


def ids(hits):
    return [hit["id"] for hit in hits]


BAD_SPECS = [
    "not a question",
    None,
    17,
    {},
    {BUCKET_KEY: BUCKETS[0], BOUND_KEY: BOUNDS[1]},
    {BUCKET_KEY: BUCKETS[0], BOUND_KEY: BOUNDS[1], "want": 5, "extra": 1},
    {BUCKET_KEY: "", BOUND_KEY: BOUNDS[1], "want": 5},
    {BUCKET_KEY: "nope", BOUND_KEY: BOUNDS[1], "want": 5},
    {BUCKET_KEY: BUCKETS[0], BOUND_KEY: BOUNDS[1], "want": 0},
    {BUCKET_KEY: BUCKETS[0], BOUND_KEY: BOUNDS[1], "want": TAKE_MAX + 1},
    {BUCKET_KEY: BUCKETS[0], BOUND_KEY: 0 - 1, "want": 5},
    {BUCKET_KEY: BUCKETS[0], BOUND_KEY: 3000 + 1, "want": 5},
    {BUCKET_KEY: BUCKETS[0], BOUND_KEY: True, "want": 5},
    {BUCKET_KEY: BUCKETS[0], BOUND_KEY: BOUNDS[1], "want": True},
    {BUCKET_KEY: 7, BOUND_KEY: BOUNDS[1], "want": 5},
]


def warm_specs():
    return [spec_at(BUCKETS[i % 3], BOUNDS[i % 4], 5) for i in range(8)]




def rows():
    out = []
    lines = batch_with_rejects(21, CORPUS, BAD)
    reference = parse_reference(lines)

    budget = Budget()
    state = pipeline.build(lines, capacity=CAPACITY, budget=budget)
    out.append(("intake units", budget.units, "<=", BUILD_MAX))
    report = pipeline.summarize(state)
    out.append(("accepted lines", report.get("accepted", -1), "==", ACCEPTED))
    out.append(("payload bytes", len(index.serialize(state["index"])), "<=", BYTES_MAX))

    asked = pipeline.build(lines, capacity=CAPACITY)
    scores = []
    for spec in make_specs(31, QUERIES):
        scores.append(f1(pipeline.search(asked, spec)["hits"],
                         reference_hits(reference, spec)))
    out.append(("mean overlap", round(sum(scores) / len(scores), 4), ">=", ACC_MIN))
    out.append(("question units", asked["budget"].units, "<=", QOPS_MAX))

    tight = pipeline.build(lines, capacity=CAPACITY)
    for spec in make_specs(32, QUERIES, take=1):
        pipeline.search(tight, spec)
    out.append(("take1 units", tight["budget"].units, "<=", QOPS_ONE_MAX))

    warm = pipeline.build(lines, capacity=CAPACITY)
    specs = warm_specs()
    before = warm["budget"].units
    first = [pipeline.search(warm, spec)["hits"] for spec in specs]
    first_cost = warm["budget"].units - before
    before = warm["budget"].units
    second = [pipeline.search(warm, spec)["hits"] for spec in specs]
    second_cost = warm["budget"].units - before
    out.append(("warm ratio",
                round(0.0 if not first_cost else second_cost / first_cost, 3),
                "<=", WARM_RATIO_MAX))
    wrong = sum(1 for spec, hits in zip(specs, second)
                if ids(hits) != ids(reference_hits(reference, spec)))
    out.append(("warm mismatch", wrong + (0 if first == second else 1), "==", 0))

    large_lines = batch_with_rejects(71, LARGE_CORPUS, LARGE_BAD)
    large_reference = parse_reference(large_lines)
    large = pipeline.build(large_lines, capacity=CAPACITY)
    large_scores = []
    for spec in make_specs(201, LARGE_QUERIES):
        large_scores.append(f1(pipeline.search(large, spec)["hits"],
                               reference_hits(large_reference, spec)))
    out.append(("tenfold overlap",
                round(sum(large_scores) / len(large_scores), 4), ">=", ACC_MIN))
    out.append(("tenfold units", large["budget"].units, "<=", LARGE_QOPS_MAX))

    memory_lines = batch_with_rejects(72, LARGE_CORPUS, LARGE_BAD)
    gc.collect()
    tracemalloc.start()
    memory_state = pipeline.build(memory_lines, capacity=CAPACITY)
    for spec in make_specs(202, 100):
        pipeline.search(memory_state, spec)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    out.append(("tenfold peak", peak, "<=", LARGE_MEM_MAX))

    faulty = pipeline.build(bad_lines())
    out.append(("faulty refused", pipeline.summarize(faulty).get("rejected", -1),
                "==", BAD))

    probe = pipeline.build(make_lines(22, 80), capacity=CAPACITY)
    leaked = 0
    for spec in BAD_SPECS:
        try:
            if pipeline.search(probe, spec).get("ok"):
                leaked += 1
        except Exception:
            leaked += 1
    out.append(("invalid accepted", leaked, "==", 0))

    one = pipeline.build(make_lines(23, CORPUS), capacity=CAPACITY)
    two = pipeline.build(make_lines(23, CORPUS), capacity=CAPACITY)
    out.append(("same payload",
                1 if index.serialize(one["index"]) == index.serialize(two["index"]) else 0,
                "==", 1))
    out.append(("same summary", 1 if pipeline.text(one) == pipeline.text(two) else 0,
                "==", 1))
    out.append(("summary keys", len(pipeline.summarize(one)), "==", 11))
    return out


def main():
    print("%-22s %14s   %-12s %s" % ("target", "value", "threshold", "verdict"))
    failures = 0
    try:
        measured = rows()
    except Exception as exc:  # pragma: no cover - the shipped build can raise
        print("measurement failed: %r" % (exc,))
        return 1
    metrics = {}
    for name, value, op, limit in measured:
        if op == "<=":
            ok = value <= limit
        elif op == ">=":
            ok = value >= limit
        else:
            ok = value == limit
        failures += 0 if ok else 1
        metrics[name] = value
        print("%-22s %14s   %-12s %s" % (name, value, op + " " + str(limit),
                                         "PASS" if ok else "FAIL"))
    print("\n%d/%d targets met" % (len(measured) - failures, len(measured)))
    print("METRICS " + json.dumps(metrics, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
