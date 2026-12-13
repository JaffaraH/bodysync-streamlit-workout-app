"""Create page: every line goes to a real page, with the same values that flow's own button uses, and junk never breaks it."""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bodysync.screens import create  # noqa: E402

keys = [k for k, *_ in create.ITEMS]
assert len(keys) == len(set(keys)), "each line once"
assert all(t and line for _, _, t, line in create.ITEMS), "every line has a title and says what it is"
assert keys.index("video") <= 1, "the video import is never buried again"

def code(name):
    """A file of the app by its name (e.g. "skills.py"), wherever it lives under bodysync/."""
    hits = [p for p in (ROOT / "bodysync").rglob(name)] or [ROOT / name]
    assert len(hits) == 1, (name, hits)
    return hits[0]


# every page a line points to is registered in homepage.py (read the source: importing it would start the app)
src = (ROOT / "homepage.py").read_text()
registered = {kw.arg for node in ast.walk(ast.parse(src)) if isinstance(node, ast.Call)
              and getattr(node.func, "attr", "") == "update" for kw in node.keywords}
assert "create" in registered, "the Create page itself is registered"
for k in keys:
    r = create.route(k)
    assert r and r["page"] in registered, (k, r)
    assert isinstance(r["set"], dict)

# same values as each flow's own entry point (if one of those changes, this test should be updated with it)
assert create.route("video")["set"] == {"lib_view": ("import",)}
assert create.route("playlist")["builder"] is True
assert create.route("skill")["set"] == {"sk_view": ("create", None)}
r = create.route("pictures")
assert r["page"] == "workouts" and r["set"]["yc_bulk"] is True and r["set"]["yc_new"] is False and r["clear"] == "yc_b"
from bodysync.screens import bulk_add  # the keys bulk_add.start resets all start with the prefix Create clears
assert all(f"yc_{s}".startswith(r["clear"]) for s in bulk_add._STATE), bulk_add._STATE
assert create.route("exercise")["set"]["yc_new"] is True and create.route("exercise")["page"] == "workouts"
assert create.route("timer")["set"] == {"t_phase": "walk", "t_walk": "intervals", "t_go": True}
fresh, edit = create.route("week"), create.route("week", has_plan=True)
assert fresh["clear"] == "wp_" and "wp_step" not in fresh["set"], "no plan yet: the planner starts at the beginning"
assert edit["set"]["wp_step"] == 3 and edit["set"]["wp_edit"] is True, "a plan exists: straight to your week"
assert create.route("week")["set"] is not create.route("week")["set"], "no shared dict between calls"

# break it: unknown, empty, hostile keys go nowhere and never raise
for junk in (None, "", "x" * 10_000, "../profile", 5, ["video"], "VIDEO", " video"):
    try:
        assert create.route(junk) is None, junk
    except TypeError:
        raise AssertionError(f"route raised on {junk!r}")

# the flows these lines open still read the same session keys (guards against a rename on the other side)
for f, needle in (("lifts.py", '"import"'), ("skills.py", '("create", "edit")'), ("exercise_picker.py", 'f"{key}_new"'), ("exercise_picker.py", 'f"{key}_bulk"'),
                  ("today.py", '"walk"'), ("workouts.py", '"Yours"')):
    assert needle in code(f).read_text(), (f, needle)
# every module create.py imports, also inside functions, exists (a wrong name only fails when a line is tapped)
import importlib.util  # noqa: E402

for node in ast.walk(ast.parse(code("create.py").read_text())):
    if isinstance(node, ast.Import):
        names = [a.name for a in node.names]
    elif isinstance(node, ast.ImportFrom) and node.module.startswith("bodysync"):
        names = [f"{node.module}.{a.name}" for a in node.names]  # from bodysync.screens import plan: plan must exist
    else:
        continue
    for name in names:
        assert importlib.util.find_spec(name), f"create.py imports {name}, which does not exist"
print("all passed")
