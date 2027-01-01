"""Runs every step on one clip and collects the results."""
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import jellyfish
from rapidfuzz import fuzz

from . import checker as chk
from . import checks, screens
from .captions import read_captions
from .checks import PROBLEM, REVIEW, Flag, key
from .reader import letters
from .video import frame_at, probe
from .widths import Widths

LOW_PROB = .35      # below this the speech recogniser was mostly guessing
CLEAR_PROB = .9     # heard clearly enough to mention even if the checker disagrees
CLEAR_LEAD = 5      # second listen: the sound clearly fits the transcript, not the caption
SOME_LEAD = 3       # it leans towards the transcript
SURE_PROB = .6      # needed before saying a spoken word is missing from the captions


class Stopped(BaseException):
    """The person pressed Stop. Not an Exception, so no step mistakes it for its own failure."""


@dataclass
class Step:
    name: str
    state: str       # ok, failed, skipped
    detail: str = ""
    seconds: float = 0


@dataclass
class Result:
    path: str
    info: object = None
    caps: list = field(default_factory=list)
    flags: list = field(default_factory=list)
    steps: list = field(default_factory=list)
    shots: dict = field(default_factory=dict)
    heard: list = field(default_factory=list)
    dismissed: list = field(default_factory=list)
    screens: list = field(default_factory=list)      # disclaimers and outros that were not checked
    seconds: float = 0


