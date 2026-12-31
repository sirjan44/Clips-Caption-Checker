"""Makes test clips with made-up typos: tests/made_up/*.mp4

Uses a cropped, enlarged copy of the test clips so the original captions are out of
frame, keeps the real audio, and burns in new captions. The originals are only read.

    python tests/make_typo_clips.py [1 to 6]
"""
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from captionqa.video import ffmpeg_exe  # noqa: E402

CLIPS = {"1": "Clip 1 with typo.mp4", "2": "clip 2 with typo.mp4",
         "3": "Clip 1 with typo.mp4", "4": "clip 2 with typo.mp4",
         "5": "clip 2 with typo.mp4", "6": "test 1.mp4"}
FONTS = [Path.home() / "AppData/Local/Microsoft/Windows/Fonts/Montserrat-Bold.otf",
         Path("C:/Windows/Fonts/Montserrat-Bold.ttf"), Path.home() / "Library/Fonts/Montserrat-Bold.otf",
         Path("/Library/Fonts/Montserrat-Bold.ttf"), Path("C:/Windows/Fonts/arialbd.ttf"),
         Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")]
W, H, FPS = 1080, 1920, 30


def draw(text, font, y):
    im = Image.new("RGBA", (W, 160), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = W / 2
    for k in range(4, 0, -1):
        d.text((x + k, 80 + k), text, font=font, fill=(0, 0, 0, 110), anchor="mm")
    d.text((x, 80), text, font=font, fill=(255, 255, 255, 255), anchor="mm")
    a = np.asarray(im).astype(np.float32)
    return a[..., 2::-1], a[..., 3:] / 255, y - 80


def make(which):
    spec = json.loads((HERE / f"made_up_{which}.json").read_text("utf-8"))
    font = ImageFont.truetype(str(next(f for f in FONTS if f.exists())), 74)
    src = HERE.parent / "test_clips" / CLIPS[which]
    (HERE / "made_up").mkdir(exist_ok=True)
    out = HERE / "made_up" / f"made up {which}.mp4"
    ff = ffmpeg_exe()
    rd = subprocess.Popen([ff, "-v", "error", "-i", str(src), "-an", "-vf",
                           f"crop=iw*0.7:ih*0.7:iw*0.15:0,scale={W}:{H},fps={FPS}", "-f", "rawvideo",
                           "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    wr = subprocess.Popen([ff, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-i", str(src), "-map", "0:v", "-map", "1:a", "-c:a", "copy",
                           "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
                           "-shortest", str(out)], stdin=subprocess.PIPE)
    caps = [(c["start"], c["end"], draw(c["text"], font, int(H * (.49 if c["band"] == "split" else .79))))
            for c in spec]
    n = 0
    while True:
        buf = rd.stdout.read(W * H * 3)
        if len(buf) < W * H * 3:
            break
        t = n / FPS
        f = np.frombuffer(buf, np.uint8).reshape(H, W, 3).copy()
        # Hide what is left of the original split-screen captions.
        f[1230:1440] = cv2.blur(cv2.resize(cv2.resize(f[1230:1440], (36, 7), interpolation=cv2.INTER_AREA), (W, 210)), (41, 41)) // 2
        for a, b, (rgb, al, y) in caps:
            if a <= t < b - 1e-6:
                f = f.copy()
                k = min(1, .5 + (t - a) * FPS * .25)        # two-frame fade in
                part = f[y:y + 160].astype(np.float32)
                f[y:y + 160] = (part * (1 - al * k) + rgb * al * k).astype(np.uint8)
                break
        wr.stdin.write(f.tobytes())
        n += 1
    wr.stdin.close()
    wr.wait()
    print(out, n, "frames")


if __name__ == "__main__":
    for w in sys.argv[1:] or CLIPS:
        make(w)
