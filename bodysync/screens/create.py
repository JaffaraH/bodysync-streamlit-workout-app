"""Create: one page that lists every way to make something in BodySync, so nobody has to know which tab hides it.

Why it exists: making something used to start in four places (Library > Playlists, its "From a video or link" button,
the Exercise library's "Yours" section, Skills > Create your own), and the video import was three levels deep. NN/g's
progressive-disclosure research says past two levels usability drops; here everything is one tap from this page.
Navigation research and the simulated tree test behind it: notes/nav_redesign/ (kept locally, not in the repo).

What it must never do: build anything itself. Each line only opens the flow that already exists (playlist builder,
video import, create-exercise form, skill editor, week planner, interval timer, FitBuddy), so there is still one way
to do each job. `route()` is pure (no Streamlit) so it can be tested; `create_page()` only draws and applies it.
"""
import streamlit as st

from bodysync.screens import ui

# (key, icon, title, one line on what it is). Order = how often people make each thing, with the flagship video import
# second so it is never buried again.
ITEMS = (
    ("playlist", "playlist_add", "New playlist", "Pick moves from the library, your own ones too"),
    ("video", "movie", "Playlist from a video or link", "Your own video or a YouTube link: mark the moves, save them"),
    ("exercise", "add_a_photo", "My own exercise", "A move the library doesn't have, with your own picture or GIF"),
    ("pictures", "photo_library", "Exercises from pictures", "Pick several photos or GIFs: each one becomes a new exercise"),
    ("skill", "trending_up", "My own skill", "Your own steps and drills, like a pull-up ladder"),
    ("week", "calendar_month", "Plan my week", "Pick your training days, then fill each one"),
    ("timer", "timer", "Interval timer", "Walk or run in timed rounds, with a beep at each change"),
    ("fitbuddy", "smart_toy", "Ask FitBuddy to build one", "Describe what you want; it plans from the library"),
)


def route(key, has_plan=False):
    """Where a Create line goes, as data: {"page": page key, "set": session values, "clear": prefix to forget first,
    "builder": True when the playlist builder must be started}. None for a key that isn't on the list.
    The values are the same ones each flow's own button sets today (see the module docstring)."""
    if key == "playlist":
        return {"page": "lifts", "set": {}, "builder": True}  # playlist_builder.start sets lib_view itself
    if key == "video":
        return {"page": "lifts", "set": {"lib_view": ("import",)}}  # as Library > Playlists > From a video
    if key == "exercise":  # Exercise library > Yours, with the create form already open
        return {"page": "workouts", "set": {"wk_section": "Yours", "yc_new": True, "yc_editing": None, "yc_ntags": []}}
    if key == "pictures":  # Exercise library > Yours, with Make exercises from pictures open (as bulk_add.start)
        return {"page": "workouts", "set": {"wk_section": "Yours", "yc_bulk": True, "yc_new": False, "yc_editing": None},
                "clear": "yc_b"}  # a fresh queue: forgets any half-done pictures, the way its own button starts it
    if key == "skill":
        return {"page": "skills", "set": {"sk_view": ("create", None)}}  # as Skills > Create your own
    if key == "week":  # a fresh planner, or straight to the week you already have (as Home's Plan my week / Change my week)
        extra = {"wp_step": 3, "wp_day": 0, "wp_edit": True} if has_plan else {}
        return {"page": "workout", "set": {"t_phase": "plan", "t_go": True, **extra}, "clear": "wp_"}
    if key == "timer":  # as Workouts > Interval timer
        return {"page": "workout", "set": {"t_phase": "walk", "t_walk": "intervals", "t_go": True}}
    if key == "fitbuddy":
        return {"page": "fitbuddy", "set": {}}  # its first tool, Build my plan, is what opens on arrival
    return None


def _open(username, key):
    from bodysync.screens import plan

    r = route(key, has_plan=key == "week" and bool(plan.get(username)))  # only read the plan when it matters
    if not r:
        return
    if r.get("clear"):
        for k in [k for k in st.session_state if k.startswith(r["clear"])]:
            del st.session_state[k]  # a fresh draft, the way the planner's own buttons start it
    if r.get("builder"):
        from bodysync.screens import playlist_builder

        playlist_builder.start(username)
    st.session_state.update(r["set"])
    ui.go(r["page"])


def create_page(username, pages):
    ui.back_button(pages, "home", "cr_back")  # back to where you came from (Home, or the sidebar's last page)
    st.title("Create")
    st.caption("Everything you can make in BodySync, in one place.")
    for key, icon, title, line in ITEMS:
        if ui.tap_row(f"cr-{key}", icon, title, line, icon=True)[0]:
            _open(username, key)


def home_entry(pages):
    """The row on Home that opens this page (until Create gets its own tab in the bottom bar)."""
    if ui.tap_row("home-create", "add_circle", "Create", "A playlist, one from a video, your own exercise and more",
                  icon=True)[0]:
        st.switch_page(pages["create"])
