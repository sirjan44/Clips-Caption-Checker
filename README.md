# Clips Caption Checker

Points out caption problems in vertical clips and writes an HTML report for each one.
It never changes a video and never corrects text.

What changed in each version: [CHANGELOG.md](CHANGELOG.md)

## Use

Open **Start Caption Checker.bat** (Windows) or **Start Caption Checker.command** (Mac). A page
opens in your browser. It runs only on this computer. Keep the small black window open while you
work, and close it to quit.

1. Add clips or a folder, or drag them onto the page.
2. Choose the glossary, then press **Check clips**.
3. Click an issue, or its mark on the strip under the video, to see that moment. **Play this part**
   plays it with sound.
4. Mark each issue **Real typo** or **Not a typo**. **Export fix list** gives you the real ones with
   times, to copy or save as a text file.

Shortcuts: J and K go to the next and previous issue, Space plays that part, T and N mark it as a typo
or not, Ctrl+Enter starts the check, [ and ] hide the side panels, ? lists them all. Drag the line
between two panels to resize them, and double-click it to reset.

- The **UK and Nepal flags** at the top right switch the language of the page and its explanations. Caption
  words and suggested words stay in English. The language checker writes its reasons in English, so in
  Nepali a short standard sentence stands in for them; hold the mouse over it to read the original.
  Reports made from now on have the same switch. The Nepali wording is in `captionqa/nepali.py`.
- **Clear all** empties the list, including results and answers. Your videos and the reports stay.
- The list also empties itself when you close the browser. Closing only the tab keeps it. Checks that are
  still running finish first. Save your fix list before you close the browser. To turn this off, change
  `[page]` in `config.toml`. This works on Windows only.
- The page always checks for question marks and full stops. For older clips, use `--old-style` below.
- Glossaries you make on the page go in the `glossaries` folder. "Main" is `glossary.txt`.
- The clip list and your answers are kept in the `data` folder. Clips you drag onto the page are
  copied there. Removing a clip from the list deletes that copy and its answers, never your own video.
- Some formats, such as ProRes, can't play in a browser. They are still checked, and the page shows
  screenshots.

## Use without the page

Windows:

    .venv\Scripts\python qa.py test_clips

Mac:

    .venv/bin/python qa.py test_clips

Give it one clip or a folder. Reports go to `reports/`. Open them in any browser.

| Option | What it does |
|---|---|
| `--checker none` | skip the language checker (`ollama` or `claude` to choose one) |
| `--no-audio` | skip the audio comparison |
| `--old-style` | for older clips: don't check question marks, full stops and how numbers are written |
| `--glossary FILE` | use another glossary, for example one per client |
| `--out FOLDER` | put the reports somewhere else |

**Add brand and people's names to `glossary.txt`**, one per line. If you don't have that file yet, copy
`glossary.example.txt` and rename it. Without them, a correct
name is reported as a spelling mistake.

## Reading the report

- **Problems**: very likely a typo.
- **Needs review**: the app is unsure, so look at the screenshot.
- **Every caption read**: all captions with times, to spot anything it misread.
- **Checks**: what ran. If a step failed, a warning also shows at the top.

Times are seconds:frames, as in the editing timeline. A caption that repeats a word is a
problem even if the speaker stutters, because stutters are not captioned.

Punctuation: a question needs a question mark, and full stops are reported. Abbreviations such as
U.S. are allowed. Other missing punctuation is ignored. To turn either rule off for good, change
`[punctuation]` in `config.toml`.

Numbers and money: amounts are written in numbers (`200,000`, `$50,000`), and from a million up as
`1 MILLION` or `1.5 MILLION`. `$` is used instead of the word dollars. `30M` and `50K` are accepted,
small numbers such as "three people" may stay words, and "a million" on its own is only marked
"needs review", because it can be a figure of speech. To turn this off, change `[numbers]` in `config.toml`.

## Set up on Windows

1. Install Python 3.12 from python.org.
2. In this folder:

       py -3.12 -m venv .venv
       .venv\Scripts\python -m pip install -r requirements.txt

3. Install Ollama from ollama.com, then:

       ollama pull qwen3:8b

## Set up on a Mac

Not tested on a Mac yet. Don't copy the `.venv` folder over from Windows.

1. Install Python 3.12 from python.org.
2. In this folder:

       python3.12 -m venv .venv
       .venv/bin/python -m pip install -r requirements.txt

3. Install Ollama from ollama.com, open it once, then:

       ollama pull qwen3:8b

4. If the start file won't open, run this once in this folder. The first time, macOS may also ask you
   to allow it under System Settings, Privacy & Security.

       chmod +x "Start Caption Checker.command"

The first run downloads the speech model (about 1.6 GB). After that, everything runs offline.
Ollama has to be running; if it isn't, the report says so. On a computer with little memory,
set a smaller Ollama model in `config.toml`.

## Using Claude instead of Ollama

Set `use = "claude"` in `config.toml`, or add `--checker claude`. This sends the caption and
transcript text to Anthropic, never the video, and is billed to your Claude Console account.
The default model, Claude Opus 5.6, needs 30-day data retention. This option has not been
tested against the real service yet. Sign in once with:

    ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart

## Limits

- It looks for white, centered captions about 48-50% or 78-80% down the frame, and takes a quick look at
  each clip to find captions at other heights. Other caption colors are not read.
- If a bright background hides the gap between two words, it can't always tell whether the
  space is there. It marks these "needs review".
- A wrong word that is spelled correctly is found mainly by comparing with the audio. With no
  usable audio, most of these will be missed.
- Words that sound nearly the same (FOR / FOUR, WAS / WERE) are often only "needs review".
- Where the audio differs from a caption but the caption makes sense, it is not flagged. The report
  lists these under "Audio differences not flagged".
- It can miss a question, or put the question mark a word early or late. It does not report a question
  mark on something that is not a question.
- The language model can judge borderline cases differently from one day to the next.
- It checks English only.
- It skips a page full of text (a disclaimer) and a flat graphic with lettering at the very end (a
  branded outro), and says so in the results. An outro over moving footage is not recognised. To check
  them too, set `skip = false` under `[end_screens]` in `config.toml`.

## Tests

The tests need the original clips and their caption lists, which are private and not in this repository.

    .venv\Scripts\python tests\test_amounts.py
    .venv\Scripts\python tests\make_typo_clips.py
    .venv\Scripts\python tests\score.py known1 known2 made1 made2 fresh1 fresh2 punct1 punct2

The first line needs no clips and tests how numbers are written. The second rebuilds the made-up clips.
The third reports what was caught, what was missed
and the false alarms.

## Fonts and icons

Inter, Noto Sans Devanagari and JetBrains Mono (SIL Open Font License) and Lucide icons (ISC) are in
`captionqa/ui` with their licences, so the page works offline.
