"""Search for exercises the way a person types, not the way the data is spelled. Pure logic: no Streamlit, no network.

What it must never do: return nothing for a word that obviously means something ('abs', 'core', 'glutes', 'dumbell press'),
let a hostile or huge search text slow the page down, or put a vague match above a name match.

How it works (every typed word has to match somewhere, so more words narrow the list):
  * Words are compared in a plain form: lower case, hyphens and spaces are the same ('push-up' = 'push up'), simple plurals are
    dropped ('squats' = 'squat'), and 'pushup' finds 'Push-Up' because spaces are ignored in a second whole-query check.
  * A word can match the NAME (best), a personal tag, the main muscle, a helper muscle, or the equipment. 'abs' and 'core' are
    understood as abdominals, 'delts' as shoulders, 'quads' as quadriceps, 'bodyweight' as 'body only'.
  * A word that matches nothing exactly may still match with one slip (two for long words): 'dumbell' finds 'dumbbell'.
  * Results come most relevant first: exact name, starts with the search, whole word in the name, then tags, then muscle and
    equipment, then slips. Ties go A to Z.
To use it: `rank(exercises, "dumbell press")` -> list of exercises, best first. An empty search returns them A to Z.
"""
import re
from functools import lru_cache

from bodysync.core import tagger

MAX_CHARS = 80      # a longer search text is cut: nobody types more, and it keeps a pasted wall of text cheap
MAX_WORDS = 6

# what people type -> the library's muscle names (see tagger.REGION_OF for the full list of 17)
MUSCLE_TERMS = {
    "abs": ["abdominals"], "ab": ["abdominals"], "core": ["abdominals", "lower back"], "abdominal": ["abdominals"],
    "stomach": ["abdominals"], "belly": ["abdominals"], "oblique": ["abdominals"], "six pack": ["abdominals"],
    "glute": ["glutes"], "butt": ["glutes"], "booty": ["glutes"],
    "quad": ["quadriceps"], "quadricep": ["quadriceps"], "thigh": ["quadriceps", "hamstrings", "adductors", "abductors"],
    "ham": ["hamstrings"], "hammy": ["hamstrings"], "hamstring": ["hamstrings"],
    "calf": ["calves"], "calve": ["calves"],
    "delt": ["shoulders"], "shoulder": ["shoulders"], "deltoid": ["shoulders"],
    "pec": ["chest"], "chest": ["chest"], "bicep": ["biceps"], "tricep": ["triceps"], "forearm": ["forearms"], "grip": ["forearms"],
    "lat": ["lats"], "trap": ["traps"], "neck": ["neck"],
    "back": ["middle back", "lower back", "lats", "traps"], "lower back": ["lower back"], "upper back": ["middle back", "lats", "traps"],
    "arm": ["biceps", "triceps", "forearms"], "leg": ["quadriceps", "hamstrings", "calves", "adductors", "abductors", "glutes"],
    "inner thigh": ["adductors"], "outer thigh": ["abductors"], "hip": ["glutes", "abductors", "adductors"],
}
# what people type -> the library's equipment values (tagger already knows most of the brand words)
EQUIPMENT_TERMS = {
    "bodyweight": "body only", "body weight": "body only", "no equipment": "body only", "body": "body only", "none": "body only",
    "ez": "e-z curl bar", "ez bar": "e-z curl bar", "curl bar": "e-z curl bar", "kettlebell": "kettlebells", "band": "bands",
    "swiss ball": "exercise ball", "stability ball": "exercise ball", "ball": "exercise ball", "roller": "foam roll",
    "dumbell": "dumbbell", "barbel": "barbell",
}
for _k, _v in tagger.EQUIPMENT_WORDS.items():
    EQUIPMENT_TERMS.setdefault(_k, _v)


def _stem(w):
    """'squats' -> 'squat', 'lunges' -> 'lunge', 'crunches' -> 'crunch', 'flies' -> 'fly'. Words of 3 letters or fewer stay as typed."""
    if w == "ups":    # 'Push-Ups' and 'push up' must agree
        return "up"
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith(("ches", "shes", "sses", "xes", "zes")):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def words(text):
    """The comparable words of a text: lower case, letters and digits only, plurals dropped. 'Push-Ups!' -> ['push', 'up']."""
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", str(text or "").lower()[:300])]


def _squash(text):
    return "".join(re.findall(r"[a-z0-9]+", str(text or "").lower()[:300]))


def _close(a, b):
    """True when the words differ by one slip (two for long words): a wrong, missing or extra letter, or two letters swapped."""
    if abs(len(a) - len(b)) > 2 or len(a) < 4:
        return False
    limit = 1 if max(len(a), len(b)) < 8 else 2
    return _distance(a, b, limit) <= limit


def _distance(a, b, limit):
    """Edit distance with swaps, giving up (returning limit + 1) as soon as it must exceed `limit`."""
    prev2, prev = None, list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = a[i - 1] != b[j - 1]
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        if min(cur) > limit:
            return limit + 1
        prev2, prev = prev, cur
    return prev[-1]


