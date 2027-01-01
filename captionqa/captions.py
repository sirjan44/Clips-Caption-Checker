"""Turns sampled frames into timed captions."""
from collections import Counter
from dataclasses import dataclass, field

import numpy as np
from rapidfuzz import fuzz

from .reader import Reading, changed, letter_mask, letters
from .video import sample_bands, sample_frames


@dataclass
class Caption:
    n: int
    start: float
    end: float
    text: str                # what is shown on screen
    raw: str                 # what OCR first returned
    conf: float
    band: str
    sure: bool               # visible gaps between letters could be checked
    reading: Reading
    image: np.ndarray        # darkest value of each pixel over the caption's frames
    mid: float               # a good moment for the screenshot
    others: dict = field(default_factory=dict)


@dataclass
class _Seen:
    t0: float
    t1: float
    frames: int
    reading: Reading
    image: np.ndarray
    mask: np.ndarray
    bright: bool = True


def _box_mask(s):
    m = np.zeros_like(s.mask)
    for l in s.reading.lines:
        x0, y0, x1, y1 = l.box
        m[y0:y1, x0:x1] = s.mask[y0:y1, x0:x1]
    return m


def _same(a, b):
    """Two readings of one caption? Letters must overlap on screen as well as in text."""
    ta, tb = letters(a.reading.text), letters(b.reading.text)
    if ta == tb:
        return True
    if fuzz.ratio(ta, tb) < 60:
        return False
    A, B = _box_mask(a), _box_mask(b)
    inter = np.logical_and(A, B).sum()
    return inter / max(1, min(A.sum(), B.sum())) > .8 and inter / max(1, max(A.sum(), B.sum())) > .6


def _bright(img, mask):
    """Is the caption fully faded in? Dim frames would spoil the combined image."""
    px = img[mask > 0]
    return px.size and np.median(px.min(axis=1)) >= 245


def read_captions(info, reader, cfg, progress=None):
    cfg = {**cfg, "bands": find_bands(info, reader, cfg["bands"])}
    seen, stats = scan(info, reader, cfg, progress)
    return assemble(seen, stats, reader, 1 / cfg["sampling"]["frames_per_second"])


def find_bands(info, reader, bands):
    """The areas to read. Clients place captions at different heights, so a quick look through the
    clip adds an area wherever captions are found outside the usual ones."""
    bands = {k: tuple(v) for k, v in bands.items()}
    top, bottom, tall, step = .38, .92, 340, 250
    rate = min(1.5, 50 / max(1, info.duration))
    found = []                       # (height of the line in the frame, its text)
    for _, img in sample_frames(info, rate, top, bottom):
        here = {}
        for y in range(0, max(1, len(img) - 80), step):
            part = img[y:y + tall]
            if letter_mask(part)[1] == 0:
                continue
            for l in reader.read(part).lines:
                if l.box[1] > 2 and l.box[3] < len(part) - 2:             # not cut off by this piece
                    here[round((y + l.box[1]) / 20)] = (top + (y + (l.box[1] + l.box[3]) / 2) / info.work_h, letters(l.text))
        found += here.values()
    groups = []
    for y, text in sorted(f for f in found if not any(a + .02 <= f[0] <= b - .02 for a, b in bands.values())):
        if groups and y - groups[-1][-1][0] <= .02:
            groups[-1].append((y, text))
        else:
            groups.append([(y, text)])
    new = []
    for g in groups:
        # Captions keep changing; a logo or a sign does not.
        if len({t for _, t in g}) >= 3:
            a, b = g[0][0] - .05, g[-1][0] + .05
            if new and a <= new[-1][1]:
                new[-1][1] = b
            else:
                new.append([a, b])
    for n, (a, b) in enumerate(new):
        for k, (c, d) in list(bands.items()):       # two areas never read the same row
            if c < b and d > a:
                if (a + b) / 2 < (c + d) / 2:
                    c = max(c, b)
                else:
                    d = min(d, a)
                if d - c > .05:
                    bands[k] = (c, d)
                else:
                    a, b = min(a, c), max(b, d)
                    del bands[k]
        bands[f"found {n + 1}"] = (max(0, a), min(1, b))
    return bands


