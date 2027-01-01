"""One way to check a clip, used by both qa.py and the browser page."""
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VIDEO = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"}


def load_config(path=None):
    with open(path or ROOT / "config.toml", "rb") as f:
        return tomllib.load(f)


def find_clips(target):
    target = Path(target)
    if target.is_file():
        return [target]
    return sorted(p for p in target.iterdir() if p.is_file() and p.suffix.lower() in VIDEO
                  and not p.name.startswith("._"))      # ._ files are Mac leftovers, not videos


class Engine:
    """Keeps the slow-to-load parts between clips."""

    def __init__(self):
        self.reader = self.listener = None
        self.words, self.words_key = None, None

    def _glossary(self, path):
        from .checks import Words
        path = Path(path)
        k = (str(path), path.stat().st_mtime_ns if path.exists() else 0)
        if k != self.words_key:
            self.words, self.words_key = Words(path), k
        return self.words

    def check(self, clip, checker=None, audio=True, old_style=False, glossary=None,
              log=print, progress=None, stop=None):
        """Returns pipeline.Result. Raises pipeline.Stopped if `stop()` becomes true."""
        from . import pipeline
        cfg = load_config()
        if checker:
            cfg["checker"]["use"] = checker
        if old_style:
            cfg["punctuation"], cfg["numbers"] = {}, {"house_standard": False}
        words = self._glossary(glossary or ROOT / cfg["files"]["glossary"])
        if self.reader is None:
            from .reader import Reader
            self.reader = Reader()
        listener = None
        if cfg["audio"]["enabled"] and audio:
            if self.listener is None:
                from .audio import Listener
                self.listener = Listener(cfg["audio"])
            listener = self.listener
        try:
            return pipeline.run(clip, cfg, self.reader, words, log, listener, progress, stop)
        except pipeline.Stopped:
            if listener:
                listener.close()          # waits for the transcription to let go first
            raise
