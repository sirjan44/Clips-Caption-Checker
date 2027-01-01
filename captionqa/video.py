"""Reads frames out of a video with FFmpeg. Only ever reads the source file."""
import re
import shutil
import subprocess
from dataclasses import dataclass

import cv2
import numpy as np

WORK_W = 1080  # frames are analysed at this width


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        exe = shutil.which("ffmpeg")
        if not exe:
            raise RuntimeError("FFmpeg not found. Run: pip install imageio-ffmpeg")
        return exe


@dataclass
class Info:
    path: str
    fps: float
    duration: float
    width: int
    height: int
    has_audio: bool

    @property
    def work_h(self):
        return int(round(self.height * WORK_W / self.width / 2)) * 2

    def timecode(self, t):
        """Seconds:frames, as shown in the editing timeline (25:42)."""
        base = max(1, int(round(self.fps)))
        n = int(round(t * self.fps))
        sec, fr = divmod(n, base)
        m, s = divmod(sec, 60)
        return f"{m}:{s:02d}:{fr:02d}" if m else f"{s:02d}:{fr:02d}"


def frame_at(path, t):
    """One full-resolution frame (BGR), or None past the end."""
    r = subprocess.run(
        [ffmpeg_exe(), "-v", "error", "-ss", f"{max(0, t):.3f}", "-i", str(path),
         "-frames:v", "1", "-f", "image2pipe", "-c:v", "bmp", "-"],
        capture_output=True)
    if not r.stdout:
        return None
    return cv2.imdecode(np.frombuffer(r.stdout, np.uint8), cv2.IMREAD_COLOR)


def probe(path):
    r = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", str(path)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    log = r.stderr
    d = re.search(r"Duration: (\d+):(\d+):([\d.]+)", log)
    f = re.search(r"Video:.*?([\d.]+) fps", log)
    img = frame_at(path, 0)
    if not d or img is None:
        raise RuntimeError("could not read this file as a video")
    h, w = img.shape[:2]  # taken from a real frame so phone rotation is respected
    return Info(str(path), float(f.group(1)) if f else 30.0,
                int(d[1]) * 3600 + int(d[2]) * 60 + float(d[3]), w, h, " Audio: " in log)


def sample_frames(info, rate, top, bottom):
    """Yields (time, image) `rate` times a second: the part of the frame between two heights."""
    H = info.work_h
    a, b = int(H * top) // 2 * 2, int(H * bottom) // 2 * 2
    r = subprocess.run([ffmpeg_exe(), "-v", "error", "-i", info.path, "-vf",
                        f"fps={rate},scale={WORK_W}:{H},crop={WORK_W}:{b - a}:0:{a}",
                        "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True)
    size = (b - a) * WORK_W * 3
    for n in range(len(r.stdout) // size):
        yield n / rate, np.frombuffer(r.stdout, np.uint8, size, n * size).reshape(b - a, WORK_W, 3)


def sample_bands(info, bands, rate):
    """Yields (time, {band: image}) `rate` times a second, cropped to the caption bands."""
    H = info.work_h
    rows = {k: (int(H * a) // 2 * 2, int(H * b) // 2 * 2) for k, (a, b) in bands.items()}
    names = list(rows)
    parts = [f"[0:v]fps={rate},scale={WORK_W}:{H},split={len(names)}" +
             "".join(f"[s{i}]" for i in range(len(names)))]
    for i, k in enumerate(names):
        a, b = rows[k]
        parts.append(f"[s{i}]crop={WORK_W}:{b - a}:0:{a}[c{i}]")
    cs = "".join(f"[c{i}]" for i in range(len(names)))
    parts.append(f"{cs}vstack=inputs={len(names)}[out]" if len(names) > 1 else "[c0]null[out]")
    total = sum(b - a for a, b in rows.values())
    size = total * WORK_W * 3
    p = subprocess.Popen(
        [ffmpeg_exe(), "-v", "error", "-i", info.path, "-filter_complex", ";".join(parts),
         "-map", "[out]", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=size)
    n = 0
    try:
        while True:
            buf = p.stdout.read(size)
            if len(buf) < size:
                break
            img = np.frombuffer(buf, np.uint8).reshape(total, WORK_W, 3)
            out, y = {}, 0
            for k in names:
                h = rows[k][1] - rows[k][0]
                out[k] = img[y:y + h]
                y += h
            yield n / rate, out
            n += 1
        err = p.stderr.read().decode(errors="replace").strip()
        if p.wait() != 0 or n == 0:
            raise RuntimeError(f"FFmpeg stopped early: {err[-300:]}")
    finally:
        if p.poll() is None:
            p.kill()
        p.stdout.close()
        p.stderr.close()