def run(path, cfg, reader, words, log=print, listener=None, progress=None, stop=None):
    """`progress` is called with a share from 0 to 1; `stop` is asked often whether to give up."""
    t0 = time.time()
    res = Result(str(path))

    def check_stop():
        if stop and stop():
            raise Stopped

    def step(name, fn, *a):
        check_stop()
        if progress and res.steps:
            progress(min(.97, .65 + .025 * len(res.steps)))
        s0 = time.time()
        try:
            out, detail = fn(*a)
            res.steps.append(Step(name, "ok", detail, time.time() - s0))
            return out
        except Exception as e:
            res.steps.append(Step(name, "failed", f"{type(e).__name__}: {e}" if not isinstance(
                e, (RuntimeError, chk.CheckerError)) else str(e)))
            log(f"  ! {name} did not run: {res.steps[-1].detail}")
            return None

    # 1. captions ----------------------------------------------------------
    def captions():
        res.info = probe(path)
        last = [0]

        def tick(t):
            check_stop()
            if progress:
                progress(min(.65, .65 * t / max(.1, res.info.duration)))
            if t - last[0] >= 10:
                last[0] = t
                log(f"  reading captions... {int(t)}s of {int(res.info.duration)}s")
        caps, st = read_captions(res.info, reader, cfg, tick)
        if not caps:
            raise RuntimeError("no captions were found in the caption areas set in config.toml")
        return caps, f"{len(caps)} captions; {st.get('read', 0)} of {st['looked_at']} samples needed OCR"
    log("  reading captions")
    # The audio runs beside the OCR: one uses the graphics card, the other the processor.
    pool = ThreadPoolExecutor(1)
    listening = pool.submit(listener.transcribe, path) if listener else None
    res.caps = step("Read captions (OCR)", captions) or []
    if not res.caps:
        res.seconds = time.time() - t0
        return res
    caps = res.caps

    # 2. audio ---------------------------------------------------------------
    if listening:
        def listen():
            h = listening.result()
            if not h:
                raise RuntimeError("no speech was recognised")
            return h, f"{len(h)} words, {listener.where}"
        log("  listening to the audio")
        res.heard = step("Transcribe audio (faster-whisper)", listen) or []
    else:
        res.steps.append(Step("Transcribe audio (faster-whisper)", "skipped", "turned off in config.toml"))

    # Text that is not captions ------------------------------------------------
    if cfg.get("end_screens", {}).get("skip", True):
        def skip():
            for c in caps:
                c.check_text = c.text
            bands = {k: tuple(v) for k, v in cfg["bands"].items()}
            left, used = screens.split(caps, screens.find(res.info, caps, reader, bands), res.heard)
            t = res.info.timecode
            return (left, used), " ".join(f"{s.kind} not checked, {t(s.start)} to {t(s.end)}." for s in used) or "none found"
        left, res.screens = step("Disclaimers and outros", skip) or (caps, [])
        caps = res.caps = left
        for i, c in enumerate(caps):
            c.n = i + 1
        res.heard = [h for h in res.heard if not any(s.start - .1 <= (h.start + h.end) / 2 < s.end for s in res.screens)]
        if not caps:
            res.steps[0].state, res.steps[0].detail = "failed", "no captions were found outside the disclaimer or outro"
            pool.shutdown(wait=False)
            res.seconds = time.time() - t0
            return res

    # 3. rules -----------------------------------------------------------------
    unclear = _settle_spacing(caps, words, res.heard)
    toks = checks.tokens(caps)
    flags = list(unclear)

    def reread(ci, wi):
        c = caps[ci]
        n = 0
        for l in c.reading.lines:
            k = len(l.text.split())
            if wi < n + k:
                return reader.reread(c.image, l, wi - n)
            n += k
        return {}

    def spell():
        skip = {k for f in unclear for k in f.keys}
        said = {key(h.text) for h in res.heard}
        f, notes = checks.spelling([t for t in toks if (t.cap, t.word) not in skip], words, caps, reread, said)
        keep = []
        for x in f:
            better = [b for a, b in notes.get(x.caps[0], []) if a == x.shown]
            # The letters read differently most of the time AND that is the word spoken: OCR slip.
            if better and key(better[0]) in said:
                c = caps[x.caps[0]]
                c.check_text = c.check_text.replace(x.shown, better[0])
                c.note = f"OCR first read {x.shown}; most re-reads and the audio say {better[0]}."
            else:
                keep.append(x)
        return keep, f"{len(toks)} words checked"
    flags += step("Spelling", spell) or []
    toks = checks.tokens(caps)
    flags += [_said_twice(f, caps, res.heard) for f in
              step("Repeated words", lambda: (checks.repeats(toks, caps), "inside and across captions")) or []]
    flags += step("Names against glossary.txt", lambda: (
        checks.names(toks, words, caps),
        f"{len(words.names)} glossary entries" if words.names else "glossary.txt is empty or missing")) or []

    # 4. audio differences and the language checker ------------------------------
    diffs = []
    if res.heard:
        diffs = step("Compare captions with audio", lambda: (
            (d := checks.audio_differences(toks, caps, res.heard)), f"{len(d)} differences found")) or []
        done = {k for f in flags for k in f.keys if f.kind in ("spelling", "repeated words")}
        for d in diffs:
            d["seconded"] = False
            d["named"] = False
            d["phrase"] = _phrase(res.heard, d)
            d["around"] = " ".join(h.text for h in res.heard if abs((h.start + h.end) / 2 - d["t"]) < 2.5)
        diffs = [d for d in diffs if not (d["keys"] and d["keys"] <= done)]
        stutters = [d for d in diffs if d["kind"] == "missing" and _stutter(d)]
        res.dismissed += [(d["caps"][0], "(nothing shown)", d["audio"], "the speaker repeated a word") for d in stutters]
        diffs = [d for d in diffs if d not in stutters]
        ours = [d for d in diffs if d["cap"] and all(key(w) in words.name_keys for w in d["cap"].split())]
        res.dismissed += [(d["caps"][0], d["cap"], d["audio"], "spelled as in the glossary") for d in ours]
        diffs = [d for d in diffs if d not in ours]
        named = {k for f in flags for k in f.keys if f.kind == "name"}
        for d in diffs:
            d["seconded"] = d["named"] = bool(d["keys"] & named)   # glossary and audio agree: no need to ask
        if diffs:
            step("Listen again to the differences", lambda: (
                listener.compare(path, res.heard, diffs), f"{len(diffs)} places"))
    else:
        res.steps.append(Step("Compare captions with audio", "skipped", "there was no transcript to compare with"))

    verdicts, model = {}, None
    try:
        model = chk.make(cfg)
    except chk.CheckerError as e:
        res.steps.append(Step("Misheard words and grammar", "failed", str(e)))
    if model is None and not any(s.name == "Misheard words and grammar" for s in res.steps):
        res.steps.append(Step("Misheard words and grammar", "skipped", "checker is set to \"none\" in config.toml"))
    if model:
        if listener:
            listener.close()
        if diffs:
            log(f"  asking {model.name} about {len(diffs)} audio differences")
            verdicts = step("Judge audio differences", lambda: (
                chk.judge(model, caps, diffs, words.names), model.name)) or {}
            close = [d for d in diffs if d["cap"] and not d["named"] and d.get("lead", 99) < CLEAR_LEAD]

            def picks():
                for d in close:
                    d["picks"] = chk.pick(model, d["said_as_shown"], d["said"])
                return True, f"{len(close)} where both sound alike"
            if close and verdicts:
                step("Compare both wordings", picks)
        log(f"  asking {model.name} to read the captions")
        read = step("Misheard words and grammar", lambda: (chk.scan(model, caps, words.names), model.name))
        flags += _scan_flags(read or [], caps, diffs, bool(res.heard))
    if cfg.get("numbers", {}).get("house_standard", True):
        flags += step("Numbers and money", lambda: (checks.numbers(toks, caps, res.heard), "200,000, 1.5 MILLION, $50,000")) or []
    style = cfg.get("punctuation", {})
    if style.get("no_full_stops"):
        flags += step("Full stops", lambda: (checks.full_stops(caps), "captions should have none")) or []
    if style.get("question_marks"):
        aloud = checks.asked_aloud(toks, caps, res.heard) if res.heard else None
        asked = step("Find questions", lambda: (chk.questions(model, caps), model.name)) if model else None
        if aloud is None and asked is None:
            res.steps.append(Step("Question marks", "skipped", "needs the audio or a language checker"))
        else:
            flags += step("Question marks", lambda: (checks.question_marks(caps, aloud, asked), "after questions")) or []
    found = _diff_flags(diffs, verdicts, res, model.name if model else "")
    flags += found + _same_again(found, caps, words, res.info)

    check_stop()
    res.flags = _merge(flags, caps)
    for f in res.flags:
        i = f.caps[0]
        if i not in res.shots:
            res.shots[i] = frame_at(path, caps[i].mid)
    pool.shutdown(wait=False)
    res.seconds = time.time() - t0
    return res


