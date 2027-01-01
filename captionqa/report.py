"""Writes one self-contained HTML report per clip.

Each text is in the file twice, in English and Nepali, and a button at the top shows one of them.
Caption words are only ever in English."""
import base64
import datetime
import html
import json
import os
from pathlib import Path

import cv2

from . import nepali
from .checks import PROBLEM

CSS = """
:root{--bg:#f6f7f9;--card:#fff;--ink:#1b1f24;--dim:#5d6673;--line:#dfe3e8;--bad:#b3261e;--badbg:#fdeceb;
--ask:#8a5a00;--askbg:#fff4dc;--ok:#1c6b3a}
@media(prefers-color-scheme:dark){:root{--bg:#13161C;--card:#1C2028;--ink:#F1F5F9;--dim:#94A3B8;--line:#2D333D;
--bad:#EF7777;--badbg:#3A2529;--ask:#F2D35B;--askbg:#3A3526;--ok:#78D6A3}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 Inter,system-ui,"Segoe UI",sans-serif}
main{max-width:980px;margin:0 auto;padding:28px 20px 60px}h1{font-size:24px;margin:0 0 4px;overflow-wrap:anywhere}
h2{font-size:19px;margin:36px 0 12px}.dim{color:var(--dim)}.warn{background:var(--badbg);color:var(--bad);
padding:12px 16px;border-radius:8px;margin:16px 0}.card{display:flex;gap:18px;background:var(--card);
border:1px solid var(--line);border-radius:10px;padding:16px;margin:0 0 14px}.card img{width:150px;height:auto;
border-radius:6px;flex:none;align-self:flex-start}.card>div{min-width:0;flex:1}.time{font-weight:600;font-variant-numeric:tabular-nums}
.shown{text-transform:uppercase;font-size:20px;font-weight:700;margin:6px 0;overflow-wrap:anywhere}mark{background:var(--badbg);color:var(--bad);
padding:0 4px;border-radius:4px}.review mark{background:var(--askbg);color:var(--ask)}.tag{font-size:13px;color:var(--dim);margin-left:8px}
.card p{margin:4px 0}.wrap{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:10px}
table{border-collapse:collapse;width:100%;font-size:15px}th,td{text-align:left;padding:7px 12px;border-top:1px solid var(--line);
vertical-align:top}th{border-top:0;color:var(--dim);font-weight:600}td.n{font-variant-numeric:tabular-nums;white-space:nowrap}
.failed{color:var(--bad);font-weight:600}.skipped{color:var(--ask);font-weight:600}.ok{color:var(--ok)}
html[data-lang=en] .ne,html[data-lang=ne] .en{display:none}
.ne{font-family:"Nirmala UI","Noto Sans Devanagari","Kohinoor Devanagari",Mangal,sans-serif;line-height:1.65}
#lang{float:right;font:inherit;font-size:13px;font-weight:500;text-transform:uppercase;background:var(--card);color:var(--ink);border:1px solid var(--line);border-radius:7px;padding:5px 12px;cursor:pointer}
@media(max-width:560px){.card img{width:96px}.shown{font-size:17px}}
"""


def e(s):
    return html.escape(str(s))


def both(en, ne):
    return f'<span class="en">{e(en)}</span><span class="ne" lang="ne">{e(ne)}</span>'


def ui(text, *a):
    return both(text.format(*a), nepali.ui(text, *a))


def said(text):
    return both(text, nepali.say(text))


SWITCH = """<script>
const h=document.documentElement,b=document.getElementById("lang");
function show(l){h.dataset.lang=h.lang=l;b.textContent=l==="ne"?"English":"नेपाली"}
b.onclick=()=>show(h.dataset.lang==="ne"?"en":"ne");
show(/^#(en|ne)$/.test(location.hash)?location.hash.slice(1):h.dataset.lang);
</script>"""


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
    hint = f'<p class="dim">{ui("Possibly meant:")} {e(f.hint)}</p>' if f.hint else ""
    why = "".join(f"<p>{both(w, nepali.why(w, f.kind))}</p>" for w in f.why.split("\n"))
    return (f'<div class="card {f.level}">{_img(res.shots.get(f.caps[0]))}<div>'
            f'<span class="time">{ui("{0} to {1}", t(a.start), t(b.end))}</span> <span class="dim">({a.start:.1f}s)</span>'
            f'<span class="tag">{both(f.kind, nepali.kinds(f.kind))}</span><div class="shown">{_shown(res, f)}</div>{why}{hint}</div></div>')


def _heads(*names):
    return "".join(f"<th>{ui(n)}" for n in names)


def _step(text, s):
    return both(text.format(s.name), nepali.ui(text, nepali.say(s.name)))


MARK = ("<!--answers-->", "<!--/answers-->")


