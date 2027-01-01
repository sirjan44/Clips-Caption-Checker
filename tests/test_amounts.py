"""Tests the house standard for numbers and money, without any video.

    python tests/test_amounts.py"""
import sys
from pathlib import Path
from types import SimpleNamespace as N

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from captionqa import checks  # noqa: E402

# caption (/ starts the next caption), what is said, what should be reported: "standard form" + ? if only to review
CASES = [
    ("TWO HUNDRED THOUSAND PEOPLE", "", "200,000"), ("FIFTY THOUSAND PEOPLE", "", "50,000"),
    ("200,000 PEOPLE", "two hundred thousand people", ""), ("50,000 PEOPLE", "50,000 people", ""),
    ("ONE MILLION PEOPLE", "", "1 MILLION"), ("1 MILLION PEOPLE", "one million people", ""),
    ("1.5 MILLION", "a million and a half", ""), ("$1.5 MILLION", "a million and a half", ""),
    ("A MILLION / AND A HALF", "a million and a half", "1.5 MILLION"), ("ONE AND A HALF MILLION", "", "1.5 MILLION"),
    ("TWO AND A HALF MILLION DOLLARS", "", "$2.5 MILLION"), ("ONE POINT FIVE MILLION", "", "1.5 MILLION"),
    ("FIFTY THOUSAND DOLLARS", "", "$50,000"), ("50,000 DOLLARS", "", "$50,000"), ("$50,000", "fifty thousand dollars", ""),
    ("50,000 A YEAR", "$50,000 a year", "$50,000"), ("FIVE DOLLARS", "", "$5"), ("20 DOLLARS", "", "$20"), ("$20", "20 dollars", ""),
    ("A MILLION DOLLAR BUSINESS", "", "$1 MILLION"), ("HALF A MILLION", "", "500,000"), ("200 THOUSAND", "", "200,000"),
    ("200000 PEOPLE", "", "200,000"), ("$5000", "", "$5,000"), ("1,000,000 VIEWS", "", "1 MILLION"),
    ("2 BILLION", "two billion", ""), ("THREE BILLION", "", "3 BILLION"), ("1,234,567", "", ""),
    ("TWO HUNDRED AND FIFTY", "", "250"), ("ONE HUNDRED TWENTY FIVE THOUSAND", "", "125,000"),
    ("TWENTY-FIVE THOUSAND", "", "25,000"), ("FIFTEEN HUNDRED PEOPLE", "", "1,500"),
    ("$30M", "30 million dollars", ""), ("$30M", "30", ""), ("FROM $20M AND $30M", "from 20 and 30", ""), ("50K", "fifty thousand", ""),
    ("A MILLION THINGS", "a million things", "1 MILLION?"), ("A HUNDRED TIMES", "", "100?"), ("A THOUSAND", "", "1,000?"),
    ("THREE PEOPLE", "three people", ""), ("25 YEARS", "twenty five years", ""), ("TWENTY YEARS", "", ""),
    ("IN 2004", "in 2004", ""), ("IN 2026", "in twenty twenty six", ""), ("TWO THOUSAND FOUR", "", ""), ("NO ONE KNOWS", "", ""),
    ("MILLIONS OF DOLLARS", "", ""), ("THOUSANDS OF PEOPLE", "", ""), ("A HUNDRED PERCENT", "", ""), ("100 PERCENT", "", ""),
    ("ONE OF THEM / THOUSAND OAKS", "", ""), ("120 LOCATIONS", "", ""), ("DAY ONE", "", ""), ("FOR A HALF HOUR", "", "")]
# caption, audio, should the audio comparison report a difference?
SOUND = [("MADE 200,000 NOW", "made two hundred thousand now", 0), ("MADE $1.5 MILLION NOW", "made a million and a half now", 0),
         ("TO $1.5 MILLION NOW", "to 1.5 million dollars now", 0), ("MADE $50,000 NOW", "made fifty thousand dollars now", 0),
         ("WE HAVE 25 STORES", "we have twenty-five stores", 0), ("MADE $50,000 NOW", "made $15,000 now", 1),
         ("MADE 1 MILLION NOW", "made two million now", 1), ("MADE $30M NOW", "made 30 thousand now", 1),
         ("MADE 200,000 NOW", "made 200 now", 0), ("ME A $1 MILLION QUESTION", "me a million dollar question", 0),
         ("MADE $50,000 NOW", "made a $50,000 now", 0), ("IN A MARKET NOW", "in market now", 1), ("MADE $30M NOW", "made 40 now", 1)]


def caps_of(text):
    parts = text.split(" / ")
    return [N(check_text=t, start=i * 1.0, end=i + 1.0, sure=True) for i, t in enumerate(parts)]


def heard_of(text, length):
    w = text.split()
    return [N(text=x, start=length * i / len(w), end=length * (i + 1) / len(w), prob=.95) for i, x in enumerate(w)]


bad = 0
for shown, said, want in CASES:
    caps = caps_of(shown)
    got = ", ".join(f.hint + ("" if f.level == checks.PROBLEM else "?")
                    for f in checks.numbers(checks.tokens(caps), caps, heard_of(said, len(caps))))
    if got != want:
        bad += 1
        print(f"WRONG  {shown!r} said {said!r}: got {got!r}, expected {want!r}")
for shown, said, want in SOUND:
    caps = caps_of(shown)
    got = checks.audio_differences(checks.tokens(caps), caps, heard_of(said, 1))
    if bool(got) != bool(want):
        bad += 1
        print(f"WRONG  {shown!r} against {said!r}: {[(d['cap'], d['audio']) for d in got]}")
print(f"{len(CASES) + len(SOUND) - bad} of {len(CASES) + len(SOUND)} correct")
sys.exit(bool(bad))
