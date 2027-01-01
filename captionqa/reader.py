"""Reads centered white captions with RapidOCR.

What is stored is always what is *shown*. Nothing here looks at a dictionary, so
a real typo such as ALOT cannot be tidied away.
"""
import logging
import re
import sys
from collections import Counter
from dataclasses import dataclass, field

import cv2
import numpy as np
from rapidfuzz import fuzz

CX = 540                 # captions are centered; frames are 1080 wide
MIN_H, MAX_H = 30, 100   # caption letter height, px at 1080 wide
WORD_GAP = 0.33          # gap / letter height that counts as a space; letters of one word are up to .31 apart
PURE = 246               # caption fill is pure white; skin and shirts are mostly below


@dataclass
class Line:
    text: str            # what is on screen, spaces checked against visible gaps
    raw: str             # exactly what OCR returned
    conf: float
    box: tuple           # x0, y0, x1, y1 inside the band
    sure: bool = True    # False if the background hid the gaps between letters
    stops: list = field(default_factory=list)    # words (by position) with a full stop after them


@dataclass
class Reading:
    lines: list = field(default_factory=list)

    text = property(lambda s: " ".join(l.text for l in s.lines))
    raw = property(lambda s: " ".join(l.raw for l in s.lines))
    conf = property(lambda s: min((l.conf for l in s.lines), default=0.0))
    sure = property(lambda s: all(l.sure for l in s.lines))


def letters(text):
    return re.sub(r"\s+", "", text)


def tidy(text):
    """Straightens quote marks and OCR's dotless i. No wording changes."""
    for a, b in (("\u2019", "'"), ("\u2018", "'"), ("`", "'"), ("\u00b4", "'"), ("\u201c", '"'),
                 ("\u201d", '"'), ("\uff0c", ","), ("\u0131", "I"), ("\u0130", "I")):
        text = text.replace(a, b)
    return re.sub(r"\s+", " ", text).strip()


def white(img, thr):
    b, g, r = cv2.split(img)
    lo, hi = cv2.min(cv2.min(b, g), r), cv2.max(cv2.max(b, g), r)
    return ((lo >= thr) & (hi - lo < 30)).astype(np.uint8)


def letter_mask(img):
    """White blobs the size of a caption letter; used to tell if a caption changed."""
    m = white(img, 232)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    h, w, area = st[:, 3], st[:, 2], st[:, 4]
    keep = (h >= MIN_H * .9) & (h <= MAX_H) & (w <= 260) & (area >= 150)
    keep[0] = False
    return keep[lab].astype(np.uint8), int(keep.sum())


def changed(a, b, window=60, limit=220):
    """True if any letter-sized area differs. Local, so one changed letter is enough."""
    x = cv2.morphologyEx(cv2.bitwise_xor(a, b), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    cols = x.sum(axis=0).astype(np.int32)
    return int(np.convolve(cols, np.ones(window, np.int32), "same").max()) > limit


def stretch(img, lo=170):
    """Darkens everything that is not close to white, so only the caption stands out."""
    g = img.min(axis=2).astype(np.float32)
    g = np.clip((g - lo) * 255 / (255 - lo), 0, 255).astype(np.uint8)
    return cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)