def mark(path, flags):
    """Puts the answers given on the page into a saved report. `flags` is in the order of the result;
    the report shows the problems first and then the rest."""
    path = Path(path)
    text = path.read_text("utf-8")
    a = text.find(MARK[0])
    if a >= 0:
        text = text[:a] + text[text.index(MARK[1]) + len(MARK[1]):]
    answers = [f["answer"] for lv in (True, False) for f in flags if (f["level"] == "problem") == lv]
    if any(answers):
        words = {"typo": ["Real typo", nepali.ui("Real typo")], "fine": ["Not a typo", nepali.ui("Not a typo")]}
        total = "{0} marked as real typos, {1} as not typos, {2} not answered."
        n = [answers.count("typo"), answers.count("fine"), answers.count("")]
        block = MARK[0] + """<style>.mark{display:inline-block;font-size:13px;font-weight:600;padding:1px 9px;border-radius:6px;margin-left:8px;
background:var(--badbg);color:var(--bad)}.mark.fine{background:var(--line);color:var(--dim)}.card.fine{opacity:.6}.tally{font-weight:600;margin-top:8px}
html[data-lang=ne] .m-en,html:not([data-lang=ne]) .m-ne{display:none}</style><script>(()=>{
const A=%s,W=%s,T=%s,two=(w,box)=>{for(const[i,l]of["en","ne"].entries()){const s=document.createElement("span");s.className="m-"+l;s.textContent=w[i];box.append(s)}return box};
document.querySelectorAll(".card").forEach((c,i)=>{if(!A[i])return;c.classList.add(A[i]);const b=document.createElement("span");b.className="mark "+A[i];
c.querySelector(".time").parentNode.insertBefore(two(W[A[i]],b),c.querySelector(".shown"))});
const d=document.createElement("div");d.className="tally";document.querySelector("h1").nextElementSibling.after(two(T,d))})()</script>""" % tuple(
            json.dumps(x, ensure_ascii=False) for x in (answers, words, [total.format(*n), nepali.ui(total, *n)])) + MARK[1]
        text = text.replace("</html>", block + "</html>") if "</html>" in text else text + block
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, "utf-8")
    os.replace(tmp, path)


def write(res, folder, stem=None, language="en"):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    name = Path(res.path).name
    bad = [f for f in res.flags if f.level == PROBLEM]
    ask = [f for f in res.flags if f.level != PROBLEM]
    failed = [s for s in res.steps if s.state == "failed"]
    skipped = [s for s in res.steps if s.state == "skipped"]
    p = [f'<!doctype html><html lang="{language}" data-lang="{language}"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
         f"<title>Captions: {e(name)}</title><style>{CSS}</style><main><button id=lang></button><h1>{e(name)}</h1>"]
    p.append(f'<div class="dim">' + ui("{0} problems, {1} to review, {2} captions read. Checked {3}. The video was not changed.",
                                   len(bad), len(ask), len(res.caps), f"{datetime.datetime.now():%Y-%m-%d, %H:%M}") + "</div>")
    for s in failed:
        p.append(f'<div class="warn"><b>{_step("{0} did not run.", s)}</b> '
                 f'{both(s.detail + ".", nepali.say(s.detail) + "।")} '
                 f'{ui("Mistakes this check would find may be missing from this report.")}</div>')
    for s in skipped:
        p.append(f'<div class="warn"><b>{_step("{0} was skipped:", s)}</b> '
                 f'{both(s.detail + ".", nepali.say(s.detail) + "।")}</div>')
    for s in res.screens:
        t = res.info.timecode
        text = f"{s.kind} not checked, {t(s.start)} to {t(s.end)}."
        p.append(f'<p class="dim">{said(text)}</p>')
    if res.info:
        base = round(res.info.fps)
        p.append(f'<p class="dim">' + ui(
            "Times are seconds:frames at {0} frames per second, as in the editing timeline.", base) + "</p>")
    if res.caps:
        p.append(f"<h2>{ui('Problems')}</h2>")
        p += [_card(res, f) for f in bad] or [f'<p class="dim">{ui("None found.")}</p>']
        p.append(f"<h2>{ui('Needs review')}</h2>")
        p += [_card(res, f) for f in ask] or [f'<p class="dim">{ui("Nothing to review.")}</p>']
        level = {}
        for f in ask + bad:
            for i in f.caps:
                level[i] = f.level
        p.append(f"<h2>{ui('Every caption read')}</h2><div class=wrap><table><tr><th>#{_heads('Time', 'Shown', 'Notes')}</tr>")
        for i, c in enumerate(res.caps):
            note = [said(c.note)] if c.note else []
            if i in level:
                note.insert(0, ui("Problem." if level[i] == PROBLEM else "Needs review."))
            p.append(f'<tr><td class=n>{c.n}<td class=n>{res.info.timecode(c.start)}<td>{e(c.check_text)}'
                     f"<td>{' '.join(note)}</tr>")
        p.append("</table></div>")
    if res.dismissed:
        p.append(f"<h2>{ui('Audio differences not flagged')}</h2><p class=dim>"
                 + ui("The audio sounded different here, but the caption was judged fine.")
                 + f"</p><div class=wrap><table><tr>{_heads('Time', 'Shown', 'Audio', 'Reason')}</tr>")
        for i, a, b, why in res.dismissed:
            p.append(f"<tr><td class=n>{res.info.timecode(res.caps[i].start)}<td>{ui(a) if a == '(nothing shown)' else e(a)}"
                     f"<td>{e(b) if b else ui('(nothing)')}<td>{both(why, nepali.not_flagged(why))}</tr>")
        p.append("</table></div>")
    if res.heard:
        p.append(f"<h2>{ui('What the audio says')}</h2><p>{e(' '.join(h.text for h in res.heard))}</p>")
    p.append(f"<h2>{ui('Checks')}</h2><div class=wrap><table><tr>{_heads('Check', 'Result', 'Details')}</tr>")
    word = {"ok": "Ran", "failed": "Did not run", "skipped": "Skipped"}
    for s in res.steps:
        p.append(f'<tr><td>{said(s.name)}<td class="{s.state}">{ui(word[s.state])}<td>{said(s.detail)} ({s.seconds:.0f}s)</tr>')
    p.append(f"</table></div><p class=dim>{ui('Took {0} seconds.', round(res.seconds))}</p></main>{SWITCH}</html>")
    out = folder / f"{stem or Path(res.path).stem}.html"
    out.write_text("".join(p), "utf-8")
    return out