def scan(info, reader, cfg, progress=None):
    """Quick readings of every moment the caption changed."""
    rate = cfg["sampling"]["frames_per_second"]
    bands = {k: tuple(v) for k, v in cfg["bands"].items()}
    step = 1 / rate
    seen, cur = {k: [] for k in bands}, {k: None for k in bands}
    stats = Counter()
    for t, imgs in sample_bands(info, bands, rate):
        for k, img in imgs.items():
            stats["looked_at"] += 1
            mask, n = letter_mask(img)
            c = cur[k]
            if n == 0:
                cur[k] = None
                continue
            if c is not None and not changed(c.mask, mask):
                c.t1, c.frames = t + step, c.frames + 1
                stats["skipped"] += 1
                if _bright(img, c.mask):
                    if c.bright:
                        np.minimum(c.image, img, out=c.image)
                    else:               # so far only dim fade-in frames: start again
                        c.image, c.bright = img.copy(), True
                continue
            stats["read"] += 1
            img = img.copy()
            c = cur[k] = _Seen(t, t + step, 1, reader.read(img), img, mask, _bright(img, mask))
            if c.reading.lines:
                seen[k].append(c)
        if progress:
            progress(t)
    return seen, stats


def assemble(seen, stats, reader, step):
    """Merges the readings into captions and settles each one's final text."""
    groups = []
    for k, items in seen.items():
        last = None
        for s in items:
            if last and s.t0 - last[1][-1].t1 < step * 1.5 and _same(last[1][-1], s):
                last[1].append(s)
            else:
                last = (k, [s])
                groups.append(last)
    groups.sort(key=lambda g: g[1][0].t0)

    caps = []
    for k, g in groups:
        votes = Counter()
        for s in g:
            votes[letters(s.reading.text)] += s.frames * s.reading.conf
        best = max(votes, key=votes.get)
        good = [s for s in g if letters(s.reading.text) == best]
        pick = max(good, key=lambda s: (s.bright, s.frames, s.reading.conf))
        image = pick.image.copy()
        for s in good:     # same letters in the same place: combine
            if s is not pick and s.bright and _bright(s.image, _box_mask(pick)):
                np.minimum(image, s.image, out=image)
        lines = []
        for i, l in enumerate(pick.reading.lines):
            v = Counter()
            for s in g:
                if len(s.reading.lines) == len(pick.reading.lines):
                    v[s.reading.lines[i].text] += s.frames * s.reading.lines[i].conf
            lines.append(reader.finish(image, l, v))
        r = Reading(lines)
        others = Counter()
        for s in g:
            if s.reading.text != r.text:
                others[s.reading.text] += s.frames
        caps.append(Caption(0, g[0].t0, g[-1].t1, r.text, pick.reading.raw, pick.reading.conf, k,
                            r.sure, r, image, (pick.t0 + pick.t1) / 2, dict(others)))
    out = _drop_animation(caps, step, stats)
    for i, c in enumerate(out):
        c.n = i + 1
    return out, dict(stats)


def _drop_animation(caps, step, stats):
    """A one-frame reading that is a poor copy of its neighbour is a caption mid-animation."""
    out = []
    for i, c in enumerate(caps):
        if c.end - c.start < step * 1.5:
            near = [o for o in caps[max(0, i - 1):i + 2] if o is not c and
                    min(abs(o.start - c.end), abs(o.end - c.start)) < step * 1.5]
            a = letters(c.text)
            if any(o.end - o.start > c.end - c.start and len(a) > 2 and
                   fuzz.partial_ratio(letters(o.text), a) >= 80 for o in near):
                stats["animation_frames"] += 1
                continue
        out.append(c)
    return out
