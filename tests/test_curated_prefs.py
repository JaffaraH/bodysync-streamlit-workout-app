"""Rename and hide the suggested workouts: ids stay the key, damaged data never breaks, nothing is lost."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bodysync.core import curated_prefs as cp  # noqa: E402

W = [{"id": "a", "title": "Flat stomach, the honest way"}, {"id": "b", "title": "Strong knees"}]
p, _ = cp.rename({}, "a", "  My   core plan ")
assert p == {"titles": {"a": "My core plan"}, "hidden": []}
shown = cp.apply(W, p)
assert shown[0]["title"] == "My core plan" and shown[0]["orig_title"] == "Flat stomach, the honest way" and shown[1] is W[1]
assert W[0]["title"] == "Flat stomach, the honest way", "the suggestion itself is never changed"
assert cp.is_named(shown[0], "My core plan") and cp.is_named(shown[0], "Flat stomach, the honest way") and not cp.is_named(shown[0], "")
assert cp.apply(W, cp.rename(p, "a", "")[0]) == W, "empty name = original"
assert len(cp.rename({}, "a", "x" * 200)[0]["titles"]["a"]) == cp.TITLE_MAX
h = cp.hide(p, "b")
assert [w["id"] for w in cp.visible(shown, h)] == ["a"] and cp.hide(h, "b") == h, "hiding twice is the same"
assert [w["id"] for w in cp.visible(shown, cp.show_all(h))] == ["a", "b"] and cp.show_all(h)["titles"] == p["titles"]
assert len(shown) == 2, "a hidden workout still exists for plans that point at it (apply never drops)"
for junk in (None, "x", 5, [], {"titles": 5, "hidden": "x"}, {"titles": {5: "x", "a": None, "b": ["l"]}, "hidden": [1, None, "z", "z"]}):
    c = cp.clean(junk)
    assert set(c) == {"titles", "hidden"} and isinstance(c["titles"], dict) and isinstance(c["hidden"], list)
assert cp.clean({"hidden": [1, None, "z", "z"]})["hidden"] == ["z"]
print("all passed")
