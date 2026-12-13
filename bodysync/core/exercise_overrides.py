"""A person's own version of a LIBRARY exercise: another name, picture or GIF, steps, tags. Always one tap from the original.

Pure logic (no Streamlit, no network) so it can be tested; exercise_data applies it, exercise_picker draws the screens.

How it is kept (decided with the owner 2026-12-12): one JSON value under the preferences key "exercise_overrides" in the
person's own data (their SQLite or their Google Drive file), shaped {library id: override}. Nothing else is rewritten.
  * The library NAME stays the key everywhere (history, playlists, plans, saved list). Only what is SHOWN changes, through
    `title`. So renaming never loses history, and Reset needs no migration.
  * An override holds only what the person changed: {"title", "instructions", "tags", "photos", "demo"}. Missing = original.
  * Reset = delete the override (the caller offers Undo with the old value).
It must never: change or remove a library record, let a bad stored value crash a screen, or keep a picture that is too large.
"""
from bodysync.core import tagger

TITLE_MAX = 50
STEP_MAX = 300
STEPS_MAX = 30
DEMO_MAX = 900_000        # same cap as a GIF on your own exercise
PHOTO_MAX = 400_000       # one stored photo (base64 text); the app makes them ~50 KB
FIELDS = ("title", "instructions", "tags", "photos", "demo")


def _text(v, limit):
    return " ".join(str(v or "").split())[:limit]


def _items(v):
    """A list from whatever was stored: lists and tuples as they are, anything else (damaged data) as nothing."""
    return list(v) if isinstance(v, (list, tuple)) else []


def make(title="", steps="", tags=(), photos=(), demo=None, original=None):
    """One override from what the person typed. Anything that equals the original is dropped (so 'changed' means changed).
    steps: text, one step per line (or a list). photos: stored photos (base64 text). Returns {} when nothing differs."""
    original = original or {}
    out = {}
    t = _text(title, TITLE_MAX)
    if t and t != original.get("name"):
        out["title"] = t
    lines = steps.splitlines() if isinstance(steps, str) else _items(steps)
    lines = [_text(x, STEP_MAX) for x in lines][:STEPS_MAX]
    lines = [x for x in lines if x]
    if lines and lines != [_text(x, STEP_MAX) for x in original.get("instructions") or []][:STEPS_MAX]:
        out["instructions"] = lines
    tg = tagger.clean_tags(_items(tags))
    if tg:
        out["tags"] = tg
    ph = [p for p in _items(photos)[:2] if isinstance(p, str) and 0 < len(p) <= PHOTO_MAX]
    if ph:
        out["photos"] = ph
        if isinstance(demo, str) and 0 < len(demo) <= DEMO_MAX:   # a GIF needs its still picture, and stands alone
            out["demo"] = demo
            out["photos"] = ph[:1]
    return out


def clean(raw):
    """What was stored, made safe: {id: override} with only known fields of the right type and size. Anything else is
    dropped, never raised on (a hand-edited or old file must not break the app)."""
    out = {}
    if not isinstance(raw, dict):
        return out
    for ex_id, ov in raw.items():
        if not isinstance(ex_id, str) or not isinstance(ov, dict) or len(ex_id) > 120:
            continue
        one = make(ov.get("title"), ov.get("instructions") or [], ov.get("tags") or [], ov.get("photos") or [], ov.get("demo"))
        if one:
            out[ex_id] = one
    return out


def apply(record, override):
    """The library record as this person sees it. A COPY: the library record is never touched. `name` stays the library name
    (the key); `title` is what to show (exercise_data.shown_name); `own_media` tells exercise_data to draw the person's picture instead of the library's;
    `edited` lists what was changed (for the 'Edited' marker and the Reset screen)."""
    if not override or not record or record.get("custom"):
        return record
    rec = dict(record)
    changed = []
    if override.get("title"):
        rec["title"] = override["title"]
        changed.append("name")
    if override.get("instructions"):
        rec["instructions"] = list(override["instructions"])
        changed.append("steps")
    if override.get("tags"):
        rec["tags"] = list(override["tags"])
        changed.append("tags")
    if override.get("photos") or override.get("demo"):
        rec["photos"] = list(override.get("photos") or [])
        if override.get("demo"):
            rec["demo"] = override["demo"]
        rec["own_media"] = True
        changed.append("picture")
    rec["edited"] = changed
    return rec


def titles(overrides, library_by_id):
    """{library name: title} for every override that renames, so any screen can turn a stored name into what to show."""
    out = {}
    for ex_id, ov in (overrides or {}).items():
        rec = library_by_id.get(ex_id)
        if rec and ov.get("title"):
            out[rec["name"]] = ov["title"]
    return out


def summary(override):
    """'name, picture' - a plain list of what a person changed, for the Customize screen."""
    names = {"title": "name", "instructions": "steps", "tags": "tags", "photos": "picture", "demo": "picture"}
    seen = []
    for f in FIELDS:
        if override.get(f) and names[f] not in seen:
            seen.append(names[f])
    return ", ".join(seen)
