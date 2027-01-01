"""The rule-based checks. Each returns Flags; nothing is ever corrected."""
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import jellyfish
from rapidfuzz import fuzz

PROBLEM, REVIEW = "problem", "review"
AMOUNT = re.compile(r"\$?\d+(k|m|mm|b|bn|t)")       # 30M, $30M; two different amounts are not two spellings


@dataclass
class Token:
    text: str        # as shown
    key: str         # lower case, no punctuation
    cap: int         # index into the caption list
    word: int        # index inside that caption
    sure: bool       # letters and spacing were readable


@dataclass
class Flag:
    kind: str
    level: str
    caps: list       # caption indexes it touches
    shown: str       # words as shown
    why: str
    keys: set = field(default_factory=set)    # (cap, word) positions
    hint: str = ""   # what it may be meant to say; shown only as an explanation


def key(w):
    return re.sub(r"[^a-z0-9$%&']", "", w.lower().replace("\u2019", "'")).strip("'")


def tokens(caps):
    out = []
    for i, c in enumerate(caps):
        for j, w in enumerate(c.check_text.split()):
            for part in re.split(r"[-\u2013\u2014/]+", w):
                if key(part):
                    out.append(Token(part.strip(".,!?;:\"()"), key(part), i, j, c.sure))
    return out


# --------------------------------------------------------------------------
class Words:
    """Dictionary, slang and glossary."""

    def __init__(self, glossary_path):
        from spellchecker import SpellChecker
        self.sp = SpellChecker()
        here = Path(__file__).parent
        self.slang = _lines(here / "slang.txt")
        self.not_words = _lines(here / "not_words.txt")
        self.names = []            # as written in glossary.txt
        p = Path(glossary_path)
        if p.exists():
            self.names = [l.split("#")[0].strip() for l in p.read_text("utf-8-sig").splitlines()]
            self.names = [n for n in self.names if n]
        self.name_keys = {key(w) for n in self.names for w in re.split(r"[\s-]+", n)} - {""}

    def known(self, k):
        if k in self.name_keys or k in self.slang or not re.search("[a-z]", k):
            return True
        if k in self.not_words:
            return False
        if len(k) == 1:
            return k in "aio"
        if re.fullmatch(r"\d+(st|nd|rd|th|s|am|pm|x|%)", k) or AMOUNT.fullmatch(k):
            return True
        base = re.sub(r"'(s|d|ll|ve|re|m|t)?$", "", k)
        if k in self.sp or k.replace("'", "") in self.slang:
            return True
        if "'" in k:
            return k not in self.not_words and base in self.sp and k.endswith(("'s", "'d", "'ll", "'ve", "'re", "s'"))
        return False

    def splits(self, k):
        """'ithink' -> ['i', 'think'] when both halves are common words, else None."""
        best = None
        for i in range(1, len(k)):
            a, b = k[:i], k[i:]
            if self.known(a) and self.known(b):
                f = min(self.sp.word_usage_frequency(a), self.sp.word_usage_frequency(b))
                if (len(a) > 1 or a in "ai") and (len(b) > 1 or b in "ai") and (best is None or f > best[0]):
                    best = (f, [a, b])
        return best[1] if best and best[0] > 1e-5 else None

    def suggest(self, k):
        c = self.sp.correction(k) if len(k) < 16 else None
        return c if c and c != k else ""


def _lines(p):
    return {l.strip().lower() for l in p.read_text("utf-8").splitlines() if l.strip() and not l.startswith("#")}


