"""A person's own version of a library exercise (name, picture, steps, tags) and Reset to original.
Library records are never changed; the library NAME stays the key, so history and playlists keep working."""
import copy
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

from bodysync.content import exercise_data as ed  # noqa: E402
from bodysync.core import exercise_overrides as xo  # noqa: E402
from bodysync.core import exercise_search as xs  # noqa: E402

lib = ed.load_exercises()
flutter = next(e for e in lib if e["name"] == "Flutter Kicks")
squat = next(e for e in lib if e["name"] == "Barbell Squat")
before = copy.deepcopy(flutter)


def _photo(color):
    buf = io.BytesIO()
    Image.new("RGB", (300, 200), color).save(buf, "PNG")
    buf.seek(0)
    return buf


# --- make: only what differs from the library is kept -------------------------------------------------------
assert xo.make(original=flutter) == {} and xo.make("Flutter Kicks", "\n".join(flutter["instructions"]), original=flutter) == {}
one = xo.make("  Core   flutters ", "Lie flat.\n\n  Kick small.  ", ["Warm-up", "warm-up", " home "], original=flutter)
assert one == {"title": "Core flutters", "instructions": ["Lie flat.", "Kick small."], "tags": ["Warm-up", "home"]}, one
assert len(xo.make("x" * 500)["title"]) == xo.TITLE_MAX and len(xo.make(steps="a\n" * 100)["instructions"]) == xo.STEPS_MAX
assert xo.make(photos=["x" * (xo.PHOTO_MAX + 1)]) == {} and xo.make(demo="abc") == {}, "a GIF needs its still picture"
assert xo.make(photos=["aa", "bb", "cc"], demo="dd")["photos"] == ["aa"], "a GIF stands alone"
assert "name" in xo.summary({"title": "x", "photos": ["a"]}) and "picture" in xo.summary({"title": "x", "photos": ["a"]})

# --- clean: damaged saved data never raises and never lets junk through --------------------------------------------
for junk in (None, "x", 5, [], [1], {"a": 5}, {"a": None}, {5: {"title": "x"}}, {"a" * 500: {"title": "x"}},
             {"id": {"title": 5, "instructions": 7, "tags": 9, "photos": {"a": 1}, "demo": []}}):
    assert isinstance(xo.clean(junk), dict)
assert xo.clean({"id": {"title": "T", "evil": "<script>", "photos": [3]}}) == {"id": {"title": "T"}}

# --- apply: a copy, the key stays the library name, library untouched -------------------------------------------
rec = xo.apply(flutter, {"title": "Core flutters", "tags": ["home"]})
assert rec["name"] == "Flutter Kicks" and rec["title"] == "Core flutters" and rec["edited"] == ["name", "tags"] and rec is not flutter
assert flutter == before, "the library record is never changed"
assert xo.apply(flutter, {}) is flutter and xo.apply(flutter, None) is flutter
mine = {"name": "Mine", "custom": True}
assert xo.apply(mine, {"title": "x"}) is mine, "your own exercises are edited under Yours, not here"
assert "own_media" not in rec and xo.apply(flutter, {"photos": ["aa"]})["own_media"] is True

# --- the app side: shown name, steps, picture, search, history keys, Reset --------------------------------------
ed.st.session_state.clear()
ed.set_overrides({})
assert ed.shown_name("Flutter Kicks") == "Flutter Kicks" and ed.find_exercise("Flutter Kicks")["name"] == "Flutter Kicks"
pics, demo = ed.process_pictures([_photo("red"), _photo("blue")])
ed.set_overrides({flutter["id"]: xo.make("Core flutters", "Lie flat.\nKick small.", ["home"], pics, demo)})
got = ed.find_exercise("Flutter Kicks")
assert got["title"] == "Core flutters" and got["name"] == "Flutter Kicks", "looked up by the library name (what history stores)"
assert ed.shown_name("Flutter Kicks") == "Core flutters" and ed.shown_name(got) == "Core flutters" and ed.shown_name("Plank") == "Plank"
assert got["instructions"] == ["Lie flat.", "Kick small."] and got["tags"] == ["home"]
assert ed.mini_url(got).startswith("data:image/webp;base64,") and ed.exercise_gif(got).startswith("data:image/webp;base64,"), "their picture"
assert ed.mini_url(ed.original("Flutter Kicks")) != ed.mini_url(got), "the library picture is still the library's"
assert ed.original("Flutter Kicks") == before and ed.find_exercise("flutter kicks")["title"] == "Core flutters", "capitals don't matter"
shown = {e["name"]: e for e in ed.with_overrides(lib)}
assert shown["Flutter Kicks"]["title"] == "Core flutters" and "title" not in shown["Barbell Squat"]
assert len(ed.with_overrides(lib)) == len(lib)
# search finds it by the old name AND the new one
assert [e["name"] for e in xs.rank(ed.with_overrides(lib), "core flutters")][:1] == ["Flutter Kicks"]
assert [e["name"] for e in xs.rank(ed.with_overrides(lib), "flutter kicks")][:1] == ["Flutter Kicks"]
# Reset: the original is back at once, and nothing else changed
ed.set_overrides({})
assert ed.shown_name("Flutter Kicks") == "Flutter Kicks" and "title" not in ed.find_exercise("Flutter Kicks")
assert ed.find_exercise("Flutter Kicks") == before and ed.mini_url(ed.find_exercise("Flutter Kicks")) == ed.mini_url(ed.original("Flutter Kicks"))
# Undo of a Reset = putting the old value back
old = {flutter["id"]: {"title": "Core flutters"}}
ed.set_overrides(old)
ed.set_overrides({})
ed.set_overrides(old)
assert ed.shown_name("Flutter Kicks") == "Core flutters"
# two exercises, independent; an id the library no longer has is ignored; damaged stored data never breaks a lookup
ed.set_overrides({flutter["id"]: {"title": "A"}, squat["id"]: {"title": "B"}, "gone-id": {"title": "C"}, "bad": 5})
assert ed.shown_name("Flutter Kicks") == "A" and ed.shown_name("Barbell Squat") == "B" and ed.find_exercise("Nope") is None
# a library name the person typed as their title doesn't hijack lookups: the key is always the library name
ed.set_overrides({flutter["id"]: {"title": "Barbell Squat"}})
assert ed.find_exercise("Barbell Squat")["name"] == "Barbell Squat" and "title" not in ed.find_exercise("Barbell Squat")
ed.set_overrides({})
print("all passed")
