"""Transcribes the clip with faster-whisper, on this computer."""
import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .video import ffmpeg_exe

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")


@dataclass
class Heard:
    start: float
    end: float
    text: str
    prob: float


def _add_nvidia_dlls():
    """Lets Windows find the GPU libraries that pip installed."""
    if sys.platform != "win32":
        return
    for base in sys.path:
        for d in Path(base).glob("nvidia/*/bin"):
            os.environ["PATH"] = f"{d}{os.pathsep}{os.environ['PATH']}"
            os.add_dll_directory(str(d))


def load_audio(path):
    r = subprocess.run([ffmpeg_exe(), "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000",
                        "-f", "f32le", "-"], capture_output=True)
    if not r.stdout:
        raise RuntimeError("no sound could be read from this file")
    return np.frombuffer(r.stdout, np.float32)


class Listener:
    def __init__(self, cfg):
        _add_nvidia_dlls()
        self.cfg = cfg
        self.model = None
        self.where = ""
        self.lock = threading.Lock()      # the model is never freed while it is working

    def _load(self, device):
        from faster_whisper import WhisperModel
        name = self.cfg["model"] if device == "cuda" else self.cfg["model_without_gpu"]
        kind = "int8_float16" if device == "cuda" else "int8"
        self.model = WhisperModel(name, device=device, compute_type=kind)
        self.where = f"{name} on {'graphics card' if device == 'cuda' else 'processor'}"

    def transcribe(self, path):
        with self.lock:
            return self._transcribe(path)

    def _transcribe(self, path):
        sound = load_audio(path)
        import ctranslate2
        devices = ["cpu"]
        if self.cfg.get("use_gpu", True) and ctranslate2.get_cuda_device_count() > 0:
            devices.insert(0, "cuda")
        if self.model is not None:
            return self._run(sound)
        last = None
        for d in devices:
            try:
                self._load(d)
                return self._run(sound)
            except Exception as e:   # a missing GPU library only shows up here
                last, self.model = e, None
        raise last

    def _run(self, sound):
        # No glossary hint is given: a hint can make it "hear" names that weren't said.
        segs, _ = self.model.transcribe(
            sound, language=self.cfg.get("language", "en"), beam_size=5, word_timestamps=True,
            condition_on_previous_text=False, vad_filter=False)
        return [Heard(w.start, w.end, w.word.strip(), w.probability)
                for s in segs for w in (s.words or []) if w.word.strip()]

    def compare(self, path, heard, diffs):
        # In its own thread: on Windows, using the graphics card from the main thread makes
        # Python crash when it exits.
        with ThreadPoolExecutor(1) as pool:
            pool.submit(self._compare, path, heard, diffs).result()

    def _compare(self, path, heard, diffs):
        """Listens to each difference again and scores both wordings against the sound.
        d["lead"] is how much better the transcript fits than the caption: above 5 is clear,
        near 0 means the two sound alike."""
        import math
        from faster_whisper.audio import pad_or_trim
        from faster_whisper.tokenizer import Tokenizer
        sound, m = load_audio(path), self.model
        tk = Tokenizer(m.hf_tokenizer, m.model.is_multilingual, task="transcribe",
                       language=self.cfg.get("language", "en"))
        for d in diffs:
            i, j = d["span"]
            words = [h.text for h in heard]
            lo, hi = max(0, i - 6), min(len(heard), j + 6)
            d["said"] = " ".join(words[lo:hi])
            d["said_as_shown"] = " ".join(words[lo:i] + [d["cap"].lower()] * bool(d["cap"]) + words[j:hi])
            mid = (heard[i].start + heard[j - 1].end) / 2 if j > i else d["t"]
            f = m.feature_extractor(sound[int(max(0, mid - 5) * 16000):int((mid + 5) * 16000)])
            enc, fit = m.encode(pad_or_trim(f, 3000)), []
            for text in (d["said"], d["said_as_shown"]):
                r = m.model.align(enc, tk.sot_sequence, [tk.encode(" " + text)], min(f.shape[-1], 3000),
                                  median_filter_width=7)[0]
                fit.append(sum(math.log(max(p, 1e-9)) for p in r.text_token_probs))
            d["lead"] = fit[0] - fit[1]

    def close(self):
        """Frees graphics memory before the language model runs."""
        with self.lock:
            self.model = None
            import gc
            gc.collect()
