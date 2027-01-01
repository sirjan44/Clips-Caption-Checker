"""Finds disclaimer pages and branded outros, whose text is not captions.

A disclaimer is a page full of text, anywhere in the clip. An outro is a flat graphic with lettering
that the clip ends on. When in doubt nothing is skipped, so a real caption is never lost."""
import subprocess
from dataclasses import dataclass

import cv2
import numpy as np

from .checks import key
from .video import WORK_W, ffmpeg_exe, frame_at

RATE = 10               # small frames looked at per second
LONGEST = 15            # seconds; a longer flat ending is not an outro
PAGE_LINES = 12         # text lines that make a page; footage with captions, signs and logos has up to 7
FLAT = .68              # share of the frame in one colour: outros .72 and up, footage .66 and below
EDGE = .5               # while the outro animates in, it can be a little less flat
DISCLAIMER, OUTRO = "Disclaimer", "Branded outro"


@dataclass
class Screen:
    kind: str
    start: float
    end: float


def find(info, caps, reader, bands):
    flat = _flatness(info.path)
    found, length = [], info.duration
    last = _text_rows(reader, info, length - .4)
    start = _start(flat, length)
    if start is not None:
        if len(last) >= PAGE_LINES:
            found.append(Screen(DISCLAIMER, start, length))
        elif np.median(flat[-RATE:]) >= FLAT and sum(not any(a <= y <= b for a, b in bands.values()) for y in last) >= 2:
            found.append(Screen(OUTRO, start, length))
    # A page of text elsewhere in the clip shows up as a caption with many lines.
    for c in caps:
        if len(c.reading.lines) >= 3 and not any(s.start <= c.mid <= s.end for s in found) \
                and len(_text_rows(reader, info, c.mid)) >= PAGE_LINES:
            found.append(Screen(DISCLAIMER, c.start, c.end))
    return sorted(found, key=lambda s: s.start)


def split(caps, screens, heard):
    """Captions to check, and the screens that are really skipped. An outro whose text is spoken
    may hold real captions, so it is checked after all."""
    used = []
    for s in screens:
        inside = [key(w) for c in caps if _inside(c, s) for w in c.check_text.split() if key(w)]
        said = {key(h.text) for h in heard if h.end > s.start - .5}
        if s.kind == OUTRO and inside and sum(w in said for w in inside) >= .6 * len(inside):
            continue
        used.append(s)
    return [c for c in caps if not any(_inside(c, s) for s in used)], used


def _inside(c, s):
    return c.start >= s.start - .15 and c.start < s.end


def _flatness(path):
    """For every moment, the share of the frame that has its most common colour."""
    w, h = 108, 192
    r = subprocess.run([ffmpeg_exe(), "-v", "error", "-i", str(path), "-vf", f"fps={RATE},scale={w}:{h}:flags=area",
                        "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True)
    frames = np.frombuffer(r.stdout[:len(r.stdout) // (w * h * 3) * w * h * 3], np.uint8).reshape(-1, h, w, 3)
    if not len(frames):
        raise RuntimeError("could not read this file as a video")
    out = []
    for f in frames:
        q = (f // 24).astype(np.int32)
        q = q[..., 0] * 121 + q[..., 1] * 11 + q[..., 2]
        common = np.median(f[q == np.bincount(q.ravel()).argmax()], axis=0)
        out.append(float((np.abs(f.astype(np.int16) - common).max(axis=2) <= 26).mean()))
    return np.array(out)


def _start(flat, length):
    """When the flat ending begins, or None if the clip ends on ordinary footage."""
    body = flat[:-LONGEST * RATE]
    edge = max(EDGE, np.percentile(body, 95) + .06) if len(body) >= RATE else EDGE      # dark footage is flat too
    i = len(flat)
    while i:
        if flat[i - 1] >= edge:
            i -= 1
            continue
        # A dip of up to 0.3 s between two flat stretches is the lettering popping in.
        gap = next((n for n in range(1, 4) if i - n >= RATE // 2 and (flat[i - n - RATE // 2:i - n] >= edge).all()), 0)
        if not gap:
            break
        i -= gap
    if not .5 * RATE <= len(flat) - i <= LONGEST * RATE:
        return None
    before = flat[max(0, i - 2 * RATE):i]
    if len(before) and np.median(flat[i:]) - np.median(before) < .15:
        return None                          # no clear change of scene
    return min(i / RATE, length)


def _text_rows(reader, info, t):
    """The height of each line of text in one frame, as a share of the frame."""
    f = frame_at(info.path, t)
    if f is None:
        return []
    f = cv2.resize(f, (WORK_W, info.work_h))
    rows, size = [], 480
    for y in range(0, len(f), size):
        part = f[y:y + size]
        if len(part) >= 100:
            rows += [(y + (b[1] + b[3]) / 2) / len(f) for b in reader.detect(part)]
    rows.sort()
    return [y for i, y in enumerate(rows) if not i or y - rows[i - 1] > .008]      # words side by side count once