# --------------------------------------------------------------------------
def spelling(toks, words, caps, reread, said=()):
    """Unknown words. Each is read again before it is flagged. `reread` returns the
    other readings of one word as {UPPERCASE: count}. `said` is what the transcript spells:
    it only writes real words, so a word it spells the same way (TECH) is not a typo."""
    flags, notes = [], defaultdict(list)
    for t in toks:
        if words.known(t.key) or t.key in said and t.key not in words.not_words:
            continue
        others = reread(t.cap, t.word)
        total = sum(others.values())
        # A share of readings; the original reading counts as one of them.
        same = 1 + sum(n for r, n in others.items() if key(r) == t.key)
        alt = [(n, r) for r, n in others.items() if key(r) != t.key and words.known(key(r))]
        pair = words.splits(t.key)
        why = f"\u201c{t.text}\u201d is not in the dictionary or glossary."
        hint = ""
        if pair:
            hint = " ".join(pair).upper()
            why = f"\u201c{t.text}\u201d looks like two words joined together."
            if t.sure:
                why += " There is no visible space between the letters on screen."
        else:
            hint = words.suggest(t.key).upper()
        level = PROBLEM
        if total and same / (total + 1) < .7:
            level = REVIEW
            why += " The letters were hard to read: other readings were " + \
                   ", ".join(f"\u201c{r}\u201d" for r in list(others)[:3] if key(r) != t.key) + "."
        elif not t.sure and pair:
            level = REVIEW
            why += " The background hid the gaps between letters, so the space may be there."
        if alt and max(alt)[0] > same:
            notes[t.cap].append((t.text, max(alt)[1]))
        flags.append(Flag("spelling", level, [t.cap], t.text, why, {(t.cap, t.word)}, hint))
    return flags, notes


# --------------------------------------------------------------------------
EMPHASIS = {"no", "yes", "yeah", "very", "really", "so", "ha", "bye", "hey", "wow", "go", "wait",
            "ok", "okay", "please", "knock", "blah", "way", "many", "long", "more", "never", "right"}
CAN_DOUBLE = {"that", "had", "is", "do", "her"}


CHAINS = {"after", "by", "over", "upon"}      # one after another after another; day by day by day


def repeats(toks, caps):
    flags, i = [], 0
    n = len(toks)
    while i < n:
        hit = None
        for size in (3, 2, 1):
            a = [t.key for t in toks[i:i + size]]
            if len(a) < size:
                continue
            j = i + size
            while [t.key for t in toks[j:j + size]] == a:
                j += size
            if j > i + size:
                hit = (size, a, j)
                break
        if not hit:
            i += 1
            continue
        size, a, j = hit
        span = toks[i:j]
        idx = sorted({t.cap for t in span})
        gap = max((caps[y].start - caps[x].end for x, y in zip(idx, idx[1:])), default=0)
        if gap > 1.0 or (size == 1 and a[0] in EMPHASIS) or a[0].isdigit() \
                or (size > 1 and CHAINS & set(a)):
            i = j - size + 1
            continue
        times = (j - i) // size
        phrase = " ".join(t.text for t in toks[i:i + size])
        across = " across captions" if len(idx) > 1 else ""
        why = f"\u201c{phrase}\u201d appears {times} times in a row{across}."
        level = PROBLEM
        if size == 1 and a[0] in CAN_DOUBLE:
            level, why = REVIEW, why + " This can be correct English."
        flags.append(Flag("repeated words", level, idx, " ".join(t.text for t in span), why,
                          {(t.cap, t.word) for t in span}))
        i = j - size + 1
    return flags


# --------------------------------------------------------------------------
SHORT = {"dr", "mr", "mrs", "ms", "st", "jr", "sr", "vs", "etc", "inc", "ltd", "co", "no"}


def full_stops(caps):
    """Full stops shown in a caption. Abbreviations such as U.S. and DR. are allowed."""
    flags = []
    for i, c in enumerate(caps):
        words, seen, n = c.check_text.split(), set(), 0
        for l in c.reading.lines:
            seen |= {n + s for s in l.stops}
            n += len(l.text.split())
        for w, text in enumerate(words):
            written = text.rstrip("\"')").endswith(".")
            if not (written or w in seen) or key(text) in SHORT or re.fullmatch(r"([A-Za-z]\.?){1,4}", text) and "." in text[:-1]:
                continue
            why = f"There is a full stop after \u201c{text.rstrip('.')}\u201d. Captions should not have full stops."
            if w not in seen:
                why += " It was hard to see, so check the screenshot."
            flags.append(Flag("punctuation", PROBLEM if w in seen else REVIEW, [i], text, why, {(i, w)}))
    return flags


def asked_aloud(toks, caps, heard):
    """The caption word at the end of each question in the transcript: {(caption, word)}."""
    ends, out = {k for k, h in enumerate(heard) if h.text.rstrip("\"'").endswith("?")}, set()
    if not ends:
        return out
    cu = _units(toks, lambda t: t.key, lambda t: _cap_time(t, caps))
    au = _units(heard, lambda h: re.sub(r"[-\u2013]", "", key(h.text)), lambda h: (h.start + h.end) / 2)
    pairs = [(i, au[j][1]) for i, j in align(cu, au) if i is not None and j is not None]
    for e in ends:
        near = [i for i, k in pairs if e - 1 <= k <= e]       # the word itself, or the one before it
        if near:
            t = toks[cu[max(near)][1]]
            out.add((t.cap, t.word))
    return out


