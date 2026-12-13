"""'Watch and tap' for a YouTube video: the person plays it (fast, skipping the talking) and taps where each workout move
starts and ends. Returns those marks; nothing from the video is downloaded (it is YouTube's own embedded player).

The page itself is components/yt_marker/index.html (hand-written Streamlit component, no build step).
clean_marks() is the part that must be trusted: whatever the browser sends back is checked here before it is used.
"""
import re
from pathlib import Path

from bodysync.paths import ROOT

import streamlit.components.v1 as components

MAX_MARKS = 20
_SRC = re.compile(r"/(?:app/static/uploads|media)/[A-Za-z0-9_.-]+")   # the two places this app serves the person's own video from
_component = None   # created on first use, so importing this module (and testing it) needs no running app


def clean_marks(value, total=0):
    """The component's answer as a safe list of {'start', 'end'} whole seconds: numbers only, start < end, in time order,
    at most MAX_MARKS, and inside the video when its length (total, seconds) is known. Anything else is dropped."""
    out = []
    for m in value if isinstance(value, list) else []:
        try:
            a, b = int(m["start"]), int(m["end"])
        except (TypeError, ValueError, KeyError, OverflowError):
            continue
        if 0 <= a < b and (not total or b <= total):
            out.append({"start": a, "end": b})
    return sorted(out, key=lambda x: x["start"])[:MAX_MARKS]


def safe_src(src):
    """The address as given when it is one of this app's own video addresses, else '' (nothing else is ever played)."""
    return src if isinstance(src, str) and _SRC.fullmatch(src) else ""


def marker(video_id="", key="", marks=(), src="", fallback="", seed=0):
    """Draw the player with tap buttons for a YouTube video_id, OR for a video file served by this app (src, like
    '/media/x.mp4'; fallback is a second address to try if the first can't be played); returns the cleaned marks so far
    ([] until the person taps). A changed `seed` makes the player replace its list with `marks` (suggestions, pasted times, an
    undo); the same seed leaves the person's own taps alone."""
    global _component
    if _component is None:
        _component = components.declare_component("yt_marker", path=str(ROOT / "components" / "yt_marker"))
    return clean_marks(_component(video_id=video_id, src=safe_src(src), fallback=safe_src(fallback), marks=list(marks), seed=int(seed), key=key, default=[]))
