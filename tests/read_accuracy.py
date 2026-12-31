"""Checks only the caption reading (no audio, no language model) against the true text.

    python tests/read_accuracy.py known1

Add --cache FOLDER to reuse the slow frame scan while working on the later steps.
"""
import copy
import json
import pickle
import re
import sys
import time
from pathlib import Path

from score import HERE, ROOT, SETS, qa
from captionqa.captions import assemble, scan
from captionqa.reader import Reader
from captionqa.video import probe

sys.stdout.reconfigure(encoding="utf-8")
args = sys.argv[1:]
cache = Path(args.pop(args.index("--cache") + 1)) if "--cache" in args else None
reader = Reader()
for name in [a for a in args if a != "--cache"]:
    clip, spec = SETS[name]
    truth = json.loads((HERE / spec).read_text("utf-8"))
    t0 = time.time()
    hold = cache / f"scan_{name}.pkl" if cache else None
    if hold and hold.exists():
        seen, st = pickle.loads(hold.read_bytes())
    else:
        seen, st = scan(probe(ROOT / clip), reader, qa.load_config())
        if hold:
            hold.write_bytes(pickle.dumps((seen, st)))
    caps, st = assemble(copy.deepcopy(seen), st, reader, .1)
    flat = lambda s: re.sub(r"[^A-Z0-9$ ]", "", s.upper())
    at = [max(range(len(truth)), key=lambda k: min(c.end, truth[k]["end"]) - max(c.start, truth[k]["start"])) for c in caps]
    bad = [(truth[k]["text"], c.text, "sure" if c.sure else "unsure", c.raw) for k, c in zip(at, caps)
           if flat(c.text) != flat(truth[k]["text"])]
    lost = [t["text"] for k, t in enumerate(truth) if k not in at]
    print(f"{name}: {len(caps)} read of {len(truth)}, {len(bad)} different, {len(lost)} lost, {time.time() - t0:.0f}s, {st}")
    for b in bad:
        print("   ", b)
    if lost:
        print("    lost:", lost)