def question_marks(caps, aloud, asked):
    """Questions with no question mark. `aloud` comes from the transcript, `asked` from the
    language checker; either may be None if that step did not run."""
    flags, used = [], set()

    def has_mark(i, w):
        text = caps[i].check_text.split()
        return "?" in "".join(text[w:w + 1]) or w >= len(text) - 1 and any(
            "?" in t for t in [caps[i].raw, *caps[i].others])
    spots = sorted(set(aloud or ()) | set(asked or ()))
    for i, w in spots:
        if (i, w) in used:
            continue
        # The two can disagree by a word or so about where the question ends.
        same = [s for s in spots if s == (i, w) or abs(s[0] - i) <= 1]
        used |= set(same)
        if any(has_mark(*s) for s in same):
            continue
        both = any(s in (aloud or ()) for s in same) and any(s in (asked or ()) for s in same)
        a, b = next(((s for s in same if s in (aloud or ()))), same[-1])
        text = caps[a].check_text.split()[b]
        why = f"This sounds like a question, but there is no question mark after \u201c{text}\u201d."
        if not both:
            why += " Only one of the two question checks thought so." if aloud is not None and asked is not None else ""
        flags.append(Flag("punctuation", PROBLEM if both else REVIEW, [a], text, why, {(a, b)}, text + "?"))
    return flags


# --------------------------------------------------------------------------
def _cap_time(t, caps):
    c = caps[t.cap]
    k = max(1, len(c.check_text.split()))
    return c.start + (c.end - c.start) * (t.word + .5) / k


def _sounds_like(a, b):
    a, b = a.replace("'", ""), b.replace("'", "")
    if min(len(a), len(b)) < 4 or a[0] != b[0] and jellyfish.metaphone(a)[:1] != jellyfish.metaphone(b)[:1]:
        return False
    ma, mb = jellyfish.metaphone(a), jellyfish.metaphone(b)
    if ma == mb:
        return fuzz.ratio(a, b) >= 55
    return fuzz.ratio(ma, mb) >= 85 and fuzz.ratio(a, b) >= 75


def names(toks, words, caps):
    """Names that sound like a glossary entry, or like another name in the clip, but are
    spelled differently."""
    flags = []
    single = {}
    for n in words.names:
        parts = [key(p) for p in re.split(r"[\s-]+", n)]
        for p in parts:
            # Everyday words inside a longer name ("First") say nothing about spelling.
            if len(p) >= 4 and (len(parts) == 1 or p not in words.sp):
                single[p] = n
    seen = set()
    for t in toks:
        if words.known(t.key) and t.key not in words.name_keys and t.key not in words.sp:
            continue
        for k, n in single.items():
            bare = k.replace("'s", "")
            if t.key in (k, bare) or t.key.replace("'", "") == k.replace("'", "") and "'" not in k:
                break
        else:
            for k, n in single.items():
                if t.key.rstrip("s") == k.rstrip("s") or not (
                        _sounds_like(t.key, k) or _sounds_like(t.key, k.replace("'s", ""))):
                    continue
                common = t.key in words.sp
                flags.append(Flag("name", REVIEW if common else PROBLEM, [t.cap], t.text,
                                  f"Sounds like \u201c{n}\u201d in your glossary but is spelled differently."
                                  + (" It is also an ordinary word, so check which is meant." if common else ""),
                                  {(t.cap, t.word)}, n.upper()))
                seen.add((t.cap, t.word))
                break
    # Names not in the glossary, spelled two ways in one clip.
    odd = defaultdict(list)
    for t in toks:
        if t.key not in words.sp and t.key not in words.slang and len(t.key) >= 4 and t.key.isascii() \
                and not AMOUNT.fullmatch(t.key) \
                and not words.splits(t.key) and re.search("[a-z]", t.key):
            odd[t.key].append(t)
    for t in toks:
        if (t.cap, t.word) in seen or t.key in words.name_keys or AMOUNT.fullmatch(t.key):
            continue
        for k, uses in odd.items():
            if t.key in words.sp and len(uses) < 2:
                continue          # one odd spelling next to an ordinary word is a typo, not a name
            if t.key != k and k not in single and _sounds_like(t.key, k) and \
                    t.key.replace("'s", "") != k.replace("'s", ""):
                flags.append(Flag("name", REVIEW, [t.cap], t.text,
                                  f"Also spelled \u201c{uses[0].text}\u201d at another point in this clip.",
                                  {(t.cap, t.word)}, uses[0].text))
                break
    return flags


