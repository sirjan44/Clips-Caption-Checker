# Changelog

## v3.0 - 2 January 2027

**Fewer false alarms**
- Captions are found at any height in the frame. Before, captions outside two fixed positions were never
  read, and their words were reported as missing.
- Spaces are measured between the letters only, so a bright background or slanted text no longer makes two
  words look joined.

**New**
- Numbers and money are checked: `200,000` instead of TWO HUNDRED THOUSAND, `1.5 MILLION` instead of
  A MILLION AND A HALF, and `$50,000` instead of 50,000 DOLLARS.
- The clip list follows your answers: **Not a typo** takes an issue off the count, **Real typo** moves it to
  "to fix", and a finished clip is marked **Reviewed**.
- The clip list empties itself when you close the browser. Closing only the tab keeps it. (Windows only)
- The page tells you when the app was updated but the older version is still running.

The number check and the self-emptying list can be turned off in `config.toml`.

## v2.0 - 1 January 2027

**New design**
- Dark interface with clip thumbnails, an issue panel, batch progress, keyboard shortcuts and a quick
  start guide.
- English and Nepali, switched with the flags at the top right.

**New**
- Disclaimers and branded outros are skipped, and the results say so.
- The fix list can be saved as a text file, and the report shows your answers.

**Fixed**
- Amounts such as `$30M` are no longer reported as spelling mistakes.
- Marking an issue updates the fix list right away.

## v1.0 - 31 December 2026

- First version: finds caption typos by reading the screen and comparing it with the audio. Browser page,
  glossaries, fix list and HTML reports.
