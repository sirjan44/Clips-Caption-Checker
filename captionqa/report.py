"""Writes one self-contained HTML report per clip."""
import base64
import datetime
import html
from pathlib import Path

import cv2

from .checks import PROBLEM

CSS = """
:root{--bg:#f6f7f9;--card:#fff;--ink:#1b1f24;--dim:#5d6673;--line:#dfe3e8;--bad:#b3261e;--badbg:#fdeceb;
--ask:#8a5a00;--askbg:#fff4dc;--ok:#1c6b3a}
@media(prefers-color-scheme:dark){:root{--bg:#14171b;--card:#1d2126;--ink:#e8ebef;--dim:#9aa4b1;--line:#30363d;
--bad:#ff8f87;--badbg:#3a1f1e;--ask:#f0c066;--askbg:#362b14;--ok:#7fd6a0}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,"Segoe UI",sans-serif}
main{max-width:980px;margin:0 auto;padding:28px 20px 60px}h1{font-size:24px;margin:0 0 4px;overflow-wrap:anywhere}
h2{font-size:19px;margin:36px 0 12px}.dim{color:var(--dim)}.warn{background:var(--badbg);color:var(--bad);
padding:12px 16px;border-radius:8px;margin:16px 0}.card{display:flex;gap:18px;background:var(--card);
border:1px solid var(--line);border-radius:10px;padding:16px;margin:0 0 14px}.card img{width:150px;height:auto;
border-radius:6px;flex:none;align-self:flex-start}.card>div{min-width:0;flex:1}.time{font-weight:600;font-variant-numeric:tabular-nums}
.shown{font-size:20px;font-weight:700;margin:6px 0;overflow-wrap:anywhere}mark{background:var(--badbg);color:var(--bad);
padding:0 4px;border-radius:4px}.review mark{background:var(--askbg);color:var(--ask)}.tag{font-size:13px;color:var(--dim);margin-left:8px}
.card p{margin:4px 0}.wrap{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:10px}
table{border-collapse:collapse;width:100%;font-size:15px}th,td{text-align:left;padding:7px 12px;border-top:1px solid var(--line);
vertical-align:top}th{border-top:0;color:var(--dim);font-weight:600}td.n{font-variant-numeric:tabular-nums;white-space:nowrap}
.failed{color:var(--bad);font-weight:600}.skipped{color:var(--ask);font-weight:600}.ok{color:var(--ok)}
@media(max-width:560px){.card img{width:96px}.shown{font-size:17px}}
"""


def e(s):
    return html.escape(str(s))


def _img(frame, width=360):
    if frame is None:
        return ""
    h, w = frame.shape[:2]
    small = cv2.resize(frame, (width, int(h * width / w)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 82])
    return f'<img alt="Frame showing the caption" src="data:image/jpeg;base64,{base64.b64encode(buf).decode()}">'


def _shown(res, f):
    """The caption text with the flagged words marked."""
    out = []
    for i in range(f.caps[0], f.caps[-1] + 1):
        ws = [f"<mark>{e(w)}</mark>" if (i, j) in f.keys else e(w)
              for j, w in enumerate(res.caps[i].check_text.split())]
        out.append(" ".join(ws))
    return " / ".join(out).replace("</mark> <mark>", " ")


def _card(res, f):
    t = res.info.timecode
    a, b = res.caps[f.caps[0]], res.caps[f.caps[-1]]
    hint = f'<p class="dim">Possibly meant: {e(f.hint)}</p>' if f.hint else ""
    why = "".join(f"<p>{e(w)}</p>" for w in f.why.split("\n"))
    return (f'<div class="card {f.level}">{_img(res.shots.get(f.caps[0]))}<div>'
            f'<span class="time">{t(a.start)} to {t(b.end)}</span> <span class="dim">({a.start:.1f}s)</span>'
            f'<span class="tag">{e(f.kind)}</span><div class="shown">{_shown(res, f)}</div>{why}{hint}</div></div>')


def write(res, folder, stem=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    name = Path(res.path).name
    bad = [f for f in res.flags if f.level == PROBLEM]
    ask = [f for f in res.flags if f.level != PROBLEM]
    failed = [s for s in res.steps if s.state == "failed"]
    skipped = [s for s in res.steps if s.state == "skipped"]
    p = [f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
         f"<title>Captions: {e(name)}</title><style>{CSS}</style><main><h1>{e(name)}</h1>"]
    p.append(f'<div class="dim">{len(bad)} problems, {len(ask)} to review, {len(res.caps)} captions read. '
             f'Checked {datetime.datetime.now():%d %b %Y, %H:%M}. The video was not changed.</div>')
    for s in failed:
        p.append(f'<div class="warn"><b>{e(s.name)} did not run.</b> {e(s.detail)}. '
                 "Mistakes this check would find may be missing from this report.</div>")
    for s in skipped:
        p.append(f'<div class="warn"><b>{e(s.name)} was skipped:</b> {e(s.detail)}.</div>')
    if res.info:
        base = round(res.info.fps)
        p.append(f'<p class="dim">Times are seconds:frames at {base} frames per second, as in the editing timeline.</p>')
    if res.caps:
        p.append("<h2>Problems</h2>")
        p += [_card(res, f) for f in bad] or ['<p class="dim">None found.</p>']
        p.append("<h2>Needs review</h2>")
        p += [_card(res, f) for f in ask] or ['<p class="dim">Nothing to review.</p>']
        level = {}
        for f in ask + bad:
            for i in f.caps:
                level[i] = f.level
        p.append("<h2>Every caption read</h2><div class=wrap><table><tr><th>#<th>Time<th>Shown<th>Notes</tr>")
        for i, c in enumerate(res.caps):
            note = [c.note] if c.note else []
            if i in level:
                note.insert(0, "Problem" if level[i] == PROBLEM else "Needs review")
            p.append(f'<tr><td class=n>{c.n}<td class=n>{res.info.timecode(c.start)}<td>{e(c.check_text)}'
                     f"<td>{e(' '.join(note))}</tr>")
        p.append("</table></div>")
    if res.dismissed:
        p.append("<h2>Audio differences not flagged</h2><p class=dim>The audio sounded different here, but the caption "
                 "was judged fine.</p><div class=wrap><table><tr><th>Time<th>Shown<th>Audio<th>Reason</tr>")
        for i, a, b, why in res.dismissed:
            p.append(f"<tr><td class=n>{res.info.timecode(res.caps[i].start)}<td>{e(a)}<td>{e(b or '(nothing)')}<td>{e(why)}</tr>")
        p.append("</table></div>")
    if res.heard:
        p.append(f"<h2>What the audio says</h2><p>{e(' '.join(h.text for h in res.heard))}</p>")
    p.append("<h2>Checks</h2><div class=wrap><table><tr><th>Check<th>Result<th>Details</tr>")
    word = {"ok": "Ran", "failed": "Did not run", "skipped": "Skipped"}
    for s in res.steps:
        p.append(f'<tr><td>{e(s.name)}<td class="{s.state}">{word[s.state]}<td>{e(s.detail)} ({s.seconds:.0f}s)</tr>')
    p.append(f"</table></div><p class=dim>Took {res.seconds:.0f} seconds.</p></main></html>")
    out = folder / f"{stem or Path(res.path).stem}.html"
    out.write_text("".join(p), "utf-8")
    return out