# --------------------------------------------------------------------------
def _settle_spacing(caps, words, heard):
    """Decides what to do where a bright background hid the gaps between letters."""
    flags = []
    widths = Widths(caps)
    for i, c in enumerate(caps):
        c.check_text, c.note = c.text, ""
        if c.sure:
            continue
        n = 0
        for l in c.reading.lines:
            shown = l.text.split()
            if not l.sure:
                new = []
                for j, w in enumerate(shown):
                    k = key(w)
                    parts = None if words.known(k) or re.search(r"[-/]", w) else \
                        _audio_split(k, heard, c) or words.splits(k)
                    if not parts:
                        new.append(w)
                        continue
                    fits = widths.lean(c.image, l, len(parts) - 1)
                    if fits == "space":
                        new.append(_cut(w, parts))
                        c.note = f"OCR read {w}; the width of the caption shows it is {_cut(w, parts)}."
                    else:
                        new.append(w)
                        why = (f"\u201c{w}\u201d looks like two words joined together. "
                               "The background hides the gap between the letters")
                        why += (", and the caption is too narrow for a space." if fits == "joined"
                                else ", so a space may be there.")
                        flags.append(Flag("spelling", REVIEW, [i], w, why, {(i, n + j)}, _cut(w, parts)))
                if new != shown:
                    c.check_text = c.check_text.replace(l.text, " ".join(new), 1)
            n += len(shown)
    return flags


def _said_twice(f, caps, heard):
    """Notes a repeat the speaker also says. Still a problem: stutters are not captioned."""
    shown = [key(w) for w in f.shown.split()]
    a, b = caps[f.caps[0]].start - 1, caps[f.caps[-1]].end + 1
    near = [key(h.text) for h in heard if h.end > a and h.start < b]
    if any(near[i:i + len(shown)] == shown for i in range(len(near))):
        f.why += " The speaker also says it this many times, but stutters are not captioned."
    return f


