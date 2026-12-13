"""Cutting a video into moves: pure cut logic always; the ffmpeg parts only when ffmpeg is installed."""
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bodysync.core import segmenter as sg  # noqa: E402

# --- pure logic ---
assert sg.segments([4, 8], 12) == [(0.0, 4), (4, 8), (8, 12.0)]
assert sg.segments([], 5) == [(0.0, 5.0)] and sg.segments([0, 5, 99, -1], 5) == [(0.0, 5.0)]
assert sg.join([4, 8], 0) == [8] and sg.join([4, 8], 5) == [4, 8]
assert sg.split([], 10, 0) == [5.0]
assert sg.split([], 1.5, 0) == [] and sg.split([5], 10, 0) == [2.5, 5]      # halves must stay >= 1 s
assert len(sg.segments(sg.split(list(range(1, 20)), 40, 0), 40)) <= sg.MAX_MOVES
assert sg.stamp(83.4) == "1:23" and sg.stamp(5) == "0:05"
assert sg.sniff(b"\x00\x00\x00\x18ftypmp42") == "mp4" and sg.sniff(b"\x1a\x45\xdf\xa3....") == "webm"
assert sg.sniff(b"<html>hello") == "" and sg.sniff(b"MZ\x90\x00") == "" and sg.sniff(b"") == ""
assert sg.save_temp(b"not a video at all") == ""
assert sg.detect(np.zeros((10, sg.H, sg.W, 3), np.uint8)) == []                   # too short to cut
assert sg.detect(np.full((200, sg.H, sg.W, 3), 90, np.uint8)) == []              # a still picture: nothing to find

# --- title cards / talking / intro montages are suggested as "not a move" (pure, on made-up pictures) ---
rng = np.random.default_rng(1)
room = np.full((12 * 60, sg.H, sg.W, 3), 90, np.uint8)                         # 60 s in the usual room ...
room += rng.integers(0, 6, room.shape, dtype=np.uint8)                         # (a little noise)
room[:12 * 5] = 230                                                            # ... but the first 5 s are a bright title card
off = sg.off_scene(room)
assert off[:60].all() and not off[70:].any()                                    # the card is off-scene, the room is not
c = sg.with_scene_edges([], off)
assert len(c) == 1 and abs(c[0] - 5.0) < 0.2                                    # cut exactly where the card ends
segs = sg.segments(c, 60)
why = sg.flag_parts(segs, off, long=True, at_start=True)
assert why[0] == sg.SKIP_SCENE and why[1] == ""
assert sg.merge_skipped(c, 60, why)[1] == {(0.0, round(c[0], 2)): sg.SKIP_SCENE}
assert not sg.off_scene(np.full((200, sg.H, sg.W, 3), 90, np.uint8)).any()     # one steady scene: nothing flagged
half = np.concatenate([np.full((120, sg.H, sg.W, 3), 40, np.uint8), np.full((120, sg.H, sg.W, 3), 200, np.uint8)])
assert not sg.off_scene(half).any()                                            # two equal scenes: no "usual", so no flags
assert not sg.off_scene(np.zeros((0, sg.H, sg.W, 3), np.uint8)).size           # empty: no crash
# several flagged parts in a row become ONE card; a good part keeps its cuts
cuts2, skip2 = sg.merge_skipped([5, 9, 14, 40], 60, [sg.SKIP_SHORT, sg.SKIP_SCENE, sg.SKIP_SHORT, "", ""])
assert cuts2 == [14, 40] and list(skip2.values()) == [sg.SKIP_SCENE] and list(skip2)[0] == (0.0, 14.0), (cuts2, skip2)
# a short preview shot between two title cards belongs to the intro; at the start of a LATER look it does not
two = sg.flag_parts([(0, 5), (5, 11), (11, 16), (16, 60)], np.array([True] * 60 + [False] * 72 + [True] * 60 + [False] * 528), long=True)
assert two[:3] == [sg.SKIP_SCENE] * 3 and two[3] == "", two
lone = sg.flag_parts([(0, 8), (8, 20)], np.array([False] * 96 + [True] * 144), long=True, at_start=False)
assert lone[0] == "" , lone                                                    # a real move is not swallowed just because it is first
# a long video is not shredded into dozens of pieces: cuts are at least LONG_MIN_GAP apart (quick clips keep their 1 s)
busy = np.concatenate([np.full((48, sg.H, sg.W, 3), int(rng.integers(30, 220)), np.uint8) +
                       rng.integers(0, 20, (48, sg.H, sg.W, 3), dtype=np.uint8) for _ in range(30)])    # a new picture every 4 s, 120 s
