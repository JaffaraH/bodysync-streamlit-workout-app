"""Cut a workout video into single moves. No AI, no network: numpy + ffmpeg on a file the person gave us.

How it finds the cuts (trial and numbers: experiments/segment_trial/README.md):
  1. Read the video at 12 pictures a second, shrunk to 64x112 (ffmpeg).
  2. Compare every moment with every other moment (a "self-similarity matrix"). Repeating motion (reps) looks like
     itself, so it is ignored; a new move or a changed caption looks different and shows up as a sustained change.
     (Foote 2000, a classic segmentation method.)
  3. Score three regions separately so a changed caption is not drowned out by a body that keeps moving:
     the body area, the top strip and the bottom strip (where captions usually sit).
  4. Keep the strongest peaks that are at least MIN_GAP seconds apart.

Everything that touches ffmpeg runs with a timeout and a file-only protocol whitelist (a video container must not be
able to make ffmpeg open network addresses). The pure parts (cuts, join, split) are tested without ffmpeg.
"""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

FPS = 12               # analysis pictures per second
W, H = 64, 112         # analysis size
BAND = 20              # rows of the top and bottom caption strips
MIN_GAP = 1.0          # seconds: shortest move we will suggest
MIN_Z = 2.0            # how far above the video's own "normal" a change must be (robust z-score)
STRIP_WEIGHT = 0.35     # strips also see legs and heads, so their score counts for less than the body's
MIN_STRENGTH = 0.08    # and a floor on the raw change, so a video with no real change never gets a cut
SHORT_CLIP = 16       # seconds: up to this long a video is assumed to hold quick moves
MAX_SECONDS = 180      # longer videos are cut off here (analysis time and storage)
MAX_MOVES = 20
LONG_SECONDS = 60      # a look at more than this is a full class or reel, not one quick clip
LONG_MIN_GAP = 10.0    # ... where a move is never shorter than this (the 1 s of a quick clip would shred a class into dozens of pieces)
MIN_MOVE = 6.0         # ... and a part shorter than this is not offered as a move (title flashes, preview montages)
OFF_FLOOR = 0.06       # a picture this far from the video's usual picture (0..1 of full brightness) is "not the main scene"
TRAILER = 12.0        # a preview shot shorter than this, between title cards, is part of the intro
OFF_SHARE = 0.4        # a part is flagged when at least this share of it is not the main scene
CLIP_SECONDS = 6       # a move's looping preview is at most this long
_TIMEOUT = 90
_SAFE = ["-protocol_whitelist", "file,pipe"]   # before -i: never open network addresses named inside a file


def available():
    """True when ffmpeg and ffprobe are installed (the hosted app gets them from packages.txt)."""
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def sniff(data):
    """File type from its first bytes, so a renamed file is not trusted. 'mp4' (also mov, m4v, 3gp), 'webm' (also mkv), 'avi',
    'mpeg', 'flv', or '' when it is not a video container we read. ffmpeg decodes what is inside; the browser never sees it
    (the player gets a converted copy)."""
    if data[4:8] == b"ftyp":
        return "mp4"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "webm"
    if data[:4] == b"RIFF" and data[8:12] == b"AVI ":
        return "avi"
    if data[:4] in (b"\x00\x00\x01\xba", b"\x00\x00\x01\xb3"):
        return "mpeg"
    if data[:4] == b"FLV\x01":
        return "flv"
    return ""


# --- pure logic (tested) -------------------------------------------------------------------------------
def foote(feat, L=8):
    """Novelty per moment: high where the last ~0.7 s looks like itself, the next ~0.7 s looks like itself and the
    two look unlike each other. Returns (robust z-score, strength). Strength is the raw change, 0..1."""
    f = feat - feat.mean(0)
    f = f / (np.linalg.norm(f, axis=1, keepdims=True) + 1e-9)
    S = f @ f.T
    x = np.arange(-L, L) + 0.5
    g = np.exp(-0.5 * x ** 2 / (L / 2) ** 2)
    K = np.outer(g, g) * np.sign(np.outer(x, x))
    n = len(f)
    nov = np.zeros(n)
    for i in range(L, n - L):
        nov[i] = (S[i - L:i + L, i - L:i + L] * K).sum()
    nov /= np.abs(K).sum()
    mid = nov[L:n - L] if n > 2 * L else nov
    med = np.median(mid)
    mad = np.median(np.abs(mid - med)) * 1.4826 + 1e-3   # the floor stops a perfectly still video from exploding
    return (nov - med) / mad, nov


