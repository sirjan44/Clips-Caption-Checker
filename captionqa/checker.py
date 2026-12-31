"""The swappable language checker: Ollama (on this computer) or the Claude API.

Both get text only, never video or audio, and both only point things out.
"""
import copy
import difflib
import json
import re
import urllib.error
import urllib.request

RULES = """You proofread burned-in captions for short video clips. People speak casually.
The captions are shown a few words at a time, so one sentence runs across several captions.

Never report any of these:
- all caps, missing punctuation, missing commas or full stops, missing question marks
- slang and casual speech: GONNA, WANNA, KINDA, CAUSE, AIN'T, LIKE, YOU KNOW
- sentence fragments, run-on sentences, or grammar that is simply how the person talks
- style, tone, or a nicer way to say it"""

JUDGE = RULES + """

A speech recogniser listened to the same clip. For each numbered difference, decide which
wording fits the sentence. The recogniser makes mistakes too, so it is not always right.
Answer with one verdict per number:
- "caption_wrong": the caption wording does not make sense or is clearly the wrong word here, and the audio wording fits
- "caption_ok": the caption wording fits, or both mean the same thing, or the audio wording is worse
- "unclear": both could be right and they mean different things
Give a reason of at most 15 words."""

SCAN = RULES + """

Read the numbered captions as continuous speech. Report only clear mistakes a viewer would notice:
- a wrong word that sounds like the right one (THEIR/THERE, YOUR/YOU'RE, THEN/THAN, AFFECT/EFFECT)
- a word that makes no sense in the sentence because it was misheard
- a missing or wrong small word that breaks the sentence
For each one give the caption number, the exact words as shown, what was probably meant,
and a reason of at most 15 words. If there are no clear mistakes, return an empty list."""

PICK = """Two versions of the same words, spoken casually in a video. They differ in one place.
Decide which version makes sense as real speech. Casual grammar, slang, fragments and missing punctuation are fine.
Pick "same" if both make sense. Give a reason of at most 12 words first."""

PICK_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["answers"],
    "properties": {"answers": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["reason", "better"],
        "properties": {"reason": {"type": "string"},
                       "better": {"type": "string", "enum": ["A", "B", "same"]}}}}}}

JUDGE_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["answers"],
    "properties": {"answers": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["number", "reason", "verdict"],
        "properties": {"number": {"type": "integer"}, "reason": {"type": "string"},
                       "verdict": {"type": "string", "enum": ["caption_wrong", "caption_ok", "unclear"]}}}}}}

SCAN_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["mistakes"],
    "properties": {"mistakes": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["caption", "shown", "meant", "reason"],
        "properties": {"caption": {"type": "integer"}, "shown": {"type": "string"},
                       "meant": {"type": "string"}, "reason": {"type": "string"}}}}}}


class CheckerError(Exception):
    pass


