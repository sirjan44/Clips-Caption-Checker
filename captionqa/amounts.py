"""The house standard for numbers and money, and reading amounts in any form.

    two hundred thousand        200,000
    one million                 1 MILLION
    a million and a half        1.5 MILLION
    fifty thousand dollars      $50,000

30M, $30M and 50K are accepted too. Small numbers such as "three people" may stay words."""
import re
from dataclasses import dataclass

SMALL = {w: n for n, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen".split())}
SMALL.update({w: n * 10 for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)})
SCALE = {"thousand": 10 ** 3, "million": 10 ** 6, "billion": 10 ** 9, "trillion": 10 ** 12}
SUFFIX = {"k": 10 ** 3, "m": 10 ** 6, "mm": 10 ** 6, "b": 10 ** 9, "bn": 10 ** 9, "t": 10 ** 12}
DIGITS = re.compile(r"(\$?)(\d[\d,]*(?:\.\d+)?)(k|mm|m|bn|b|t)?")
DOLLARS = {"dollar", "dollars"}


@dataclass
class Amount:
    start: int           # first and last word, as positions in the list that was read
    end: int
    value: float
    money: bool          # a $ or the word dollars
    spelled: bool        # some of the number is in words: TWO HUNDRED, 200 THOUSAND
    loose: bool          # "a million" and the like, which can be a figure of speech
    unit: bool           # has hundred, thousand, million ... or K, M


def plain(word):
    return word.lower().replace("\u2019", "'").strip(".,!?;:\"'()")


def find(words):
    """Every amount in a list of words. Words must be plain()."""
    out, i = [], 0
    while i < len(words):
        a = _read(words, i)
        if a:
            out.append(a)
            i = a.end + 1
        else:
            i += 1
    return out


def _read(w, i):
    def at(k):
        return w[k] if k < len(w) else ""
    total, cur, last, j = 0, None, None, i       # cur: the part below the next scale word; last: the scale just read
    money = spelled = unit = loose = False
    while j < len(w):
        x = w[j]
        d = DIGITS.fullmatch(x)
        if d:
            n = float(d[2].replace(",", ""))
            if cur is not None or last and n >= last:
                break
            money |= bool(d[1])
            if d[3]:
                total += n * SUFFIX[d[3]]
                last, unit = SUFFIX[d[3]], True
            else:
                cur = n
        elif x in SMALL:
            n = SMALL[x]
            if cur is None:
                if last and n >= last:
                    break
                cur = n
            elif cur >= 100 and cur % 100 == 0 or 20 <= cur % 100 < 100 and cur % 10 == 0 and 0 < n < 10:
                cur += n
            else:
                break
            spelled = True
        elif x in ("a", "an") and cur is None and not total and at(j + 1) in ("hundred", *SCALE):
            cur, loose, spelled = 1, True, True
        elif x == "half" and cur is None and not total and (at(j + 1) in SCALE or at(j + 1) == "a" and at(j + 2) in SCALE):
            k = j + 1 if at(j + 1) in SCALE else j + 2
            total, last, unit, spelled, j = SCALE[w[k]] / 2, SCALE[w[k]], True, True, k
        elif x == "hundred" and cur is not None and 0 < cur < 100:
            cur, unit, spelled = cur * 100, True, True
        elif x in SCALE and cur is not None and not (last and SCALE[x] >= last):
            total += cur * SCALE[x]
            cur, last, unit = None, SCALE[x], True
            spelled |= x == "thousand"
            if (at(j + 1), at(j + 2), at(j + 3)) == ("and", "a", "half"):
                total, loose, spelled, j = total + last / 2, False, True, j + 3
        elif x == "point" and cur is not None and at(j + 1) in SMALL and SMALL[at(j + 1)] < 10:
            part = ""
            while at(j + 1) in SMALL and SMALL[at(j + 1)] < 10:
                part, j = part + str(SMALL[w[j + 1]]), j + 1
            cur, spelled = float(f"{cur:g}.{part}"), True
        elif x == "and" and cur is not None and (at(j + 1), at(j + 2)) == ("a", "half") and cur < 1000:
            cur, spelled, j = cur + .5, True, j + 2
        elif x == "and" and (cur is not None and cur >= 100 and cur % 100 == 0 and unit or cur is None and last) \
                and at(j + 1) in SMALL and SMALL[at(j + 1)]:
            pass                                 # two hundred AND fifty
        else:
            break
        j += 1
    if j == i:
        return None
    if at(j) in DOLLARS:
        money, j = True, j + 1
    return Amount(i, j - 1, total + (cur or 0), money, spelled, loose, unit)


def written(value, money=False):
    """The amount in the house standard."""
    sign = "$" if money else ""
    if value >= 10 ** 6:
        for name in ("trillion", "billion", "million"):
            q = value / SCALE[name]
            if q >= 1:
                if abs(q * 1000 - round(q * 1000)) < 1e-6:
                    return f"{sign}{q:.3f}".rstrip("0").rstrip(".") + " " + name.upper()
                break
    if value == int(value):
        return f"{sign}{int(value):,}"
    return f"{sign}{value:,.2f}" if money else f"{value:,g}"


def text(value):
    """One spelling for comparing two amounts."""
    return f"{value:.4f}".rstrip("0").rstrip(".")


def _good(words, a, money):
    """Is it already written in the house standard, or as 30M / 50K?"""
    shown = [x for x in words[a.start:a.end + 1]]
    if any(x in DOLLARS for x in shown) or money and not shown[0].startswith("$"):
        return False
    d = DIGITS.fullmatch(shown[0])
    if d and len(shown) == 1 and d[3]:
        return True
    return " ".join(shown).upper() == written(a.value, money)


def check(words, heard):
    """Yields (Amount, standard form, reason) for each amount in the captions that breaks the standard.

    `words` are the caption words and when they show: [(word, time)]; `heard` the same for the audio."""
    shown, said = [plain(w) for w, _ in words], [plain(w) for w, _ in heard]
    spoken = [(a, heard[a.start][1], heard[a.end][1]) for a in find(said) if a.money]
    for a in find(shown):
        t0, t1 = words[a.start][1], words[a.end][1]
        money = a.money or any(same(a.value, s.value) and b0 < t1 + 1.5 and b1 > t0 - 1.5 for s, b0, b1 in spoken)
        after = shown[a.end + 1] if a.end + 1 < len(shown) else ""
        if not (money or a.unit or a.value >= 1000) or after in ("percent", "%"):
            continue
        year = not money and 1900 < a.value < 2100 and a.value != 2000
        if year or _good(shown, a, money):
            continue
        sure = not (a.loose and not money or a.value == 2000 and not money
                    or not a.spelled and not money and a.value < 10000)
        if money and not a.money:
            why = "money"
        elif a.spelled or any(x in DOLLARS for x in shown[a.start:a.end + 1]):
            why = "spelled"
        else:
            why = "digits"
        yield a, written(a.value, money), why, sure


def same(a, b):
    """Equal, or the speaker left the unit out: "thirty" for 30 million."""
    return a == b or 0 < b < 1000 and any(a == b * n for n in SCALE.values())