def _stutter(d):
    """True if the words missing from the caption only repeat the words next to them."""
    said, around = [key(w) for w in d["audio"].split()], [key(w) for w in d["phrase"].split()]
    n = len(said)
    return n > 0 and (around[:n] == around[n:2 * n] or around[:1] * n == said or around[-1:] * n == said)


def _audio_split(k, heard, c):
    """The way the audio divides these letters into words, if it has the same letters."""
    near = [key(h.text).replace("'", "") for h in heard if h.end > c.start - 1.5 and h.start < c.end + 1.5]
    bare = k.replace("'", "")
    for a in range(len(near)):
        for b in range(a + 2, min(len(near), a + 5) + 1):
            if "".join(near[a:b]) == bare:
                return near[a:b]
    return None


def _cut(shown, parts):
    out, i = [], 0
    for p in parts:
        n = i
        for ch in p:
            while n < len(shown) and shown[n].lower() != ch:
                n += 1
            n += 1
        out.append(shown[i:n])
        i = n
    out[-1] += shown[i:]
    return " ".join(out)


def _scan_flags(found, caps, diffs, have_audio):
    """Keeps only findings that really are in the captions and change the wording.

    Where the audio agrees with the caption, the words were not misheard, so only words
    that sound the same (THEIR / THERE) are still believable."""
    flags = []
    for m in found:
        i = m["caption"] - 1
        shown = m["shown"].split()
        if not shown or not 0 <= i < len(caps):
            continue
        want = [key(w) for w in shown if key(w)]
        stream = [(a, b, key(w)) for a in range(max(0, i - 1), min(len(caps), i + 3))
                  for b, w in enumerate(caps[a].check_text.split())]
        at = next((k for k in range(len(stream)) if [s[2] for s in stream[k:k + len(want)]] == want), None)
        if at is None or not want:
            continue                                  # quoted something that isn't there
        meant = [key(w) for w in m["meant"].split() if key(w)]
        if "".join(meant).replace("'", "") == "".join(want).replace("'", ""):
            continue                                  # punctuation, capitals or spacing only
        if checks._norm(" ".join(meant)) == checks._norm(" ".join(want)):
            continue
        keys = {(a, b) for a, b, _ in stream[at:at + len(want)]}
        backed = next((d for d in diffs if d["keys"] & keys), None)
        if backed:
            backed["seconded"] = True                 # reported with the audio difference
            continue
        if have_audio and (len(want) != len(meant) or not all(
                a == b or _alike(a, b) for a, b in zip(want, meant))):
            continue
        flags.append(Flag("wording", REVIEW, sorted({a for a, _ in keys}), m["shown"],
                          m["reason"].rstrip(".") + ".", keys, m["meant"].upper()))
    return flags


def _phrase(heard, d):
    """The words heard, with one word either side for context."""
    want = d["audio"].split()
    at = [i for i in range(len(heard)) if [h.text for h in heard[i:i + len(want)]] == want]
    if not want or not at:
        return d["audio"]
    i = min(at, key=lambda i: abs(heard[i].start - d["t"]))
    return " ".join(h.text for h in heard[max(0, i - 1):i + len(want) + 1]).strip(".,")


def _alike(a, b):
    a, b = a.replace("'", ""), b.replace("'", "")
    return jellyfish.metaphone(a) == jellyfish.metaphone(b) and fuzz.ratio(a, b) >= 50


def _same_again(found, caps, words, info):
    """A rare word that was wrong once is probably wrong wherever that caption comes back."""
    out, done = [], {k for f in found for k in f.keys}
    for f in found:
        for i, w in f.keys:
            text = caps[i].check_text.split()
            if f.level != PROBLEM or len(text) < 2 or w >= len(text) or \
                    words.sp.word_usage_frequency(key(text[w])) > 1e-5:
                continue
            for j, c in enumerate(caps):
                if c.check_text == caps[i].check_text and (j, w) not in done:
                    done.add((j, w))
                    out.append(Flag("audio", REVIEW, [j], text[w], f"The same caption was flagged at "
                                    f"{info.timecode(caps[i].start)}, so check it here too.", {(j, w)}, f.hint))
    return out