def _blocks(a):
    """4x4 block means of every picture -> one feature row per moment."""
    n, h, w, _ = a.shape
    h, w = h // 4 * 4, w // 4 * 4
    return a[:, :h, :w].reshape(n, h // 4, 4, w // 4, 4, 3).mean((2, 4)).reshape(n, -1)


def detect(frames, fps=FPS, min_gap=MIN_GAP, max_cuts=MAX_MOVES - 1):
    """Cut times in seconds, in order. frames: uint8 array (n, H, W, 3). Never more than max_cuts."""
    a = frames.astype(np.float32)
    n = len(a)
    if n < 4 * 8:  # under ~2.7 s there is nothing to cut
        return []
    regions = [a[:, BAND:H - BAND], a[:, :BAND], a[:, H - BAND:]]   # body, top strip, bottom strip
    z = np.full(n, -9.0)
    raw = np.zeros(n)
    # Short clips hold short moves, so they get a short look-around window (0.7 s); longer videos get 1 s, which ignores
    # the repeating motion inside a move better. Measured: experiments/segment_trial/README.md.
    L = 8 if n / fps <= SHORT_CLIP else 12
    for k, r in enumerate(regions):
        zr, nr = foote(_blocks(r), L)
        w = 1.0 if k == 0 else STRIP_WEIGHT
        z = np.maximum(z, zr * w)
        raw = np.maximum(raw, nr * w)
    gap = max(min_gap, 2 * L / fps)   # one change makes a wide bump; keep only its top
    if n / fps > LONG_SECONDS:
        gap = max(gap, LONG_MIN_GAP)  # a full class: moves are long, so ignore the small changes inside one
    ok = (z >= MIN_Z) & (raw >= MIN_STRENGTH)
    picked = []
    for i in sorted(np.flatnonzero(ok), key=lambda k: -z[k]):   # strongest first
        if len(picked) >= max_cuts:
            break
        if all(abs(i - j) / fps >= gap for j in picked):
            picked.append(i)
    return sorted(round(i / fps, 2) for i in picked)


def segments(cuts, duration):
    """[(start, end), ...] from cut times and the video length. Cuts outside (0, duration) are ignored."""
    edges = [0.0] + sorted({c for c in cuts if 0 < c < duration}) + [float(duration)]
    return [(a, b) for a, b in zip(edges, edges[1:]) if b - a > 0.05]


def usual_picture(path):
    """The video's usual picture (per-pixel median of pictures sampled across the WHOLE video, about one every 5 s, from key
    frames only so it is quick). Taken over the whole video so that a window that is mostly talking still knows what the
    workout looks like. None when it can't be read."""
    try:
        r = _run(["ffmpeg", "-loglevel", "error", *_SAFE, "-skip_frame", "nokey", "-i", path, "-an",
                  "-vf", f"fps=1/5,scale={W}:{H}", "-frames:v", "400", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
    except (subprocess.TimeoutExpired, OSError):
        return None
    n = len(r.stdout) // (W * H * 3)
    if n < 3:
        return None
    return np.median(np.frombuffer(r.stdout[:n * W * H * 3], np.uint8).reshape(n, H, W, 3).astype(np.float32), axis=0)


def off_scene(frames, usual=None):
    """True for every picture that is far from the video's usual picture. Title cards, a logo screen, an ad, a talking
    stretch or a different room stand out; the person moving in the usual room does not. `usual` comes from
    usual_picture(); without it the window's own median is used, and then nothing is flagged when no picture dominates
    (so a video made of several equal scenes is never wrongly flagged)."""
    n = len(frames)
    if n == 0:
        return np.zeros(0, bool)
    own = usual is None
    if own:
        usual = np.median(frames[:: max(1, n // 300)].astype(np.float32), axis=0)
    d = np.concatenate([np.abs(frames[i:i + 200].astype(np.float32) - usual).mean(axis=(1, 2, 3)) / 255
                        for i in range(0, n, 200)])
    off = d > max(OFF_FLOOR, 5 * float(np.median(d)) if own else OFF_FLOOR)
    return off if not own or off.mean() < 0.4 else np.zeros(n, bool)


def with_scene_edges(cuts, off, fps=FPS, min_run=1.0):
    """Cuts plus a cut wherever a run of 'not the main scene' pictures (at least min_run seconds) begins or ends, so a
    title card is a part of its own. A detected cut within 2 s of such an edge is dropped in its favour."""
    edges, start = [], None
    for i, o in enumerate(list(off) + [False]):
        if o and start is None:
            start = i
        elif not o and start is not None:
            if (i - start) / fps >= min_run:
                edges += [start / fps, i / fps]
            start = None
    edges = [round(e, 2) for e in edges if 0 < e < len(off) / fps - 0.05]
    return sorted(set([c for c in cuts if all(abs(c - e) >= 2.0 for e in edges)] + edges))


SKIP_SCENE = "Looks like a title card or a different scene, not a move"
SKIP_SHORT = "Too short to be a move"


def flag_parts(segs, off, fps=FPS, long=False, at_start=False):
    """For each (start, end) part, '' when it can be a move, or the reason it probably is not (SKIP_SCENE, SKIP_SHORT).
    Only a suggestion: the person can tick any of them. The too-short rule applies to long videos only. at_start says this
    look begins at the very start of the video (where an intro montage can be)."""
    out = []
    for a, b in segs:
        i, j = int(a * fps), max(int(b * fps), int(a * fps) + 1)
        share = float(off[i:j].mean()) if len(off) >= j and j > i else 0.0
        out.append(SKIP_SCENE if share >= OFF_SHARE else SKIP_SHORT if long and b - a < MIN_MOVE else "")
    # A short preview shot squeezed between title cards (or between the video's start and one) belongs to the intro too.
    for k, (a, b) in enumerate(segs):
        if not out[k] and b - a < TRAILER:
            before = (k == 0 and at_start) or (k > 0 and out[k - 1] == SKIP_SCENE)
            after = k < len(segs) - 1 and out[k + 1] == SKIP_SCENE
            if before and after:
                out[k] = SKIP_SCENE
    return out


def merge_skipped(cuts, duration, reasons):
    """Fold each run of neighbouring flagged parts into one (so an intro made of seven flashes is ONE unticked card).
    reasons is flag_parts() for segments(cuts, duration). Returns (new cuts, {(start, end): reason} for the flagged parts)."""
    segs = segments(cuts, duration)
    keep, skip, run = [], {}, []

    def close():
        if run:
            why = SKIP_SCENE if SKIP_SCENE in [r for _, r in run] else run[0][1]
            skip[(round(run[0][0][0], 2), round(run[-1][0][1], 2))] = why
            run.clear()

    for k, (g, why) in enumerate(zip(segs, reasons)):
        if why:
            run.append((g, why))
        else:
            close()
        if k and not (why and reasons[k - 1]):
            keep.append(g[0])       # a cut stays unless it sits between two flagged parts
    close()
    return sorted(c for c in keep if 0 < c < duration), skip


def join(cuts, i):
    """Remove the cut after segment i (it and the next one become one move)."""
    cuts = sorted(cuts)
    return cuts[:i] + cuts[i + 1:] if 0 <= i < len(cuts) else cuts


def split(cuts, duration, i, min_len=1.0):
    """Add a cut in the middle of segment i. Unchanged when either half would be shorter than min_len."""
    segs = segments(cuts, duration)
    if not 0 <= i < len(segs):
        return sorted(cuts)
    a, b = segs[i]
    if b - a < 2 * min_len or len(segs) >= MAX_MOVES:
        return sorted(cuts)
    return sorted(set(cuts) | {round((a + b) / 2, 2)})


def stamp(seconds):
    """83.4 -> '1:23'"""
    s = int(seconds)
    return f"{s // 60}:{s % 60:02d}"


# --- ffmpeg (needs the real program; tested when it is installed) ---------------------------------------
def _run(args, **kw):
    return subprocess.run(args, capture_output=True, timeout=_TIMEOUT, **kw)


def save_temp(data):
    """Write the upload to a private temp file with the right extension. Returns its path, or '' if it isn't a video."""
    kind = sniff(data[:16])
    if not kind:
        return ""
    fd = tempfile.NamedTemporaryFile(prefix="bodysync_", suffix=f".{kind}", delete=False)
    with fd:
        fd.write(data)
    return fd.name


def discard(path):
    """Delete the temp video. Safe to call twice."""
    if path:
        Path(path).unlink(missing_ok=True)


def duration(path):
    """Length in seconds, or 0.0 when ffprobe can't read the file."""
    try:
        r = _run(["ffprobe", *_SAFE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], text=True)
        return max(0.0, float(r.stdout.strip()))
    except (ValueError, subprocess.TimeoutExpired, OSError):
        return 0.0


def codecs(path):
    """('h264', 'aac') style names of the first video and audio streams ('' when missing or unreadable)."""
    out = {"video": "", "audio": ""}
    try:
        r = _run(["ffprobe", *_SAFE, "-v", "error", "-show_entries", "stream=codec_type,codec_name,pix_fmt", "-of", "json", path], text=True)
        for st in json.loads(r.stdout).get("streams", []):
            if st.get("codec_type") in out and not out[st["codec_type"]]:
                out[st["codec_type"]] = st.get("codec_name", "") + ("/" + st["pix_fmt"] if st.get("pix_fmt") else "")
    except (ValueError, subprocess.TimeoutExpired, OSError):
        pass
    return out["video"], out["audio"]


PLAYER_TIMEOUT = 900   # seconds a conversion for the player may take (a long phone video in a different format)


def player_copy(path, out):
    """Write a copy of the video that EVERY browser can play: H.264 video + AAC sound, with the index at the front so it
    starts playing before it is all downloaded. A file that is already H.264/AAC is only re-wrapped (about a second); a phone's
    HEVC .mov, a VP9 .webm and the like are converted (capped at 720 p high, so also smaller). Returns True when `out` was made."""
    video, audio = codecs(path)
    ok = video in ("h264/yuv420p", "h264/yuvj420p") and audio.split("/")[0] in ("", "aac", "mp3")   # 8-bit only: 10-bit H.264 won't play
    cmd = ["ffmpeg", "-loglevel", "error", "-y", *_SAFE, "-i", path, "-map", "0:v:0", "-map", "0:a:0?"]
    cmd += ["-c", "copy"] if ok else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p",
                                      "-vf", "scale=-2:'min(720,ih)'", "-c:a", "aac", "-b:a", "96k"]
    try:
        r = subprocess.run([*cmd, "-movflags", "+faststart", out], capture_output=True, timeout=PLAYER_TIMEOUT)
    except (subprocess.TimeoutExpired, OSError):
        return False
    return r.returncode == 0 and Path(out).exists() and Path(out).stat().st_size > 0


def load_frames(path, start=0, length=MAX_SECONDS):
    """The video as small pictures, uint8 (n, H, W, 3), `length` seconds of it starting at `start` seconds. Empty when it
    can't be read."""
    try:
        r = _run(["ffmpeg", "-loglevel", "error", *_SAFE, *(["-ss", f"{max(0.0, start):.2f}"] if start else []),
                  "-t", str(length), "-i", path, "-an",
                  "-vf", f"fps={FPS},scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
    except (subprocess.TimeoutExpired, OSError):
        return np.zeros((0, H, W, 3), np.uint8)
    n = len(r.stdout) // (W * H * 3)
    return np.frombuffer(r.stdout[:n * W * H * 3], np.uint8).reshape(n, H, W, 3)


def clip_gif(path, start, end, maxlen=None):
    """One move as a small looping GIF (bytes), at most `maxlen` (default CLIP_SECONDS) long. b'' when it can't be made."""
    length = max(0.5, min(end - start, maxlen or CLIP_SECONDS))
    vf = "fps=10,scale=240:-2:flags=lanczos,split[a][b];[a]palettegen=max_colors=64[p];[b][p]paletteuse"
    try:
        r = _run(["ffmpeg", "-loglevel", "error", *_SAFE, "-ss", f"{start:.2f}", "-t", f"{length:.2f}", "-i", path, "-an",
                  "-vf", vf, "-loop", "0", "-f", "gif", "-"])
    except (subprocess.TimeoutExpired, OSError):
        return b""
    return r.stdout if r.returncode == 0 else b""


# --- suggestions for the whole video ---------------------------------------------------------------------
MAX_SUGGEST = MAX_MOVES   # at most this many suggested moves (the player keeps this many marks; the person can swap them)
EDGE = 3.0             # seconds at each end of a look that are not trusted for cuts (the next look covers them)


def suggest(path, full, window=MAX_SECONDS, progress=None):
    """Suggest where the moves are in the WHOLE video (any length), as ([(start, end), ...], [(start, end, why), ...]):
    the parts that look like moves, and the parts left out (title cards, intros, talking stretches) with the reason.
    It looks at the video one `window` at a time (a little overlapping, so a move is not cut at a window's edge), then joins
    what it found. It is a starting point for the person to correct, not an answer: on one unbroken take with no change of
    picture it will miss moves. progress(k, n, start_seconds) is called before each look."""
    usual = usual_picture(path)
    off = np.zeros(int(full * FPS) + FPS, bool)
    window = min(window, full)
    step = max(window - 2 * EDGE, 1.0)
    starts = [0.0]
    while starts[-1] + window < full - 0.5:
        starts.append(starts[-1] + step)
    starts[-1] = max(0.0, full - window)          # the last look is a full window too: a short one finds cuts that are not there
    # Each look answers only for the stretch up to the middle of its overlap with the next one, so no cut is found twice
    edges = [0.0] + [(starts[k + 1] + starts[k] + window) / 2 for k in range(len(starts) - 1)] + [full + 1]
    raw = []
    for k, st in enumerate(starts):
        if progress:
            progress(k, len(starts), st)
        frames = load_frames(path, st, window)
        if not len(frames):
            continue
        i0 = int(round(st * FPS))
        o = off_scene(frames, usual)
        off[i0:i0 + len(o)] |= o[:len(off) - i0]
        raw += [st + c for c in detect(frames) if edges[k] <= st + c < edges[k + 1]]
    off = off[:int(full * FPS)]
    gap = LONG_MIN_GAP if full > LONG_SECONDS else MIN_GAP
    while True:                                   # join the looks: keep a cut only if it is far enough from the one before
        cuts = []
        for c in sorted(raw):
            if not cuts or c - cuts[-1] >= gap:
                cuts.append(round(c, 2))
        cuts = with_scene_edges(cuts, off)
        segs = segments(cuts, full)
        why = flag_parts(segs, off, long=full > LONG_SECONDS, at_start=True)
        cuts, skip = merge_skipped(cuts, full, why)
        good = [g for g in segments(cuts, full) if (round(g[0], 2), round(g[1], 2)) not in skip]
        if len(good) <= MAX_SUGGEST or gap > full:
            break
        gap *= 1.5                                # too many: ask for longer moves until the list is a sensible size
    left_out = [(a, b, why) for (a, b), why in sorted(skip.items())]
    return good[:MAX_SUGGEST], left_out
