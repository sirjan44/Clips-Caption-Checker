"""Works out hidden spaces from the width of a caption.

Captions are centered and use one font, so the clear captions in a clip teach us how
wide each letter and space is. If a bright background hides the gaps in another
caption, its overall width still shows how many spaces it must contain.
"""
import numpy as np

from .reader import CX, PURE, letters, white


def measure(image, line, h=None):
    """Width of the line in letter-heights, from whichever edge is clearly visible."""
    x0, y0, x1, y1 = line.box
    h = h or y1 - y0
    m = white(image[y0:y1], PURE).sum(axis=0) >= 2
    xs = np.flatnonzero(m[x0:x1]) + x0
    if len(xs) == 0:
        return None
    halves = []
    for edge, out in ((xs[0], -1), (xs[-1], 1)):
        a, b = sorted((edge + out * 3, edge + out * 22))
        a, b = max(0, a), min(1080, b)
        beside = image[max(0, y0 - 6):y1 + 6, a:b].min(axis=2)
        if beside.size and np.percentile(beside, 97) < PURE - 20:
            halves.append(abs(edge - CX) + .5)
    if not halves or (len(halves) == 2 and abs(halves[0] - halves[1]) > 0.18 * h):
        return None
    return 2 * float(np.mean(halves)) / h


class Widths:
    def __init__(self, caps):
        rows, ys = [], []
        # Letter height is the same throughout a clip; bright backgrounds can distort it.
        hs = [l.box[3] - l.box[1] for c in caps for l in c.reading.lines if l.sure]
        self.h = float(np.median(hs)) if hs else None
        for c in caps:
            for l in c.reading.lines:
                if l.sure:
                    w = measure(c.image, l, self.h)
                    if w:
                        rows.append(l.text.upper())
                        ys.append(w)
        self.ok = len(rows) >= 25
        self.chars = sorted({ch for r in rows for ch in r})
        if not self.ok:
            return
        A = np.array([self._row(r) for r in rows])
        y = np.array(ys)
        self.known = {ch for i, ch in enumerate(self.chars) if A[:, i].sum() >= 2}
        self.coef = self._fit(A, y)
        for _ in range(3):     # ignore lines whose edges were misjudged
            good = np.abs(A @ self.coef - y) < .3
            if good.sum() < 25:
                break
            self.coef = self._fit(A[good], y[good])
        err = np.abs(A @ self.coef - y)
        self.space = self.coef[self.chars.index(" ")] if " " in self.chars else 0
        self.error = float(np.percentile(err, 90))
        self.ok = self.space > .2 and self.error < self.space * .45

    def _row(self, text):
        return [text.count(ch) for ch in self.chars] + [1]

    @staticmethod
    def _fit(A, y):
        prior = np.full(A.shape[1], .95)      # typical bold capital, in letter-heights
        prior[-1] = -.15
        R = np.eye(A.shape[1]) * .15
        return np.linalg.lstsq(np.vstack([A, R]), np.concatenate([y, R @ prior]), rcond=None)[0]

    def lean(self, image, line, extra):
        """Does the width fit the line as read ("joined"), or with `extra` more spaces
        ("space")? None if it can't be told."""
        s = letters(line.text).upper()
        if not self.ok or any(ch not in self.known for ch in s):
            return None
        w = measure(image, line, self.h)
        if w is None:
            return None
        n = (w - float(np.dot(self._row(s), self.coef))) / self.space - line.text.count(" ")
        if n < -.6 or n > extra + .6:
            return None          # an edge was misjudged
        return "space" if n > extra * .6 else "joined" if n < extra * .35 else None
