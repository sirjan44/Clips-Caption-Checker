"""Opens Clips Caption Checker in your browser. It runs only on this computer.

    python app.py
"""
import argparse
import sys


def main():
    ap = argparse.ArgumentParser(description="Opens Clips Caption Checker in your browser.")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true", help="don't open the page by itself")
    ap.add_argument("--data", help="another folder for the clip list and your answers")
    a = ap.parse_args()
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    missing = []
    for module, package in {"cv2": "opencv-python-headless", "rapidocr": "rapidocr", "onnxruntime": "onnxruntime",
                            "imageio_ffmpeg": "imageio-ffmpeg", "faster_whisper": "faster-whisper",
                            "spellchecker": "pyspellchecker", "rapidfuzz": "rapidfuzz", "jellyfish": "jellyfish"}.items():
        import importlib.util
        if importlib.util.find_spec(module) is None:
            missing.append(package)
    if missing:
        print("These packages are missing: " + ", ".join(missing))
        print("Run the pip install step in README.md, then try again.")
        return 1
    from captionqa.web import serve
    return serve(a.port, not a.no_browser, a.data)


if __name__ == "__main__":
    sys.exit(main())