gaps = np.diff(sg.detect(busy))
assert len(gaps) and gaps.min() >= sg.LONG_MIN_GAP - 0.2, gaps

if not sg.available():
    print("ffmpeg not installed: skipped the video checks\nall passed"); raise SystemExit

# --- synthetic workout videos (drawn stick figures with captions; the same maker as the trial) ---
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "experiments" / "segment_trial"))
import gen  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="bs_test_"))


def make(name, seg, n, case="B", seed=2):
    gen.SEG, gen.N = seg, n
    gen.make(case, seed, str(tmp / name))
    return str(tmp / name)


a = Path(make("a.mp4", 4.0, 5))                                                   # five 4 s moves, cuts at 4 8 12 16
assert abs(sg.duration(str(a)) - 20) < 0.5 and sg.duration(str(tmp / "missing.mp4")) == 0.0
cuts = sg.detect(sg.load_frames(str(a)))
assert len(cuts) == 4 and all(abs(c - 4 * (i + 1)) < 0.7 for i, c in enumerate(cuts)), cuts

assert sg.detect(sg.load_frames(make("one.mp4", 10.0, 1))) == []                  # one long move: no cuts
assert sg.detect(sg.load_frames(make("one2.mp4", 5.0, 1, "C"))) == []             # ... also with no caption

short = sg.detect(sg.load_frames(make("short.mp4", 1.5, 8)))                      # 1.5 s moves in a 12 s clip
assert len(short) >= 6 and all(abs(c / 1.5 - round(c / 1.5)) < 0.35 for c in short), short

gif = sg.clip_gif(str(a), 4, 8)
assert gif[:6] in (b"GIF89a", b"GIF87a") and len(gif) < 900_000
assert sg.clip_gif(str(tmp / "missing.mp4"), 0, 3) == b""

d = sg.save_temp(a.read_bytes()); assert d.endswith(".mp4") and Path(d).exists(); sg.discard(d); sg.discard(d)
assert not Path(d).exists()

# a long video: the look can start anywhere (load_frames start=), so nothing past the first 3 minutes is out of reach
two = tmp / "two.mp4"      # 4 s red, then 4 s blue
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=64x112:d=4:r=12", "-f", "lavfi", "-i",
                "color=c=blue:s=64x112:d=4:r=12", "-filter_complex", "[0][1]concat=n=2:v=1:a=0", "-pix_fmt", "yuv420p", str(two)], check=True)
first, later = sg.load_frames(str(two)), sg.load_frames(str(two), start=4)
assert first[0, 0, 0, 0] > 150 and later[0, 0, 0, 2] > 150 and later[0, 0, 0, 0] < 80      # red at the start, blue from 4 s
assert 40 <= len(later) <= 52 and len(sg.load_frames(str(two), start=100)) == 0           # past the end: nothing, no crash
assert len(sg.load_frames(str(two), start=-5)) == len(first)                              # a negative start is just the start
# the copy the browser plays: already H.264 -> only re-wrapped; anything else -> converted; always plays
h264 = tmp / "h.mp4"
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=160x90:d=2:r=12", "-pix_fmt", "yuv420p",
                "-c:v", "libx264", str(h264)], check=True)