@lru_cache(maxsize=512)
def _muscles_for(q):
    """The library muscles a typed word means: exact word, or the start of a longer key ('quadri'). () when none."""
    hit = MUSCLE_TERMS.get(q) or MUSCLE_TERMS.get(_stem(q))
    if not hit and len(q) >= 3:
        hit = next((v for k, v in MUSCLE_TERMS.items() if k.startswith(q) and " " not in k), None)
    return frozenset(hit or ())


@lru_cache(maxsize=512)
def _equipment_for(q):
    """The library equipment value a typed word means ('' when none)."""
    hit = EQUIPMENT_TERMS.get(q) or EQUIPMENT_TERMS.get(_stem(q))
    if not hit and len(q) >= 3:
        hit = next((v for k, v in EQUIPMENT_TERMS.items() if k.startswith(q) and " " not in k), None)
    return hit or ""


@lru_cache(maxsize=512)
def _slip_meanings(q):
    """(muscles, equipment) a slightly misspelt word could mean: 'dumbell' -> equipment dumbbell, 'glutess' -> glutes."""
    mus = set()
    for k, v in MUSCLE_TERMS.items():
        if " " not in k and _close(q, k):
            mus.update(v)
    eq = {v for k, v in EQUIPMENT_TERMS.items() if " " not in k and (_close(q, k) or _close(q, v))}
    return frozenset(mus), frozenset(eq)


def _field_score(q, e, name_words, tag_words, prim, sec, equip):
    """How well ONE typed word fits this exercise (0 = not at all). Name beats tag beats muscle beats equipment beats a slip."""
    best = 0
    for i, w in enumerate(name_words):
        if w == q:
            best = max(best, 100 + (6 if i == 0 else 0))
        elif len(q) >= 2 and w.startswith(q):
            best = max(best, 75)
        elif len(q) >= 3 and q in w:
            best = max(best, 45)
    if best >= 100:
        return best
    if any(w == q for w in tag_words):
        best = max(best, 70)
    elif any(len(q) >= 2 and w.startswith(q) for w in tag_words):
        best = max(best, 55)
    m = _muscles_for(q)
    if m:
        if prim & m:
            best = max(best, 48)
        elif sec & m:
            best = max(best, 28)
    if len(q) >= 3 and any(len(w) >= 3 and w.startswith(q) for w in prim | sec):   # 'abdom', 'quadri', 'shoul'
        best = max(best, 44 if any(w.startswith(q) for w in prim) else 26)
    eq = _equipment_for(q)
    if eq and equip == eq:
        best = max(best, 40)
    elif len(q) >= 3 and equip.startswith(q):
        best = max(best, 38)
    return best


def _slip_score(q, name_words, tag_words, prim, sec, equip):
    """A word that matched nothing exactly: does it match anything with one slip ('dumbell', 'sqaut', 'pulup')?"""
    if any(_close(q, w) for w in name_words):
        return 32
    if any(_close(q, w) for w in tag_words):
        return 26
    mus, eq = _slip_meanings(q)
    if prim & mus:
        return 24
    if equip in eq or _close(q, equip):
        return 22
    return 0


def score(e, query):
    """Relevance of one exercise to a search text: 0 = does not match, higher = better. Empty text matches everything (1)."""
    q_all = (query or "")[:MAX_CHARS]
    qs = words(q_all)[:MAX_WORDS]
    if not qs:
        return 1
    name = e.get("name", "")
    shown = e.get("title") or ""   # the person's own name for a library exercise: find it by either name
    name_words, name_sq = words(name) + (words(shown) if shown else []), _squash(name)
    shown_sq = _squash(shown)
    tag_words = [w for t in e.get("tags") or [] for w in words(t)]
    prim = set(e.get("primaryMuscles") or [])
    sec = set(e.get("secondaryMuscles") or [])
    equip = e.get("equipment") or "body only"
    total = 0
    for q in qs:
        s = _field_score(q, e, name_words, tag_words, prim, sec, equip) or _slip_score(q, name_words, tag_words, prim, sec, equip)
        if not s:
            break
        total += s
    else:
        q_sq = _squash(q_all)
        if q_sq in (name_sq, shown_sq):
            total += 300
        elif name_sq.startswith(q_sq) or (shown_sq and shown_sq.startswith(q_sq)):
            total += 120
        if all(q in name_words for q in qs):
            total += 50
        return total
    # not every word matched on its own: 'pushup' vs 'Push-Up' still fits when the letters line up without spaces
    q_sq = _squash(q_all)
    if len(q_sq) >= 4 and (q_sq in name_sq or _stem(q_sq) in name_sq):
        return 60 + (200 if name_sq in (q_sq, _stem(q_sq)) else 0) + (60 if name_sq.startswith(q_sq) else 0)
    return 0


def rank(exercises, query):
    """The exercises that fit `query`, best first, ties A to Z. An empty query gives them all A to Z."""
    scored = [(score(e, query), e) for e in exercises]
    scored = [(s, e) for s, e in scored if s > 0]
    return [e for s, e in sorted(scored, key=lambda p: (-p[0], p[1].get("name", "").lower()))]
