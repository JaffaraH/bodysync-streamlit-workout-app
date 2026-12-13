"""A person's own names for the suggested (curated) workouts, and the ones they chose to hide.

Pure logic (no Streamlit) so it can be tested; today.curated() applies it and the workout page draws the buttons.
Why it exists: some suggested titles ('Flat stomach, the honest way') are uncomfortable for some people, and it is their
app. The workout's id stays the key everywhere (plans store 'cur:<id>'), so renaming or hiding never breaks a planned day:
hidden workouts only leave the Explore lists and can be shown again with one tap.
Stored inside the person's own settings under "curated_prefs": {"titles": {id: name}, "hidden": [id, ...]}. No new table.
"""
TITLE_MAX = 40   # same limit as a playlist name


def clean(raw):
    """What was stored, made safe (damaged or hand-edited data never raises)."""
    titles, hidden = {}, []
    if isinstance(raw, dict):
        if isinstance(raw.get("titles"), dict):
            for k, v in raw["titles"].items():
                t = " ".join(str(v or "").split())[:TITLE_MAX]
                if isinstance(k, str) and t and len(k) <= 80:
                    titles[k] = t
        if isinstance(raw.get("hidden"), (list, tuple)):
            hidden = list(dict.fromkeys(x for x in raw["hidden"] if isinstance(x, str) and len(x) <= 80))
    return {"titles": titles, "hidden": hidden}


def apply(workouts, prefs):
    """The suggested workouts as this person sees them: their name in `title`, the original kept in `orig_title`."""
    titles = clean(prefs)["titles"]
    out = []
    for w in workouts:
        mine = titles.get(w["id"])
        out.append({**w, "title": mine, "orig_title": w["title"]} if mine and mine != w["title"] else w)
    return out


def is_named(w, text):
    """True when `text` (a title saved in history or settings) is this workout's name, today's or the original one."""
    return bool(text) and text in (w.get("title"), w.get("orig_title"))


def visible(workouts, prefs):
    """Without the ones the person hid (for the Explore lists; a planned or saved workout is still found by id)."""
    hidden = set(clean(prefs)["hidden"])
    return [w for w in workouts if w["id"] not in hidden]


def rename(prefs, wid, name):
    """New prefs with this workout named `name`; empty name = back to the original. Returns (prefs, error)."""
    p = clean(prefs)
    n = " ".join(str(name or "").split())[:TITLE_MAX]
    if n:
        p["titles"][wid] = n
    else:
        p["titles"].pop(wid, None)
    return p, ""


def hide(prefs, wid):
    p = clean(prefs)
    if wid not in p["hidden"]:
        p["hidden"].append(wid)
    return p


def show_all(prefs):
    p = clean(prefs)
    p["hidden"] = []
    return p