assert sg.codecs(str(h264))[0].startswith("h264/") and sg.codecs(str(tmp / "missing.mp4")) == ("", "")
out = tmp / "p.mp4"
assert sg.player_copy(str(h264), str(out)) and sg.codecs(str(out))[0].startswith("h264/yuv420p") and abs(sg.duration(str(out)) - 2) < 0.3
assert not sg.player_copy(str(tmp / "missing.mp4"), str(tmp / "q.mp4"))
vp9 = tmp / "v.webm"                                                           # not H.264: must be converted to something every browser plays
if subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=160x90:d=2:r=12", "-c:v", "libvpx", str(vp9)]).returncode == 0:
    out2 = tmp / "p2.mp4"
    assert sg.player_copy(str(vp9), str(out2)) and sg.codecs(str(out2))[0].startswith("h264/yuv420p")

# every kind of video file we accept ends up as a copy every browser plays (8-bit H.264 + AAC), and is recognised by its first bytes
# (the file's own name is never trusted). Formats whose encoder this ffmpeg lacks are skipped, not failed.
FORMATS = [("a.mkv", ["-c:v", "libx264", "-c:a", "aac"], "webm"), ("a.avi", ["-c:v", "mpeg4", "-c:a", "mp3"], "avi"),
           ("a.mpg", ["-c:v", "mpeg2video", "-c:a", "mp2"], "mpeg"), ("a.flv", ["-c:v", "libx264", "-c:a", "aac"], "flv"),
           ("a.3gp", ["-c:v", "libx264", "-c:a", "aac"], "mp4"), ("a10.mp4", ["-c:v", "libx264", "-pix_fmt", "yuv420p10le", "-c:a", "aac"], "mp4"),
           ("a.mov", ["-c:v", "libx265", "-tag:v", "hvc1", "-c:a", "aac"], "mp4")]
made = 0
for fname, enc, kind in FORMATS:
    f = tmp / fname
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=160x90:d=2:r=12", "-f", "lavfi", "-i",
                        "sine=d=2", *enc, "-shortest", str(f)], capture_output=True)
    if r.returncode:
        continue
    made += 1
    assert sg.sniff(f.read_bytes()[:16]) == kind, (fname, sg.sniff(f.read_bytes()[:16]))
    o = tmp / ("o_" + fname + ".mp4")
    assert sg.player_copy(str(f), str(o)), fname
    v, a_ = sg.codecs(str(o))
    assert v == "h264/yuv420p" and a_.startswith("aac") and abs(sg.duration(str(o)) - 2) < 0.4, (fname, v, a_)     # 10-bit becomes 8-bit
assert made >= 4, made
for junk in (b"", b"abc", b"\x00" * 16, b"<html>not a video</html>", b"RIFF\x00\x00\x00\x00WAVEfmt "):
    assert sg.sniff(junk) == "", junk

# suggestions over the WHOLE video, looked at one window at a time: a 40 s video of ten 4 s moves, looked at in 30 s windows (two overlapping looks), gives
# the same moves a single look would (every 4 s), also where a window boundary falls near a cut (window edges are overlapped)
ten = Path(make("ten.mp4", 4.0, 10))
seen = []
good, left = sg.suggest(str(ten), sg.duration(str(ten)), window=30, progress=lambda k, n, t: seen.append((k, n, round(t))))
assert len(seen) >= 2 and seen[0][0] == 0 and all(n == seen[0][1] for _, n, _ in seen)     # several looks, progress reported
assert all(x < y for x, y in good) and good == sorted(good) and len(good) <= sg.MAX_SUGGEST
assert all(abs(x / 4 - round(x / 4)) < 0.4 for x, _ in good) and len(good) >= 8, (good, left)   # parts start on the 4 s moves
assert good[0][0] < 1 and good[-1][1] > 38                                                  # from the start to the end: nothing dropped
assert sg.suggest(str(tmp / "missing.mp4"), 10)[0] in ([], [(0.0, 10.0)])                  # an unreadable file: no crash
print("all passed")
