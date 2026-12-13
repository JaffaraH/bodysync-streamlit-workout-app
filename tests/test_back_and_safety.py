"""Back that returns to where you came from, and the five fixes that stop work being lost (audit 2026-12-12).

Run: .venv/bin/python tests/test_back_and_safety.py
"""
import ast
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bodysync.screens import today  # noqa: E402
from bodysync.screens import ui  # noqa: E402

# --- the Back trail (ui.trail_after) --------------------------------------------------------------------------
t = ui.trail_after
assert t([], "home", "nutrition", False) == ["home"]
assert t(["home"], "nutrition", "create", False) == ["home", "nutrition"]
assert t(["home", "nutrition"], "create", "nutrition", True) == ["home"]   # Back already took nutrition off
assert t(["home"], "home", "home", False) == []                            # never points at the page you're on
assert t(["home", "lifts"], "workout", "lifts", True) == ["home"]          # back to lifts: lifts is not its own Back
assert len(t([f"p{i}" for i in range(50)], "x", "y", False)) == ui.TRAIL_MAX
for junk in (None, "home", 5, {"a": 1}, [None, 3, "home"]):                # damaged state: never raises
    out = t(junk, None, "home", False)
    assert isinstance(out, list) and all(isinstance(x, str) for x in out), junk
assert t(["a"], None, "b", False) == ["a"] and t(["a"], "", "b", False) == ["a"]   # no page before: nothing added
# labels: the You tab's page is called Profile; Back must say You
assert ui.back_label(None, "profile") == "You" and ui.back_label(None, "lifts") == "Library"
assert ui.back_label(None, None) == "Back" and ui.back_label(None, "nope") == "Back"

# a whole journey, on a pretend session: Home > Create > My own skill (Skills editor) > Back > Create > Back > Home
real = ui.st
try:
    ss = {}
    ui.st = types.SimpleNamespace(session_state=ss, rerun=lambda: None)

    def arrive(left, here):
        ui.note_arrival(left, here)
        ss["_here_key"] = here

    arrive(None, "home")
    assert ui.came_from() is None
    arrive("home", "create")
    assert ui.came_from() == "home"
    ss["sk_view"] = ("create", None)          # what create.route sets before going
    arrive("create", "skills")                # a tab-bar tap: not on purpose, so it was not "opened to" the editor
    assert ui.came_from() == "create" and not ui.opened_here("sk_view")
    ss.update(_trail=["home"], _here_key="create")   # rewind to Create, and this time open it on purpose
    ss["_opened"] = True                      # what ui.go / ui.open_page set
    arrive("create", "skills")
    assert ui.came_from() == "create" and ui.opened_here("sk_view") and ui.leaves_page("sk_view") == "create"
    ss["sk_view"] = ("skill", "pullup")       # moved on inside Skills: its Back is the skills list again
    assert not ui.opened_here("sk_view") and ui.leaves_page("sk_view") is None
    ss["sk_view"] = ("create", None)
    ui.leave_to("create", rerun=False)
    assert ss["_goto"] == "create" and ss["_going_back"] is True
    arrive("skills", "create")
    assert ui.came_from() == "home" and ss["_entry"] == {}   # returning is not "opened to" anything
    ui.leave_to("home", rerun=False)
    arrive("create", "home")
    assert ui.came_from() is None and ss["_trail"] == []
    ss.clear()                                               # damaged or empty state: still answers, never raises
    assert ui.came_from() is None and not ui.opened_here("sk_view") and ui.leaves_page("lib_view") is None
finally:
    ui.st = real

# --- 1. a half-done workout is never silently replaced ------------------------------------------------------
ls = today.logged_sets
assert ls(None) == 0 and ls({}) == 0 and ls({"items": None}) == 0
assert ls({"items": [{"rows": [{"d": True}, {"d": False}]}, {"rows": [{"d": True}]}]}) == 2
for junk in ("x", 5, {"items": "x"}, {"items": [None]}, {"items": [{"rows": [None]}]}):
    assert ls(junk) == 0, junk

real_st, real_ui = today.st, today.ui
try:
    ss = {}
    today.st = types.SimpleNamespace(session_state=ss)
    today.ui = types.SimpleNamespace(to_top=lambda: None)
    going = {"items": [{"rows": [{"d": True}]}], "source": "Push day"}
    ss.update(sess=going, t_source="Leg day", t_day="lower", _here_key="home")
    today._begin("u", ["Squat"])
    assert ss["sess"] is going, "the workout in progress must not be replaced"
    assert ss["t_phase"] == "replace" and ss["t_pending"]["chosen"] == ["Squat"]
    assert ss["t_pending"]["t_source"] == "Leg day" and "t_source" not in ss   # the new start waits, nothing leaks
    assert ss["t_pending"]["t_from_page"] == "home"                            # Back after it returns to Home
finally:
    today.st, today.ui = real_st, real_ui


def code(name):
    """A file of the app by its name (e.g. "skills.py"), wherever it lives under bodysync/."""
    hits = [p for p in (ROOT / "bodysync").rglob(name)] or [ROOT / name]
    assert len(hits) == 1, (name, hits)
    return hits[0]


def src(name):
    return code(name).read_text()


# --- 2. Discard with logged sets asks a second time --------------------------------------------------------
tsrc = src("today.py")
end = tsrc[tsrc.index("def _end_dialog"):tsrc.index("def _end_dialog") + 2500]
assert "t_end_sure" in end and "Yes, throw away" in end
assert end.index('st.session_state["t_end_sure"] = True') < end.index("_discard()\n        st.rerun()")