def full_speed():
    """Windows may move programs without a window to its slow cores; ask it not to."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    class State(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]
    k = ctypes.WinDLL("kernel32")
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    st = State(1, 1, 0)
    k.SetProcessInformation(k.GetCurrentProcess(), 4, ctypes.byref(st), ctypes.sizeof(st))


class Reader:
    def __init__(self, threads=4):
        full_speed()
        from rapidocr import RapidOCR
        logging.getLogger("RapidOCR").setLevel(logging.ERROR)
        # The default setting enlarges short, wide crops about 3x, which is very slow.
        # Four threads is also up to 9x faster than letting it use every core.
        self.o = RapidOCR(params={"Global.log_level": "error", "Det.limit_type": "max",
                                  "Det.limit_side_len": 480,
                                  "EngineConfig.onnxruntime.intra_op_num_threads": threads,
                                  "EngineConfig.onnxruntime.inter_op_num_threads": 1})
        self.calls = 0

    # -- basic OCR ---------------------------------------------------------
    def rec(self, img):
        if img.size == 0 or min(img.shape[:2]) < 8:
            return "", 0.0
        self.calls += 1
        r = self.o(img, use_det=False, use_cls=False, use_rec=True)
        if not r.txts:
            return "", 0.0
        return tidy(r.txts[0]), float(r.scores[0])

    def detect(self, img):
        self.calls += 1
        r = self.o(img, use_det=True, use_cls=False, use_rec=False)
        if r.boxes is None:
            return []
        return [(int(q[:, 0].min()), int(q[:, 1].min()), int(q[:, 0].max()), int(q[:, 1].max()))
                for q in r.boxes]

    # -- quick read of one frame -------------------------------------------
    def read(self, band):
        r = self._read(band, self.detect(band))
        if not r.lines and self._letters_at_center(band):
            # A lone A or I is easy to miss: look again at a larger size.
            pad = 200
            zoom = cv2.resize(band[:, CX - pad:CX + pad], None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
            boxes = [(b[0] // 2 + CX - pad, b[1] // 2, b[2] // 2 + CX - pad, b[3] // 2) for b in self.detect(zoom)]
            r = self._read(band, boxes)
        return r

    @staticmethod
    def _letters_at_center(band):
        m, n = letter_mask(band)
        xs = np.flatnonzero(m.any(axis=0))
        return len(xs) > 0 and abs((xs[0] + xs[-1]) / 2 - CX) < 25

    def _read(self, band, found):
        rows = []
        for b in sorted(found, key=lambda b: (b[1] + b[3]) / 2):
            h = b[3] - b[1]
            if not MIN_H <= h <= MAX_H * 1.6:
                continue
            cy = (b[1] + b[3]) / 2
            for r in rows:
                if abs(np.mean([(q[1] + q[3]) / 2 for q in r]) - cy) < 0.45 * h:
                    r.append(b)
                    break
            else:
                rows.append([b])
        lines = []
        for r in rows:
            ln = self._line(band, r)
            if ln and not any(abs(ln.box[1] - o.box[1]) < 25 for o in lines):
                lines.append(ln)
        lines.sort(key=lambda l: l.box[1])
        return Reading(lines)

    def _line(self, band, boxes):
        H = band.shape[0]
        left, right = CX - min(b[0] for b in boxes), max(b[2] for b in boxes) - CX
        if left < 12 or right < 12:   # nothing on one side of center: logo or shirt text
            return None
        # Rows come from the box nearest the center; shirt text may sit higher or lower.
        mid = min(boxes, key=lambda b: 0 if b[0] <= CX <= b[2] else min(abs(b[0] - CX), abs(b[2] - CX)))
        ys = self._rows(band, mid)
        if ys is None:
            return None
        y0, y1 = ys
        halves = [max(left, right)]
        if abs(left - right) > 16:    # lopsided: something is joined on. Crop evenly.
            halves = [min(left, right), max(left, right)]
        for half in halves:
            half += 6
            x0, x1 = max(0, CX - half), min(1080, CX + half)
            if half - 6 != halves[-1] and self._cuts_letter(band[y0:y1], x0, x1):
                continue
            text, conf = self.rec(band[max(0, y0 - 12):min(H, y1 + 12), x0:x1])
            if conf >= 0.5 and re.search(r"[A-Za-z0-9]", text):
                return Line(text, text, conf, (x0, y0, x1, y1))
        return None

    @staticmethod
    def _rows(band, box):
        """Exact top and bottom of the white letters around the center box."""
        a, b = max(0, box[1]), min(band.shape[0], box[3])
        x0, x1 = max(0, box[0]), min(1080, box[2])
        for thr in (PURE, 225):
            _, _, st, _ = cv2.connectedComponentsWithStats(white(band[a:b, x0:x1], thr), connectivity=8)
            good = [s for s in st[1:] if MIN_H * .8 <= s[3] <= MAX_H and s[2] <= 200 and s[4] > 100]
            if good:
                return (a + int(np.median([s[1] for s in good])),
                        a + int(np.median([s[1] + s[3] for s in good])))
        return None    # not white caption lettering

    @staticmethod
    def _cuts_letter(strip, x0, x1):
        m = white(strip, PURE)
        return any(0 < x < 1079 and m[:, x].sum() > 0.35 * m.shape[0] for x in (x0, x1 - 1))

    # -- careful read of a finished caption ----------------------------------
    @staticmethod
    def level(strip):
        """Brightness that separates this caption's letters from its background."""
        lo = strip.min(axis=2)
        lo = lo[lo > 215]
        return int(np.clip(np.median(lo) - 8, 222, PURE)) if lo.size else PURE

    @classmethod
    def segments(cls, strip):
        """Words as separated by the visible gaps between letters: [(x0, x1)]."""
        h = strip.shape[0]
        mask = white(strip, cls.level(strip))
        out = cls._words(mask, h)
        if out:
            return out
        xs = np.flatnonzero(mask.sum(axis=0) >= 2)
        if len(xs) == 0:
            return []
        out, start, prev = [], xs[0], xs[0]
        for x in xs[1:]:
            if x - prev - 1 >= WORD_GAP * h:
                out.append((start, prev + 1))
                start = x
            prev = x
        out.append((start, prev + 1))
        return [(int(a), int(b)) for a, b in out if b - a >= 0.12 * h]

    @staticmethod
    def _words(mask, h):
        """Groups the letters into words by the gaps between them. Bright specks of the background,
        such as a shirt pattern, are left out, and slanted (italic) text is straightened first."""
        n, lab, st, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        keep = []
        for i in range(1, n):
            x, y, w, hh, area = (int(v) for v in st[i])
            x, y, w, hh, fill = x / h, y / h, w / h, hh / h, area / (w * hh)
            mark = (y <= .07 and .3 <= hh <= .48 and .1 <= w <= .32                          # apostrophe
                    or y + hh >= .9 and .14 <= hh <= .42 and .1 <= w <= .36                  # . or ,
                    or .35 <= y <= .65 and hh <= .25 and .2 <= w <= .7 and fill >= .8)       # hyphen
            if hh >= .45 or area >= .08 * h * h or mark:
                keep.append(i)
        if sum(st[i, 3] >= .6 * h for i in keep) < 2:
            return []

        def spans(slant):
            out = []
            for i in keep:
                x, y, w, hh = (int(v) for v in st[i, :4])
                ys, xs = np.nonzero(lab[y:y + hh, x:x + w] == i)
                lean = xs + x + slant * (ys + y)
                out.append((lean.min(), lean.max() + 1, x, x + w))
            return sorted(out)

        def gaps(items):
            out, end = [], items[0][1]
            for a, b, _, _ in items[1:]:
                out.append(a - end)
                end = max(end, b)
            return out
        room = {k: sum(g for g in gaps(spans(k)) if g > 0) for k in (0, .18, .21)}
        best = max(room, key=room.get)
        items = spans(best if room[best] >= 1.25 * room[0] else 0)
        words = [[items[0][2], items[0][3]]]
        for g, (_, _, a, b) in zip(gaps(items), items[1:]):
            if g >= WORD_GAP * h:
                words.append([a, b])
            else:
                words[-1] = [min(words[-1][0], a), max(words[-1][1], b)]
        return [(a, b) for a, b in words if b - a >= .12 * h]

    @classmethod
    def clean(cls, image, box, seg):
        """Is the background behind these letters dark enough to trust the gaps?"""
        x0, y0, x1, y1 = box
        lim = cls.level(image[y0:y1, x0:x1]) - 14
        a, b = max(0, x0 + seg[0]), x0 + seg[1]
        above, below = image[max(0, y0 - 9):max(0, y0 - 3), a:b], image[y1 + 10:y1 + 16, a:b]
        return all(p.size == 0 or np.percentile(p.min(axis=2), 97) < lim for p in (above, below))

    def finish(self, image, line, votes):
        """Final text of a line. `image` is the darkest value of each pixel over the
        caption's frames; `votes` counts the quick readings."""
        line = Line(line.text, line.raw, line.conf, self._whole(image, line.box), line.sure)
        x0, y0, x1, y1 = line.box
        H = image.shape[0]
        ya, yb = max(0, y0 - 12), min(H, y1 + 12)
        strong = stretch(image)
        # Shirt print is a little grey next to the caption, so a strict cut-off removes it.
        strict = stretch(image, 222)
        total = sum(votes.values()) or 1
        votes = Counter({t: 3 * w / total for t, w in votes.items()})
        for v, weight in ((image, 3), (strong, 3), (strict, 4.5)):
            t, c = self.rec(v[ya:yb, x0:x1])
            if t and c > .6:
                votes[t] += weight * c
        # Trimmed to the white letters. Captions are centered, so letters lost from one
        # side only were shirt text; letters lost from both sides mean the crop was wrong.
        half = self._tight(image, line)
        for v in (strict, strong):
            t, c = self.rec(v[ya:yb, CX - half:CX + half])
            a = letters(t)
            read = [letters(f) for f in votes]
            if any(a in f and not f.startswith(a) and not f.endswith(a) for f in read):
                continue          # letters missing at both ends: never drop those (TOO must not become TO)
            for full in read:
                if c > .8 and len(a) >= 2 and len(full) > len(a) + 1 and (full.startswith(a) != full.endswith(a)):
                    votes[t] += 20
                    break
        by_letters = Counter()
        for t, w in votes.items():
            by_letters[letters(t)] += w
        s = by_letters.most_common(1)[0][0]
        same = [t for t in votes if letters(t) == s]
        # Spaces any reading saw. OCR loses spaces far more often than it invents them.
        ocr = set()
        for t in same:
            n = 0
            for w in t.split()[:-1]:
                n += len(w)
                ocr.add(n)
        segs = self.segments(image[y0:y1, x0:x1])
        ends = self._map(strict[ya:yb], x0, segs, s) or self._map(strong[ya:yb], x0, segs, s)
        if ends:      # a two-letter-wide word can't hold one letter: the split was misjudged
            h = y1 - y0
            for (a, b), n in zip(segs, np.diff([0] + ends)):
                if n < 1 or not .14 <= (b - a) / h / n <= 1.7:
                    ends = None
                    break
        if ends is None:
            spaces, sure = ocr, False
        else:
            spaces, sure, a = set(ends[:-1]), True, 0
            for seg, b in zip(segs, ends):
                inside = {n for n in ocr if a < n < b}
                if self.clean(image, line.box, seg):
                    pass                         # no visible gap: OCR invented that space
                else:
                    spaces |= inside
                    sure = False
                a = b
        cut = sorted(spaces) + [len(s)]
        text = " ".join(s[a:b] for a, b in zip([0] + cut, cut))
        return Line(text, line.raw, line.conf, line.box, sure, self.stops(image, line.box, text))

    def stops(self, image, box, text):
        """Finds full stops by their shape, because OCR easily misses such small marks:
        a small round white dot on the baseline, just right of a letter, with nothing above it."""
        x0, y0, x1, y1 = box
        h = y1 - y0
        x0, x1, top = max(0, x0 - h), min(image.shape[1], x1 + h), max(0, y0 - h // 3)
        strip = image[top:y1 + h // 3, x0:x1]
        _, _, st, _ = cv2.connectedComponentsWithStats(white(strip, 225), connectivity=8)
        blobs = [tuple(int(v) for v in s) for s in st[1:]]
        big = [b for b in blobs if .75 * h <= b[3] <= 1.3 * h and b[4] > .1 * h * h]
        if not big:
            return []
        base = float(np.median([b[1] + b[3] for b in big]))
        out = set()
        for x, y, w, hh, area in blobs:
            if not (.1 * h <= w <= .32 * h and .1 * h <= hh <= .32 * h and area >= .6 * w * hh
                    and .7 <= w / hh <= 1.45 and abs(y + hh - base) <= .08 * h):
                continue
            if any(b[1] + b[3] <= y and b[0] < x + w + .1 * h and b[0] + b[2] > x - .1 * h and b[4] > 12 for b in blobs
                   if b[3] > .25 * h):
                continue                      # the dot of ? or !
            if not any(-.1 * h <= x - (b[0] + b[2]) <= .3 * h for b in big):
                continue                      # not next to a letter
            if any(0 <= b[0] - (x + w) < .25 * h for b in big):
                continue                      # inside a word: 2.5, EXAMPLE.COM
            ring = strip[max(0, y - 4):y + hh + 4, x + w + 3:x + w + 7]
            if ring.size and np.median(ring.min(axis=2)) > 200:
                continue                      # part of a white background
            segs = self.segments(image[y0:y1, x0:x1])
            out.add(min(max(0, sum(a < x for a, _ in segs) - 1), len(text.split()) - 1))
        return sorted(out)

    @staticmethod
    def _whole(image, box):
        """Widens a box that cut letters off the ends, so TOO can't be read as TO."""
        x0, y0, x1, y1 = box
        h = y1 - y0
        _, _, st, _ = cv2.connectedComponentsWithStats(white(image[y0:y1], 236), connectivity=8)
        blobs = sorted((int(s[0]), int(s[0] + s[2])) for s in st[1:]
                       if s[3] >= .75 * h and s[2] <= 1.5 * h and s[4] > .1 * h * h)
        a, b = x0, x1
        for l, r in blobs:
            if l < b + .7 * h and r > b:
                b = r
        for l, r in reversed(blobs):
            if r > a - .7 * h and l < a:
                a = l
        if (a, b) == (x0, x1):
            return box
        half = min(CX, max(CX - a, b - CX) + 4)
        return min(x0, CX - half), y0, max(x1, CX + half), y1

    @staticmethod
    def _tight(image, line):
        """Half-width of the caption from its pure white letters, the same on both sides."""
        x0, y0, x1, y1 = line.box
        h = y1 - y0
        _, _, st, _ = cv2.connectedComponentsWithStats(white(image[y0:y1, x0:x1], 236), connectivity=8)
        good = [s for s in st[1:] if .5 * h <= s[3] and s[2] <= 4 * h and s[4] > .08 * h * h]
        full = min(CX, (x1 - x0) // 2)
        if not good:
            return full
        left = CX - x0 - min(s[0] for s in good)
        right = max(s[0] + s[2] for s in good) + x0 - CX
        # A big difference means something else is pure white too; the nearer edge is the caption.
        half = int(max(left, right) if abs(left - right) < .3 * h else min(left, right)) + 4
        m = white(image[y0:y1], 225)
        while half < full and any(m[:, max(0, min(1079, x))].sum() > .12 * h for x in (CX - half, CX + half - 1)):
            half += 2                     # never cut through a letter
        return min(full, half + 8)

    def _map(self, strip, x0, segs, s):
        """Which letters fall in which visible word. None if they can't be matched up."""
        if not segs or len(segs) > len(s):
            return None
        if len(segs) == 1:
            return [len(s)]
        got = [letters(self.rec(strip[:, max(0, x0 + a - 8):x0 + b + 8])[0]) for a, b in segs]
        ends, n = [], 0
        for g in got:
            n += len(g)
            ends.append(n)
        if all(got) and n == len(s):
            # The letters must belong there too, not just add up to the right number.
            if all(fuzz.ratio(g.upper(), s[b - len(g):b].upper()) >= 60 for g, b in zip(got, ends)):
                return ends
            return None
        # A reading was a letter off: anchor each word on the letters that do match.
        ends, n = [], 0
        for i, g in enumerate(got[:-1]):
            nxt = got[i + 1][:2]
            j = s.find(nxt, n + max(1, len(g) - 1)) if nxt else -1
            if j < 0 or abs(j - n - len(g)) > 1:
                return None
            ends.append(j)
            n = j
        return ends + [len(s)]

    # -- second opinion on one word ------------------------------------------
    def reread(self, image, line, index):
        """Reads one word again several ways. Returns a Counter of the readings."""
        x0, y0, x1, y1 = line.box
        segs = self.segments(image[y0:y1, x0:x1])
        words = line.text.split()
        out = Counter()
        ya, yb = max(0, y0 - 12), min(image.shape[0], y1 + 12)
        strong = stretch(image, 222)
        if len(segs) == len(words):
            a, b = segs[index]
            views = [(v[ya:yb, max(0, x0 + a - k):x0 + b + k], None) for v in (image, strong) for k in (8, 14)]
        else:
            views = [(v[ya:yb, x0:x1], words) for v in (image, strong)]
        for v, whole in views:
            for f in (1, 2, .7):
                r = v if f == 1 else cv2.resize(v, None, fx=f, fy=f, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC)
                t, c = self.rec(r)
                if c < .5 or not t:
                    continue
                if whole is None:
                    out[letters(t).upper()] += 1
                else:   # find the same stretch of letters in a whole-line reading
                    a = sum(len(w) for w in whole[:index])
                    s = letters(t)
                    if len(s) == sum(len(w) for w in whole):
                        out[s[a:a + len(whole[index])].upper()] += 1
        return out
