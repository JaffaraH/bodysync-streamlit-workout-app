"""Exercise search: finds what people type (muscle and equipment words, plurals, hyphens, small typos), ranks the best match
first, never returns nothing for an obvious word, and cannot be slowed down by hostile input."""
import json
import random
import string
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bodysync import config  # noqa: E402
from bodysync.core import exercise_search as xs  # noqa: E402

lib = json.loads(config.EXERCISES_JSON_PATH.read_text())
names = lambda q: [e["name"] for e in xs.rank(lib, q)]  # noqa: E731


def n(q):
    return len(xs.rank(lib, q))


# the words the owner reported as finding nothing
for q in ("abs", "core", "glutes", "dumbell press", "dumbbell press", "calves", "quads", "bodyweight"):
    assert n(q) > 0, q
assert n("abs") >= 90 and n("core") > n("abs"), "abs = abdominals; core adds lower back"
assert any("Dumbbell" in x and "Press" in x for x in names("dumbell press")[:5]), "a typo still finds the right thing, and first"

# spelling variants find the same moves
assert n("pushup") == n("push up") == n("push-ups") == n("pushups") > 15
assert n("squats") == n("squat") > 40 and n("lunges") == n("lunge") > 0
assert set(names("pull up")) == set(names("pull-ups")) and set(names("pullup")) <= set(names("pull up"))
assert names("flutter kicks") == ["Flutter Kicks"]

# ranking: the exact name first, then names that start with it, then a muscle/equipment-only match
assert xs.rank(lib, "plank")[0]["name"].lower().startswith("plank") or "plank" in xs.rank(lib, "plank")[0]["name"].lower()
mine = [{"name": "Squat", "primaryMuscles": ["quadriceps"]}, {"name": "Goblet Squat", "primaryMuscles": ["quadriceps"]},
        {"name": "Leg Press", "primaryMuscles": ["quadriceps"]}, {"name": "Cable Row", "primaryMuscles": ["lats"], "tags": ["squat day"]},
        {"name": "Pushups", "primaryMuscles": ["chest"]}]
assert [e["name"] for e in xs.rank(mine, "squat")] == ["Squat", "Goblet Squat", "Cable Row"], "exact name, name word, then tag; a different move is not a match"
assert [e["name"] for e in xs.rank(mine, "push up")] == ["Pushups"]
assert {e["name"] for e in xs.rank(mine, "quads")} == {"Squat", "Goblet Squat", "Leg Press"}, "quads = quadriceps"
assert [e["name"] for e in xs.rank(mine, "")] == ["Cable Row", "Goblet Squat", "Leg Press", "Pushups", "Squat"], "empty search: A to Z"

# every typed word must match: more words narrow, nonsense gives nothing
assert 0 < n("dumbbell chest") < n("dumbbell") and n("zzzzqqq") == 0 and n("squat zzzz") == 0

# personal tags are searchable and beat a muscle-only match
assert [e["name"] for e in xs.rank([{"name": "Move 1", "tags": ["warm-up", "home"]}, {"name": "Plank"}], "warm")] == ["Move 1"]

# hostile and huge input: never raises, stays quick, long text is cut
NASTY = ["", " ", "\x00", "a" * 100_000, "🏋️" * 500, "<script>", "'; DROP TABLE x; --", "%s%s%s", "((((", "\\", None, "  ", "-", "1e999"]
RAND = ["".join(random.Random(i).choices(string.printable, k=random.Random(i).randint(1, 300))) for i in range(100)]
t = time.time()
for q in NASTY + RAND:
    out = xs.rank(lib, q)
    assert isinstance(out, list)
assert time.time() - t < 8, "100+ hostile searches over 880 exercises should take seconds, not minutes"
# damaged records (missing or wrong-type fields) never crash a search
for bad in ({}, {"name": None}, {"name": "X", "primaryMuscles": None, "tags": None, "equipment": None}, {"name": 5}):
    xs.score(bad, "abs")
assert xs.score({"name": "X", "primaryMuscles": None, "tags": None, "equipment": None}, "abs") == 0

# the slip rule is strict: short words get none, long words two
assert not xs._close("abs", "abx") and xs._close("squat", "sqaut") and xs._close("dumbell", "dumbbell") and not xs._close("press", "preach")
print("all passed")