# --------------------------------------------------------------------------
FILLER = {"um", "uh", "uhm", "umm", "er", "ah", "hmm", "mm", "mhm", "huh", "oh", "like", "well", "so", "and",
          "but", "yeah", "okay", "ok", "right", "you", "know", "mean", "i", "just"}
PURE_FILLER = {"um", "uh", "uhm", "umm", "er", "ah", "hmm", "mm", "mhm", "huh"}
SAME = {"gonna": "going to", "wanna": "want to", "gotta": "got to", "kinda": "kind of", "sorta": "sort of",
        "outta": "out of", "lemme": "let me", "gimme": "give me", "dunno": "don't know", "cause": "because",
        "cuz": "because", "coz": "because", "'cause": "because", "ok": "okay", "yep": "yeah", "yup": "yeah",
        "yea": "yeah", "em": "them", "til": "until", "till": "until", "alright": "all right", "ya": "you",
        "y'all": "you all", "ain't": "is not", "cannot": "can not", "&": "and", "%": "percent",
        "tryna": "trying to", "finna": "going to", "imma": "i am going to", "shoulda": "should have",
        "coulda": "could have", "woulda": "would have", "whatcha": "what are you", "gotcha": "got you"}
NUM = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}
NUM.update({"thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70", "eighty": "80",
            "ninety": "90"})
CONTRACT = [("n't", " not"), ("'re", " are"), ("'ve", " have"), ("'ll", " will"), ("'m", " am")]


BARE = {a.replace("'", ""): a for a in (          # DONT = don't: a missing apostrophe is punctuation
    "don't doesn't didn't wasn't isn't couldn't wouldn't shouldn't can't won't aren't haven't hasn't "
    "you're they're i'm i've we've you've they've you'll they'll").split()}


def _norm(k):
    """Spelling-neutral form, so GONNA = going to, $3 = three dollars."""
    k = k.replace(",", "")
    if "&" in k and len(k) > 1:                  # PB &Js = PB AND J'S
        return [x for p in k.replace("&", " & ").split() for x in _norm(p)]
    k = BARE.get(k, k)
    k = SAME.get(k, k)
    k = {"can't": "can not", "won't": "will not"}.get(k, k)
    for a, b in CONTRACT:
        k = k.replace(a, b)
    out = []
    for p in k.split():
        p = p.replace("$", "").replace("%", " percent")
        for q in p.split():
            q = NUM.get(q, q)
            if q not in ("dollar", "dollars", "bucks"):
                out.append(q.replace("'", ""))
    return out


UNIT = {"k": "thousand", "m": "million", "mm": "million", "b": "billion", "bn": "billion", "t": "trillion"}


def _same_amount(shown, said):
    """$30M for "30 million", or for just "30" when the speaker leaves the unit out."""
    def split(x):
        m = re.fullmatch(r"(\d+)([a-z]*)", "".join(x))
        return m and (m[1], UNIT.get(m[2], m[2]))
    a, b = split(shown), split(said)
    return bool(a and b and a[0] == b[0] and a[1] in UNIT.values() and b[1] in ("", a[1]))


def _units(items, get_key, get_time):
    return [(u, i, get_time(x)) for i, x in enumerate(items) for u in _norm(get_key(x)) if u]