class Ollama:
    def __init__(self, cfg):
        self.url, self.model = cfg["url"].rstrip("/"), cfg["model"]
        self.think = cfg.get("think", True)
        self.name = f"Ollama ({self.model})"

    def ask(self, system, user, schema, most=12):
        # Small models can repeat list items until they are cut off, so the list has a maximum.
        schema = copy.deepcopy(schema)
        for p in schema["properties"].values():
            if p["type"] == "array":
                p["maxItems"] = most
        for seed in (1, 2):
            text = self._send(system, user, schema, seed)
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                pass
        raise CheckerError("Ollama gave an answer that could not be read, twice")

    def _send(self, system, user, schema, seed):
        body = {"model": self.model, "stream": False, "format": schema, "think": self.think,
                "keep_alive": "2m", "options": {"temperature": 0 if seed == 1 else .3, "seed": seed,
                                                "num_ctx": 8192, "num_predict": 3000},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        req = urllib.request.Request(self.url + "/api/chat", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                return json.load(r)["message"]["content"]
        except urllib.error.HTTPError as e:
            raise CheckerError(f"Ollama said: {e.read().decode(errors='replace')[:200]}")
        except (urllib.error.URLError, OSError) as e:
            raise CheckerError(f"Ollama is not reachable at {self.url}. Open the Ollama app and try again. ({e})")


class Claude:
    def __init__(self, cfg):
        self.model, self.effort = cfg["model"], cfg.get("effort", "medium")
        self.name = f"Claude API ({self.model})"

    def ask(self, system, user, schema, most=None):      # "most" is only needed by small models
        import anthropic
        try:
            r = anthropic.Anthropic().beta.messages.create(
                model=self.model, max_tokens=16000, system=system,
                messages=[{"role": "user", "content": user}],
                output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": schema}},
                betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        except anthropic.AuthenticationError:
            raise CheckerError("Claude rejected the sign-in or API key")
        except anthropic.RateLimitError:
            raise CheckerError("Claude is rate limiting this account; try again later")
        except anthropic.APIStatusError as e:
            raise CheckerError(f"Claude API error {e.status_code}: {e.message}")
        except anthropic.APIConnectionError:
            raise CheckerError("could not reach the Claude API; check the internet connection")
        except anthropic.AnthropicError as e:
            raise CheckerError(f"Claude is not set up: {e}")
        except TypeError as e:      # the SDK raises this when no credentials are found
            raise CheckerError(f"Claude is not set up: {e}")
        if r.stop_reason != "end_turn":
            raise CheckerError(f"Claude stopped without a usable answer ({r.stop_reason})")
        return json.loads("".join(b.text for b in r.content if b.type == "text"))


def make(cfg):
    kind = cfg["checker"]["use"].lower()
    if kind == "none":
        return None
    if kind == "ollama":
        return Ollama(cfg["checker"]["ollama"])
    if kind == "claude":
        return Claude(cfg["checker"]["claude"])
    raise CheckerError(f"unknown checker \"{kind}\" in config.toml (use ollama, claude or none)")


def judge(checker, caps, diffs, names):
    """One verdict per audio difference: {index: (verdict, reason)}."""
    items = []
    for n, d in enumerate(diffs, 1):
        a, b = max(0, d["caps"][0] - 3), min(len(caps), d["caps"][-1] + 4)
        said = " ".join(c.check_text for c in caps[a:b])
        items.append(f'{n}. Captions around it: "{said}"\n'
                     f'   Caption wording: "{d["cap"] or "(nothing)"}"\n'
                     f'   Audio wording: "{d["audio"] or "(nothing)"}"\n'
                     f'   Audio around it: "{d["around"]}"')
    user = _names(names) + "\n\n".join(items)
    r = checker.ask(JUDGE, user, JUDGE_SCHEMA, len(diffs))
    return {a["number"] - 1: (a["verdict"], a["reason"]) for a in r["answers"] if 0 < a["number"] <= len(diffs)}


def pick(checker, shown, heard):
    """Which wording makes sense, without saying which is the caption. Asked in both orders,
    because small models favour the second one. Returns ["shown" | "heard" | "same"] * 2."""
    out = []
    for a, b, names in ((shown, heard, {"A": "shown", "B": "heard"}), (heard, shown, {"A": "heard", "B": "shown"})):
        r = checker.ask(PICK, f"A: {a}\nB: {b}", PICK_SCHEMA, 1)["answers"]
        out.append(names.get(r[0]["better"], "same") if r else "same")
    return out


PUNCTUATE = """Split this raw speech transcript into punctuated sentences, in order, using the same words.
Every question ends with a question mark, including quoted questions."""

PUNCTUATE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["sentences"],
                    "properties": {"sentences": {"type": "array", "items": {"type": "string"}}}}


def questions(checker, caps):
    """The caption word that ends each question: {(caption, word)}. The model punctuates the
    whole text and only the places of its question marks are used."""
    whole = range(len(caps))
    # Small models sometimes garble a long answer, so try again in shorter pieces.
    for size in (len(caps), 30, 15):
        parts = [_questions(checker, caps, whole[i:i + size]) for i in range(0, len(caps), size)]
        if None not in parts:
            return set().union(*parts)
    raise CheckerError("the language checker kept changing the wording, so its question marks can't be placed")


def _questions(checker, caps, idx):
    def plain(x):
        return re.sub(r"[^a-z0-9]", "", x.lower())
    words = [(i, w, plain(x)) for i in idx for w, x in enumerate(caps[i].check_text.split()) if plain(x)]
    said = " ".join(re.sub(r"[.?!]+$", "", x) for i in idx for x in caps[i].check_text.lower().split())
    got = [(plain(x), "?" in x) for x in " ".join(
        checker.ask(PUNCTUATE, f"Split and punctuate this transcript:\n\n{said}", PUNCTUATE_SCHEMA, 150)["sentences"]).split() if plain(x)]
    match = difflib.SequenceMatcher(None, [w[2] for w in words], [g[0] for g in got], False)
    if match.ratio() < .8:
        return None
    return {words[a + k][:2] for a, b, n in match.get_matching_blocks() for k in range(n) if got[b + k][1]}


def scan(checker, caps, names):
    user = _names(names) + "\n".join(f"{c.n}. {c.check_text}" for c in caps)
    return checker.ask(SCAN, user, SCAN_SCHEMA)["mistakes"]


def _names(names):
    return f"Correct names: {', '.join(names)}\n\n" if names else ""
