"""荣誉分赛季入账: the shipped suite.

Targets
  accuracy      an answer agrees with a second reading of the same batch
  latency       a floor and a take compose, and the take is never exceeded
  payload       broken lines never reach the index
  intake        accepted, refused and filed counts line up
  consistency   the summary carries every documented column
"""

from __future__ import annotations

import json
import random
import re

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


from honorboard import pipeline  # noqa: E402




def test_intake_splits_good_from_broken():
    lines = make_lines(11, 47) + bad_lines()
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert report["accepted"] == 47
    assert report["rejected"] == BAD
    assert report["entries"] == 47
    assert sum(report["reject_reasons"].values()) == BAD


def test_answer_agrees_with_a_second_reading():
    lines = make_lines(12, 120)
    reference = parse_reference(lines)
    state = pipeline.build(lines)
    spec = spec_at(BUCKETS[0], BOUNDS[0], 5)
    answer = pipeline.search(state, spec)
    assert answer["ok"] is True
    hits = answer["hits"]
    want = reference_hits(reference, spec)
    assert isinstance(hits, list)
    assert hits
    assert len(hits) <= 5
    for hit in hits:
        assert set(hit) == set(FIELDS)
        assert isinstance(hit["id"], int) and not isinstance(hit["id"], bool)
        assert hit[BUCKET_KEY] == BUCKETS[0]
    assert [sort_key(hit) for hit in hits] == [sort_key(hit) for hit in want]


def test_floor_and_take_compose():
    lines = make_lines(13, 160)
    reference = parse_reference(lines)
    state = pipeline.build(lines)
    spec = spec_at(BUCKETS[1], BOUNDS[2], 8)
    hits = pipeline.search(state, spec)["hits"]
    assert ids(hits) == ids(reference_hits(reference, spec))
    assert all(hit[BOUND_FIELD] >= BOUNDS[2] for hit in hits)
    assert len(hits) <= 8


def test_broken_lines_never_reach_the_index():
    good = make_lines(14, 24)
    lines = good[:12] + bad_lines() + good[12:]
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert report["accepted"] == 24
    assert report["rejected"] == BAD
    assert report["entries"] == 24


def test_summary_columns_and_text_form():
    lines = make_lines(15, 40)
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert set(report) == EXPECTED_FIELDS
    assert report["version"] == "1"
    assert report["accepted"] == 40
    assert isinstance(report[TOP_KEY], list)
    assert len(report[TOP_KEY]) <= 3
    assert json.loads(pipeline.text(state)) == report