def _diff_flags(diffs, verdicts, res, checker_name=""):
    flags = []
    for n, d in enumerate(diffs):
        verdict, reason = verdicts.get(n, (None, ""))
        shown = d["cap"] or "(nothing shown)"
        if d["kind"] == "missing" or d["kind"] == "outside":
            why = f"The audio says \u201c{d['audio']}\u201d here, but no caption shows it."
        elif d["kind"] == "extra":
            why = f"\u201c{d['cap']}\u201d is in the caption but was not heard in the audio."
        else:
            why = f"The audio sounds like \u201c{d['phrase']}\u201d."
        level = PROBLEM if verdict == "caption_wrong" and d["prob"] >= LOW_PROB else REVIEW
        if d["seconded"] and d["prob"] >= LOW_PROB:
            level = PROBLEM
            verdict = "caption_wrong"
        if d["kind"] in ("missing", "outside"):
            level = REVIEW
            if d["prob"] < SURE_PROB:
                res.dismissed.append((d["caps"][0], shown, d["audio"], "the speech recogniser was unsure"))
                continue
        lead = d.get("lead")
        if lead is not None and not d["named"]:            # the second listen worked
            if d["kind"] in ("missing", "outside"):
                if verdict == "caption_ok" and lead >= CLEAR_LEAD:
                    verdict, reason = "unclear", ""
            elif lead >= CLEAR_LEAD and d["prob"] >= LOW_PROB:
                level = PROBLEM
                if verdict != "caption_wrong":
                    verdict, reason = "caption_wrong", "A second listen clearly matches this, not the caption"
            elif "heard" not in d.get("picks", ["heard"]) and d["prob"] >= CLEAR_PROB and (
                    verdict == "caption_wrong" or _alike(key(d["cap"]), key(d["audio"]))):      # FOR / FOUR
                flags.append(Flag("audio", REVIEW, d["caps"], shown, why + " The two sound alike, so check which "
                                  "is meant.", d["keys"], d["audio"].upper()))
                continue
            elif "heard" not in d.get("picks", ["heard"]):
                res.dismissed.append((d["caps"][0], shown, d["audio"], "they sound alike and the caption makes sense"))
                continue
            elif verdict == "caption_ok" and lead < SOME_LEAD:
                res.dismissed.append((d["caps"][0], shown, d["audio"], reason))
                continue
        if verdict == "caption_ok" and d["kind"] == "different" and d["prob"] >= CLEAR_PROB:
            reason = f"{checker_name} thought the caption was fine, but the word was heard very clearly"
        elif verdict == "caption_ok":
            res.dismissed.append((d["caps"][0], shown, d["audio"], reason))
            continue
        if verdict is None and d["prob"] < LOW_PROB:
            res.dismissed.append((d["caps"][0], shown, d["audio"], "the speech recogniser was unsure"))
            continue
        if reason and not d["named"]:
            why += " " + reason.rstrip(".") + "."
        flags.append(Flag("audio", level, d["caps"], shown, why, d["keys"], d["audio"].upper()))
    return flags


def _merge(flags, caps):
    """One entry per spot, even if several checks noticed it."""
    out = []
    for f in sorted(flags, key=lambda f: (caps[f.caps[0]].start, f.level != PROBLEM)):
        same = next((o for o in out if o["keys"] & f.keys), None)
        if same is None:
            out.append(dict(flags=[f], keys=set(f.keys)))
        else:
            same["flags"].append(f)
            same["keys"] |= f.keys
    res = []
    for o in out:
        fs = sorted(o["flags"], key=lambda f: f.level != PROBLEM)
        kinds = list(dict.fromkeys(f.kind for f in fs))
        idx = sorted({i for f in fs for i in f.caps})
        top = max((f for f in fs if f.level == fs[0].level), key=lambda f: len(f.keys))
        hint = next((f.hint for f in sorted(fs, key=lambda f: f.kind != "name") if f.hint), "")
        res.append(Flag(" + ".join(kinds), fs[0].level, idx, top.shown,
                        "\n".join(dict.fromkeys(f.why for f in fs)), o["keys"], hint))
    return res