def align(cap, aud):
    """Best word-by-word match of captions to audio, using wording and timing."""
    n, m = len(cap), len(aud)
    INF = 1e9
    D = [[INF] * (m + 1) for _ in range(n + 1)]
    B = [[None] * (m + 1) for _ in range(n + 1)]
    D[0][0] = 0
    for i in range(n + 1):
        for j in range(m + 1):
            if i and D[i - 1][j] + 1 < D[i][j]:
                D[i][j], B[i][j] = D[i - 1][j] + 1, "c"
            if j and D[i][j - 1] + 1 < D[i][j]:
                D[i][j], B[i][j] = D[i][j - 1] + 1, "a"
            if i and j:
                a, b = cap[i - 1], aud[j - 1]
                far = max(0, abs(a[2] - b[2]) - 1.0) * .3
                cost = (0 if a[0] == b[0] else 1.6 - .9 * fuzz.ratio(a[0], b[0]) / 100) + far
                if D[i - 1][j - 1] + cost < D[i][j]:
                    D[i][j], B[i][j] = D[i - 1][j - 1] + cost, "m"
    i, j, ops = n, m, []
    while i or j:
        op = B[i][j]
        if op == "m":
            i, j = i - 1, j - 1
            ops.append((i, j))
        elif op == "c":
            i -= 1
            ops.append((i, None))
        else:
            j -= 1
            ops.append((None, j))
    return ops[::-1]


def audio_differences(toks, caps, heard):
    """Places where the captions and the speech differ. Returns raw differences."""
    def cap_time(t):
        return _cap_time(t, caps)
    cu = _units(toks, lambda t: t.key, cap_time)
    au = _units(heard, lambda h: re.sub(r"[-\u2013]", "", key(h.text)), lambda h: (h.start + h.end) / 2)
    if not cu or not au:
        return []
    whole = align(cu, au)

    def ops_after(b, ops):
        return ops[ops.index(b[-1]) + 1:]
    blocks, cur = [], []
    for i, j in whole:
        if i is not None and j is not None and cu[i][0] == au[j][0]:
            if cur:
                blocks.append(cur)
            cur = []
        else:
            cur.append((i, j))
    if cur:
        blocks.append(cur)

    diffs = []
    for b in blocks:
        ci = [i for i, _ in b if i is not None]
        aj = [j for _, j in b if j is not None]
        c, a = [cu[i][0] for i in ci], [au[j][0] for j in aj]
        if "".join(c) == "".join(a):
            continue                              # only the spacing differs: OVER ADJUST / overadjust
        if _same_amount(c, a):
            continue
        ct = [toks[cu[i][1]] for i in ci]
        ah = [heard[k] for k in dict.fromkeys(au[j][1] for j in aj)]
        prob = min((h.prob for h in ah), default=1)
        if not c:
            j0, j1 = aj[0], aj[-1]
            before = [u[0] for u in au[max(0, j0 - len(a)):j0]]
            after = [u[0] for u in au[j1 + 1:j1 + 1 + len(a)]]
            if a in (before, after) or all(x in PURE_FILLER for x in a) or all(x in FILLER for x in a):
                continue                          # stutter or filler left out on purpose
            if a[0] in ("do", "did", "are", "have") and len(a) == 1 and after == ["you"]:
                continue                          # "(Do) you wanna": normal casual speech
            t = au[j0][2]
            if t < caps[0].start - .2 or t > caps[-1].end + .2:
                kind = "outside"
            else:
                kind = "missing"
            near = min(range(len(caps)), key=lambda x: max(caps[x].start - t, t - caps[x].end, 0))
            diffs.append(dict(kind=kind, cap="", audio=" ".join(h.text for h in ah), caps=[near], keys=set(),
                              prob=prob, t=t, close=0, span=(au[j0][1], au[j1][1] + 1)))
            continue
        if not a:
            i0, i1 = ci[0], ci[-1]
            before = [u[0] for u in cu[max(0, i0 - len(c)):i0]]
            after = [u[0] for u in cu[i1 + 1:i1 + 1 + len(c)]]
            if c in (before, after):
                continue                          # the repeated-word check reports this
        if all(x.isdigit() for x in c + a):
            if not c or not a:
                continue                          # "a million" / "$1 MILLION"
        ct = list({id(t): t for t in ct}.values())     # GONNA counts as two words in the match
        nxt = next((j for _, j in ops_after(b, whole) if j is not None), len(au))
        at = au[nxt][1] if nxt < len(au) else len(heard)
        diffs.append(dict(span=(au[aj[0]][1], au[aj[-1]][1] + 1) if aj else (at, at), kind="extra" if not a else "different", cap=" ".join(t.text for t in ct),
                          audio=" ".join(h.text for h in ah), caps=sorted({t.cap for t in ct}),
                          keys={(t.cap, t.word) for t in ct}, prob=prob, t=ct and cap_time(ct[0]),
                          close=fuzz.ratio("".join(c), "".join(a))))
    return diffs
