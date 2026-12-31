"""Points out caption problems in vertical clips. It never changes a video.

    python qa.py <clip or folder>
"""
import argparse
import sys
from pathlib import Path

from captionqa.engine import ROOT, Engine, find_clips, load_config


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Points out caption problems. Never changes a video.")
    ap.add_argument("target", help="a clip, or a folder of clips")
    ap.add_argument("--checker", choices=["ollama", "claude", "none"], help="use this checker instead of the one in config.toml")
    ap.add_argument("--no-audio", action="store_true", help="skip the audio comparison")
    ap.add_argument("--old-style", action="store_true",
                    help="older clips: don't check question marks and full stops")
    ap.add_argument("--glossary", help="use another glossary file")
    ap.add_argument("--out", help="folder for the reports")
    a = ap.parse_args()

    target = Path(a.target)
    if not target.exists():
        sys.exit(f"Not found: {target}")
    clips = find_clips(target)
    if not clips:
        sys.exit(f"No videos in {target}")

    from captionqa import report
    from captionqa.checks import PROBLEM

    out = Path(a.out) if a.out else ROOT / load_config()["files"]["reports"]
    engine, broken = Engine(), 0
    for clip in clips:
        print(f"\n{clip.name}", flush=True)
        r = engine.check(clip, a.checker, not a.no_audio, a.old_style, a.glossary, lambda s: print(s, flush=True))
        for f in r.flags:
            c = r.caps[f.caps[0]]
            shown = " / ".join(r.caps[i].check_text for i in range(f.caps[0], f.caps[-1] + 1))
            print(f"  {'PROBLEM' if f.level == PROBLEM else 'review '}  {r.info.timecode(c.start):>6}  {shown}")
            for w in f.why.split("\n"):
                print(f"                   {w}")
        bad = sum(f.level == PROBLEM for f in r.flags)
        off = [s.name for s in r.steps if s.state != "ok"]
        broken += any(s.state == "failed" for s in r.steps)
        print(f"  {bad} problems, {len(r.flags) - bad} to review, {len(r.caps)} captions, {r.seconds:.0f}s")
        if off:
            print(f"  Did not run: {', '.join(off)}")
        print(f"  Report: {report.write(r, out)}", flush=True)
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
