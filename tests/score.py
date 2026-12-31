"""Measures accuracy: what was caught, what was missed, and the false alarms.

    python tests/score.py known1 known2 made1 made2      (any of these)
    options: --checker none, --no-audio, --glossary FILE
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

import qa  # noqa: E402
from captionqa import pipeline, report  # noqa: E402
from captionqa.audio import Listener  # noqa: E402
from captionqa.checks import PROBLEM, Words  # noqa: E402
from captionqa.reader import Reader  # noqa: E402

SETS = {"known1": ("test_clips/Clip 1 with typo.mp4", "known_1.json"),
        "known2": ("test_clips/clip 2 with typo.mp4", "known_2.json"),
        "made1": ("tests/made_up/made up 1.mp4", "made_up_1.json"),
        "made2": ("tests/made_up/made up 2.mp4", "made_up_2.json"),
        "fresh1": ("tests/made_up/made up 3.mp4", "made_up_3.json"),
        "fresh2": ("tests/made_up/made up 4.mp4", "made_up_4.json"),
        "punct1": ("tests/made_up/made up 5.mp4", "made_up_5.json"),
        "punct2": ("tests/made_up/made up 6.mp4", "made_up_6.json")}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("sets", nargs="+", choices=SETS)
    ap.add_argument("--checker")
    ap.add_argument("--no-audio", action="store_true")
    ap.add_argument("--glossary", default=str(ROOT / "glossary.txt"))
    a = ap.parse_args()
    cfg = qa.load_config()
    if a.checker:
        cfg["checker"]["use"] = a.checker
    reader, words = Reader(), Words(a.glossary)
    listener = None if a.no_audio else Listener(cfg["audio"])
    for name in a.sets:
        clip, spec = SETS[name]
        # The other clips were made before the punctuation rule.
        cfg["punctuation"] = qa.load_config()["punctuation"] if name.startswith("punct") else {}
        truth = json.loads((HERE / spec).read_text("utf-8"))
        r = pipeline.run(ROOT / clip, cfg, reader, words, lambda s: None, listener)
        report.write(r, ROOT / "reports" / "tests")
        # Which true caption each caption read belongs to, by time.
        at = [max(range(len(truth)), key=lambda k: min(c.end, truth[k]["end"]) - max(c.start, truth[k]["start"]))
              for c in r.caps]
        flat = lambda s: re.sub(r"[^A-Z0-9$ ]", "", s.upper())
        wrong = [(truth[at[i]]["text"], c.check_text) for i, c in enumerate(r.caps)
                 if flat(c.check_text) != flat(truth[at[i]]["text"])]
        unread = [t["text"] for k, t in enumerate(truth) if k not in at]
        print(f"\n===== {name}: {len(r.caps)} captions read, {len(truth)} real, {len(wrong)} misread, "
              f"{len(unread)} not read, {r.seconds:.0f}s")
        for w in wrong:
            print("   misread:", w[0], "->", w[1])
        for u in unread:
            print("   not read:", u)
        used, tally = set(), {"problem": 0, "review": 0, "missed": 0, "near": 0}
        for k, t in enumerate(truth):
            if not t.get("typo"):
                continue
            near = [n for n, f in enumerate(r.flags) if any(at[i] in t.get("spots", [k]) for i in f.caps)]
            used |= set(near)
            # Only counts if the flag is on the mistyped word itself, not just on that caption.
            hits = [n for n in near if any(
                at[i] in t.get("spots", [k]) and flat(r.caps[i].check_text.split()[w]) in map(flat, t["wrong"])
                for i, w in r.flags[n].keys)]
            if near and not hits:
                tally["near"] += 1
                print(f"   WRONG REASON {t['text']}  {t['typo']}: {r.flags[near[0]].why!r}")
                continue
            lv = "missed" if not hits else "problem" if any(r.flags[n].level == PROBLEM for n in hits) else "review"
            tally[lv] += 1
            print(f"   {lv.upper():8} {t['text']:22} {t['typo']}"
                  + (f"   [{r.flags[hits[0]].kind}] {r.flags[hits[0]].why.splitlines()[0]}" if hits else ""))
        extra = [f for n, f in enumerate(r.flags) if n not in used]
        for f in extra:
            print(f"   FALSE ALARM ({f.level}) {' / '.join(r.caps[i].check_text for i in f.caps)}  [{f.kind}] {f.why!r}")
        bad = sum(f.level == PROBLEM for f in extra)
        print(f"   >> caught {tally['problem']} as problem + {tally['review']} as review, "
              f"right caption but wrong reason {tally['near']}, missed {tally['missed']}; "
              f"false alarms {bad} problem + {len(extra) - bad} review")
        for s in r.steps:
            print(f"      {s.name}: {s.state} {s.detail} ({s.seconds:.0f}s)")
        for d in r.dismissed:
            print("      not flagged:", r.caps[d[0]].check_text, "|", d[1:])
        sys.stdout.flush()


if __name__ == "__main__":
    main()