# --- 3. editing your own exercise keeps its video link ---------------------------------------------------------
tree = ast.parse(src("exercise_picker.py"))
save = next(f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) and f.name == "_save_custom")
calls = [c for c in ast.walk(save) if isinstance(c, ast.Call) and getattr(c.func, "id", "") == "make_custom"]
assert calls and all(any(k.arg == "link" for k in c.keywords) for c in calls), "make_custom must get link="

# --- 4. a skill hold logs the clock or a typed time, never the target by default -------------------------------
ssrc = src("skills.py")
assert "st.session_state[key] = 0 if hold else int(item[\"target\"])" in ssrc
for fn in ("def _drill_done", "def _main_done"):
    body = ssrc[ssrc.index(fn):ssrc.index(fn) + 200]
    assert "_stop_clock(key)" in body, fn          # Done while the clock runs: the clock's time counts
start = ssrc[ssrc.index("def start_practice"):ssrc.index("def _stages")]
assert "skp_v_" in start                           # a new practice starts with fresh numbers

# --- 5. lb/kg can be set before the first lift ----------------------------------------------------------------
assert "pf_lift_unit" in src("account.py") and "set_unit" in src("account.py")
lsrc = src("lifts.py")
assert lsrc.index('key="unit_ctl"') < lsrc.index("    if not lifts:\n"), "the unit switch must show before any lift"

# --- Back wiring: the fixed destinations are gone ------------------------------------------------------------
assert 'st.switch_page(pages["profile"])' not in src("ui.py")         # Nutrition, FitBuddy... no longer always You
walk = tsrc[tsrc.index("def walk_view"):tsrc.index("def walk_view") + 1500]
assert 'switch_page(pages["home"])' not in walk                        # interval timer no longer always Home
assert '"from": st.session_state.pop("t_from_page", None) or st.session_state.get("_here_key")' in tsrc
assert "_pb_goto" in src("playlist_builder.py") and "back_to" in src("playlist_builder.py")
print("all passed")

# --- video import and the skill editor ask before throwing work away (audit A4, A5) -----------------------------
from bodysync.screens import skills  # noqa: E402
from bodysync.screens import video_import  # noqa: E402

real_v, real_back = video_import.st, video_import._back
try:
    left = []
    video_import._back = lambda: left.append(True)
    ss = {"vi": {"moves": [{"name": "Squat"}]}}
    video_import.st = types.SimpleNamespace(session_state=ss)
    video_import._back_or_ask()
    assert ss.get("vi_leave_ask") is True and not left, "marked moves: ask, don't leave"
    ss.clear()
    ss["vi"] = {"moves": []}
    video_import._back_or_ask()
    assert left == [True] and "vi_leave_ask" not in ss, "nothing marked: leave at once"
    ss.clear()
    ss["vi"] = {"moves": None}                              # damaged: treated as nothing marked, never raises
    video_import._back_or_ask()
finally:
    video_import.st, video_import._back = real_v, real_back

real_s, real_leave = skills.st, skills._leave_editor
try:
    ss = {}
    skills.st = types.SimpleNamespace(session_state=ss)
    d = {"id": "custom-x", "steps": [{"uid": "a1"}, {"uid": "b2"}], "drills": []}
    ss.update({"ed_t_custom-x": "Splits", "sknm-a1": "Low lunge", "sknm-b2": "Half split", "sktg-a1": 30})
    first = skills._fingerprint(d)
    assert skills._fingerprint(d) == first                  # nothing changed: same
    for change in ({"sknm-a1": "Lunge"}, {"sktg-a1": 45}, {"ed_t_custom-x": "Middle splits"},
                   {"skph-b2": object()}, {"ed_p_custom-x": object()}, {"skonm-zz": "Hang"}):
        before = dict(ss)
        ss.update(change)
        assert skills._fingerprint(d) != first, change
        ss.clear()
        ss.update(before)
    d2 = dict(d, steps=list(reversed(d["steps"])))          # moved a step: changed
    assert skills._fingerprint(d2) != first
    assert skills._fingerprint({"id": "y"}) is not None     # an empty draft never raises

    left = []
    skills._leave_editor = lambda: left.append(True)
    ss["sk_draft"] = dict(d, start=first)
    skills._leave_or_ask()
    assert left == [True] and "sk_leave_ask" not in ss       # unchanged: leaves at once
    ss["sknm-a1"] = "Something new"
    skills._leave_or_ask()
    assert ss.get("sk_leave_ask") is True and left == [True]  # changed: asks, stays
finally:
    skills.st, skills._leave_editor = real_s, real_leave
assert "ask_first(" in src("video_import.py") and "ask_first(" in src("skills.py")
print("ask-first tests passed")

# --- Library and Skills: fewer taps (Dec 2026) ----------------------------------------------------------------
sk_src, li_src, ui_src = src("skills.py"), src("lifts.py"), src("ui.py")
assert "def placement_view" not in sk_src, "pick-your-step lives on the skill's own page now"
assert '("about", "place")' in sk_src, "a skill you just made still opens where you pick your step"
assert "sk_tab" not in sk_src and "sk_tab_next" not in src("onboarding.py"), "Skills has no tabs any more"
assert "Add, start at step" in sk_src
assert "def grid(" in ui_src and "keep-grid-" in ui_src and "@media (min-width: 900px)" in ui_src
r = li_src[li_src.index("def _routines"):li_src.index("\nPHASES = (")]
assert r.index('"New playlist"') < r.index("_playlist_rows") < r.index('"New folder"') < r.index("Warm-ups and cool-downs"), \
    "Playlists: make buttons, then your playlists, then the rare things"
print("library and skills layout tests passed")
