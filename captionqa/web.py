"""The browser page: a small server that only this computer can reach.

Videos are opened for reading only. Everything the page saves goes into the data folder."""
import datetime
import hashlib
import json
import os
import queue
import re
import secrets
import shutil
import subprocess
import sys
import threading
import traceback
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .engine import ROOT, VIDEO, Engine, find_clips, load_config

PAGE = Path(__file__).with_name("page.html")
MIME = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/mp4", ".webm": "video/webm",
        ".mkv": "video/x-matroska", ".avi": "video/x-msvideo"}
MAIN = "Main"       # the name shown for glossary.txt
APP = "caption-checker"


class Refused(Exception):
    """A request that can't be done; the text is shown on the page."""


def save(path, data):
    """Writes a file completely or not at all."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
    os.replace(tmp, path)


def load(path, default):
    try:
        return json.loads(path.read_text("utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError):
        # Keep a damaged file so nothing is lost, and start fresh.
        try:
            os.replace(path, path.with_name(path.name + ".damaged"))
        except OSError:
            pass
        return default


class App:
    def __init__(self, data=None):
        self.data = Path(data) if data else ROOT / "data"
        self.lock = threading.RLock()
        self.clips = load(self.data / "clips.json", [])
        self.answers = load(self.data / "answers.json", {})
        self.settings = {"glossary": MAIN, "checker": load_config()["checker"]["use"], "audio": True,
                         **load(self.data / "settings.json", {})}
        for c in self.clips:
            c["status"] = ""
        self.live = {}                # clip id -> {"progress", "stage"} while it is checked
        self.todo = queue.Queue()
        self.stopping = threading.Event()
        self.current = None
        threading.Thread(target=self._work, daemon=True).start()

    # ------------------------------------------------------------------ clips
    def _save_clips(self):
        save(self.data / "clips.json", self.clips)

    def clip(self, cid):
        for c in self.clips:
            if c["id"] == cid:
                return c
        raise Refused("That clip is no longer in the list.")

    def add(self, paths):
        new = []
        with self.lock:
            have = {c["id"] for c in self.clips}
            for p in paths:
                p = Path(os.path.abspath(p))
                cid = hashlib.sha1(os.path.normcase(str(p)).encode("utf-8", "surrogatepass")).hexdigest()[:12]
                if cid not in have:
                    have.add(cid)
                    self.clips.append({"id": cid, "path": str(p), "name": p.name, "status": "", "summary": None})
                    new.append(cid)
            self._save_clips()
        return new

    def add_from(self, target):
        t = Path(target)
        if t.is_dir():
            found = find_clips(t)
            if not found:
                raise Refused(f"There are no videos in {t}.")
            return self.add(found)
        if t.suffix.lower() not in VIDEO or not t.is_file():
            raise Refused(f"{t.name} is not a video this app can open.")
        return self.add([t])

    def remove(self, cid):
        """Takes a clip off the list. The video itself is only deleted if it is our own dropped copy."""
        with self.lock:
            c = self.clip(cid)
            if c["status"]:
                raise Refused("This clip is waiting or being checked. Press Stop first.")
            self.clips.remove(c)
            self.answers.pop(cid, None)
            self._save_clips()
            save(self.data / "answers.json", self.answers)
        shutil.rmtree(self.data / "results" / cid, ignore_errors=True)
        copies = (self.data / "dropped").resolve()
        folder = Path(c["path"]).resolve().parent
        if folder.parent == copies:
            shutil.rmtree(folder, ignore_errors=True)

    def clear(self):
        with self.lock:
            if self.current or any(c["status"] for c in self.clips):
                raise Refused("Clips are still being checked. Press Stop first.")
            for c in list(self.clips):
                self.remove(c["id"])

    # --------------------------------------------------------------- checking
    def check(self, ids):
        with self.lock:
            opts = dict(self.settings)
            for cid in ids:
                c = self.clip(cid)
                if not c["status"]:
                    c["status"], c["error"] = "waiting", ""
                    self.todo.put((cid, opts))

    def stop(self):
        with self.lock:
            while True:
                try:
                    cid, _ = self.todo.get_nowait()
                except queue.Empty:
                    break
                for c in self.clips:
                    if c["id"] == cid:
                        c["status"] = ""
            if self.current:
                self.stopping.set()
                self.clip(self.current)["status"] = "stopping"

    def _work(self):
        engine = Engine()
        while True:
            cid, opts = self.todo.get()
            with self.lock:
                c = next((c for c in self.clips if c["id"] == cid and c["status"] == "waiting"), None)
                if not c:
                    continue
                self.stopping.clear()
                self.current, c["status"] = cid, "checking"
                self.live[cid] = {"progress": 0, "stage": "starting"}
            try:
                self._check_one(engine, c, opts)
            except BaseException as e:      # includes pipeline.Stopped
                if type(e).__name__ != "Stopped":
                    traceback.print_exc()
                    c["error"] = f"This clip could not be checked: {e}"
            with self.lock:
                c["status"], self.current = "", None
                self.live.pop(cid, None)
                self._save_clips()

    def _check_one(self, engine, c, opts):
        from . import report
        path, live = Path(c["path"]), self.live[c["id"]]
        if not path.is_file():
            raise RuntimeError("the file is no longer there")
        st = path.stat()

        def log(s):
            print(f"{c['name']}: {s.strip()}", flush=True)
            if not s.strip().startswith("!"):
                live["stage"] = re.sub(r"\.\.\. .*", "", s.strip())
        res = engine.check(path, opts["checker"], opts["audio"], False,
                           self.glossary_path(opts["glossary"]), log,
                           lambda f: live.update(progress=max(live["progress"], f)), self.stopping.is_set)
        stem = path.stem
        if any(o["id"] != c["id"] and (o.get("report") or "").lower() == f"{stem}.html".lower() for o in self.clips):
            stem = f"{stem} ({c['id'][:4]})"
        out = report.write(res, ROOT / load_config()["files"]["reports"], stem)
        detail = self._detail(res, c["id"])
        detail.update(glossary=opts["glossary"], checker=opts["checker"],
                      checked=datetime.datetime.now().isoformat(timespec="minutes"), size=st.st_size, mtime=st.st_mtime)
        save(self.data / "results" / c["id"] / "result.json", detail)
        with self.lock:
            c["report"] = out.name
            c["summary"] = {"problems": sum(f["level"] == "problem" for f in detail["flags"]),
                            "review": sum(f["level"] != "problem" for f in detail["flags"]),
                            "failed": [s["name"] for s in detail["steps"] if s["state"] == "failed"]}

    def _detail(self, res, cid):
        import cv2

        from .checks import PROBLEM
        t = res.info.timecode if res.info else str
        folder = self.data / "results" / cid
        folder.mkdir(parents=True, exist_ok=True)
        flags, used, level = [], {}, {}
        for f in res.flags:
            a, b = res.caps[f.caps[0]], res.caps[f.caps[-1]]
            shown = [[{"t": w, "bad": (i, j) in f.keys} for j, w in enumerate(res.caps[i].check_text.split())]
                     for i in range(f.caps[0], f.caps[-1] + 1)]
            text = " / ".join(" ".join(w["t"] for w in line) for line in shown)
            key = f"{a.start:.1f}|{f.kind}|{text}"
            used[key] = used.get(key, 0) + 1
            if used[key] > 1:
                key += f"|{used[key]}"
            shot, img = f"{f.caps[0]}.jpg", res.shots.get(f.caps[0])
            if img is not None:
                h, w = img.shape[:2]
                ok, buf = cv2.imencode(".jpg", cv2.resize(img, (540, int(h * 540 / w)), interpolation=cv2.INTER_AREA))
                (folder / shot).write_bytes(buf.tobytes())
            lvl = "problem" if f.level == PROBLEM else "review"
            for i in f.caps:
                level[i] = "problem" if "problem" in (lvl, level.get(i)) else lvl
            flags.append({"key": key, "level": lvl, "kind": f.kind, "start": a.start, "end": b.end, "mid": a.mid,
                          "from": t(a.start), "to": t(b.end), "shown": shown, "text": text, "why": f.why.split("\n"),
                          "hint": f.hint, "word": f.shown, "shot": shot if img is not None else ""})
        return {"flags": flags, "seconds": round(res.seconds),
                "fps": round(res.info.fps) if res.info else 0,
                "captions": [{"n": c.n, "time": t(c.start), "mid": c.mid, "text": c.check_text, "note": c.note,
                              "level": level.get(i, "")} for i, c in enumerate(res.caps)],
                "steps": [{"name": s.name, "state": s.state, "detail": s.detail} for s in res.steps]}

    # ---------------------------------------------------------------- results
    def detail(self, cid):
        c = self.clip(cid)
        d = load(self.data / "results" / cid / "result.json", None)
        if not d:
            return None
        try:
            st = Path(c["path"]).stat()
            d["changed"] = (st.st_size, st.st_mtime) != (d["size"], d["mtime"])
            d["gone"] = False
        except OSError:
            d["changed"], d["gone"] = False, True
        mine = self.answers.get(cid, {})
        for f in d["flags"]:
            f["answer"] = mine.get(f["key"], "")
        return d

    def answer(self, cid, key, value):
        if value not in ("typo", "fine", ""):
            raise Refused("Unknown answer.")
        with self.lock:
            self.clip(cid)
            mine = self.answers.setdefault(cid, {})
            if value:
                mine[key] = value
            else:
                mine.pop(key, None)
            save(self.data / "answers.json", self.answers)

    def score(self):
        """How often the person agreed with the flags, for the clips in the list."""
        out = {"problem": [0, 0], "review": [0, 0]}       # real typos, answered
        for c in list(self.clips):
            for f in (self.detail(c["id"]) or {"flags": []})["flags"]:
                if f["answer"]:
                    out[f["level"]][0] += f["answer"] == "typo"
                    out[f["level"]][1] += 1
        return out

    def fix_list(self, ids):
        out, count, open_flags = [], 0, 0
        for cid in ids:
            d = self.detail(cid)
            if not d:
                continue
            open_flags += sum(not f["answer"] for f in d["flags"])
            rows = [f"{f['from']}  {f['text']}\n    {f['why'][0]}" for f in d["flags"] if f["answer"] == "typo"]
            count += len(rows)
            if rows:
                out.append(self.clip(cid)["name"] + "\n" + "\n".join(rows))
        text = "\n\n".join(out)
        return {"text": text + "\n\nTimes are seconds:frames." if text else "", "count": count, "open": open_flags}

    # --------------------------------------------------------------- glossary
    def glossaries(self):
        d = ROOT / "glossaries"
        return [MAIN] + (sorted(p.stem for p in d.glob("*.txt")) if d.is_dir() else [])

    def glossary_path(self, name):
        if name == MAIN:
            return ROOT / load_config()["files"]["glossary"]
        if not re.fullmatch(r"[^\W_][\w \-&']{0,39}", name) or name != name.strip() \
                or re.fullmatch(r"(?i)main|con|prn|aux|nul|(com|lpt)\d", name):
            raise Refused("Use letters, numbers, spaces and dashes for the glossary name, up to 40 characters.")
        return ROOT / "glossaries" / f"{name}.txt"

    def glossary_text(self, name):
        p = self.glossary_path(name)
        return p.read_text("utf-8-sig") if p.exists() else ""

    def glossary_save(self, name, text, new=False):
        p = self.glossary_path(name)
        with self.lock:
            if new and p.exists():
                raise Refused(f"There is already a glossary called {name}.")
            save(p, text.replace("\r\n", "\n").strip() + "\n")

    def glossary_add(self, name, word):
        word = " ".join(word.replace("#", " ").split())
        if not word or len(word) > 80:
            raise Refused("Type the name first.")
        with self.lock:
            lines = self.glossary_text(name).splitlines()
            if word.lower() not in {l.split("#")[0].strip().lower() for l in lines}:
                self.glossary_save(name, "\n".join([*lines, word]))

    # --------------------------------------------------------------- settings
    def set_settings(self, new):
        ok = {"checker": ("ollama", "claude", "none"), "audio": (True, False),
              "glossary": self.glossaries()}
        with self.lock:
            for k, v in new.items():
                if k not in ok or v not in ok[k]:
                    raise Refused("Unknown setting.")
                self.settings[k] = v
            save(self.data / "settings.json", self.settings)

    def notices(self):
        """What would stop a check from running fully, in plain words."""
        out = []
        if self.settings["checker"] == "ollama":
            o = load_config()["checker"]["ollama"]
            try:
                with urllib.request.urlopen(o["url"].rstrip("/") + "/api/tags", timeout=2) as r:
                    models = {m["name"] for m in json.load(r)["models"]}
                if not {o["model"], o["model"] + ":latest"} & models:
                    out.append(f"Ollama doesn't have the model yet. Run this once: ollama pull {o['model']}")
            except Exception:
                out.append("Ollama isn't running. Open the Ollama app, or the language checks won't run.")
        elif self.settings["checker"] == "claude":
            out.append("Claude is chosen: caption and transcript text is sent to Anthropic and billed to your account.")
        return out

    def state(self):
        with self.lock:
            if self.settings["glossary"] not in self.glossaries():
                self.settings["glossary"] = MAIN
            clips = []
            for c in self.clips:
                n = len(self.answers.get(c["id"], {}))
                clips.append({k: c.get(k) for k in ("id", "name", "path", "status", "summary", "error")}
                             | {"answered": n} | self.live.get(c["id"], {}))
            return {"clips": clips, "busy": bool(self.current) or not self.todo.empty(),
                    "settings": self.settings, "glossaries": self.glossaries()}


# ------------------------------------------------------------------ choosing files
_TK = """
import json, sys, tkinter
from tkinter import filedialog
sys.stdout.reconfigure(encoding="utf-8")
r = tkinter.Tk(); r.withdraw(); r.attributes("-topmost", True); r.update()
if sys.argv[1] == "folder":
    p = filedialog.askdirectory(parent=r, title="Choose a folder of clips"); out = [p] if p else []
else:
    out = list(filedialog.askopenfilenames(parent=r, title="Choose clips", filetypes=[("Videos", sys.argv[2]), ("All files", "*.*")]))
print(json.dumps(out))
"""
_MAC = {"folder": 'POSIX path of (choose folder with prompt "Choose a folder of clips")',
        "files": 'set o to ""\nrepeat with f in (choose file with prompt "Choose clips" with multiple selections allowed)\n'
                 'set o to o & POSIX path of f & linefeed\nend repeat\no'}
_picking = threading.Lock()


def pick(kind):
    """Opens the computer's own file window. A page can't see where files are, so it can't do this itself."""
    if not _picking.acquire(blocking=False):
        raise Refused("The file window is already open. It may be behind this one.")
    try:
        if sys.platform == "darwin":
            r = subprocess.run(["osascript", "-e", 'tell application "System Events" to activate', "-e", _MAC[kind]],
                               capture_output=True, text=True, encoding="utf-8")
            if r.returncode and "-128" in r.stderr:        # Cancel
                return []
            paths = [p for p in r.stdout.splitlines() if p]
        else:
            r = subprocess.run([sys.executable, "-c", _TK, kind, " ".join("*" + v for v in sorted(VIDEO))],
                               capture_output=True, text=True, encoding="utf-8",
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            paths = json.loads(r.stdout) if r.returncode == 0 else []
        if r.returncode:
            print(r.stderr, flush=True)
            raise Refused("The file window could not open. Drag the clips onto the page instead.")
        return paths
    finally:
        _picking.release()


# ------------------------------------------------------------------ requests
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    app = token = None

    def log_message(self, *a):
        pass

    def _head(self, code, kind, size, extra=()):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()

    def _send(self, data, code=200, kind="application/json"):
        body = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
        self._head(code, kind + ("; charset=utf-8" if not kind.startswith(("image", "video")) else ""), len(body))
        self.wfile.write(body)

    def _local(self):
        """Refuses other websites that try to reach this server through the browser."""
        host = self.headers.get("Host", "")
        return host in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}")

    def _run(self, fn):
        try:
            fn()
        except Refused as e:
            self._send({"error": str(e)}, 400)
        except (ConnectionError, TimeoutError):
            self.close_connection = True          # the browser moved on, for example while seeking
        except Exception as e:
            traceback.print_exc()
            try:
                self._send({"error": f"Something went wrong: {e}"}, 500)
            except OSError:
                self.close_connection = True

    def do_GET(self):
        self._run(self._get)

    def do_POST(self):
        self._run(self._post)

    def _get(self):
        if not self._local():
            return self._send({"error": "not allowed"}, 403)
        u = urllib.parse.urlsplit(self.path)
        part = [urllib.parse.unquote(x) for x in u.path.strip("/").split("/")]
        q = urllib.parse.parse_qs(u.query)
        app = self.app
        if u.path == "/":
            return self._send(PAGE.read_text("utf-8").replace("__TOKEN__", self.token).encode(), kind="text/html")
        if part == ["api", "ping"]:
            return self._send({"app": APP, "folder": str(ROOT)})
        if part == ["api", "state"]:
            return self._send(app.state())
        if part == ["api", "notices"]:
            return self._send(app.notices())
        if part == ["api", "score"]:
            return self._send(app.score())
        if part == ["api", "fixlist"]:
            return self._send(app.fix_list(q.get("id") or [c["id"] for c in app.clips]))
        if part == ["api", "glossary"]:
            return self._send({"text": app.glossary_text(q["name"][0])})
        if len(part) == 3 and part[:2] == ["api", "clip"]:
            return self._send(app.detail(part[2]))
        if len(part) == 3 and part[0] == "shot" and re.fullmatch(r"\d+\.jpg", part[2]):
            app.clip(part[1])
            f = app.data / "results" / part[1] / part[2]
            if f.is_file():
                return self._send(f.read_bytes(), kind="image/jpeg")
        if len(part) == 2 and part[0] == "report":
            c = app.clip(part[1])
            f = ROOT / load_config()["files"]["reports"] / (c.get("report") or "none")
            if f.is_file():
                return self._send(f.read_bytes(), kind="text/html")
            raise Refused("The report file is no longer there. Check the clip again to make a new one.")
        if len(part) == 2 and part[0] == "video":
            return self._video(Path(app.clip(part[1])["path"]))
        self._send({"error": "not found"}, 404)

    def _video(self, path):
        """Sends the part of the file the player asks for, so it can jump to any moment."""
        if not path.is_file():
            return self._send({"error": "the file is no longer there"}, 404)
        size = path.stat().st_size
        a, b, code = 0, size - 1, 200
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if m and (m[1] or m[2]):
            if m[1]:
                a, b = int(m[1]), min(int(m[2] or b), b)
            else:
                a = max(0, size - int(m[2]))
            code = 206
            if a > b:
                return self._head(416, "text/plain", 0, [("Content-Range", f"bytes */{size}")])
        extra = [("Accept-Ranges", "bytes")] + ([("Content-Range", f"bytes {a}-{b}/{size}")] if code == 206 else [])
        self._head(code, MIME.get(path.suffix.lower(), "application/octet-stream"), b - a + 1, extra)
        with open(path, "rb") as f:
            f.seek(a)
            left = b - a + 1
            while left > 0:
                block = f.read(min(1 << 18, left))
                if not block:
                    self.close_connection = True
                    break
                self.wfile.write(block)
                left -= len(block)

    def _post(self):
        size = int(self.headers.get("Content-Length") or 0)
        if not self._local() or not secrets.compare_digest(self.headers.get("X-Token", ""), self.token):
            self.close_connection = True
            return self._send({"error": "reload"}, 403)
        u = urllib.parse.urlsplit(self.path)
        app = self.app
        if u.path == "/api/upload":
            q = urllib.parse.parse_qs(u.query)
            return self._send({"added": self._upload(q["name"][0], q.get("stamp", [""])[0], size)})
        if size > 2_000_000:
            self.close_connection = True
            raise Refused("That is too large.")
        d = json.loads(self.rfile.read(size) or b"{}")
        out = {}
        if u.path == "/api/pick":
            added, problems = [], []
            for p in pick("folder" if d.get("kind") == "folder" else "files"):
                try:
                    added += app.add_from(p)
                except Refused as e:
                    problems.append(str(e))
            out = {"added": added, "problem": " ".join(problems)}
        elif u.path == "/api/check":
            app.check(d["ids"])
        elif u.path == "/api/stop":
            app.stop()
        elif u.path == "/api/clear":
            app.clear()
        elif u.path == "/api/remove":
            app.remove(d["id"])
        elif u.path == "/api/answer":
            app.answer(d["id"], d["key"], d["value"])
        elif u.path == "/api/settings":
            app.set_settings(d)
        elif u.path == "/api/glossary":
            app.glossary_save(d["name"], d["text"], d.get("new", False))
        elif u.path == "/api/glossary/add":
            app.glossary_add(d["name"], d["word"])
        else:
            return self._send({"error": "not found"}, 404)
        self._send(out)

    def _upload(self, name, stamp, size):
        """Keeps a copy of a dropped clip, because the browser doesn't say where it came from."""
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
        if Path(name).suffix.lower() not in VIDEO or not size:
            self.close_connection = True
            raise Refused(f"{name or 'That'} is not a video this app can open.")
        if shutil.disk_usage(ROOT).free < size + 1_000_000_000:
            self.close_connection = True
            raise Refused("There is not enough free disk space for a copy. Use Add clips instead.")
        folder = self.app.data / "dropped" / hashlib.sha1(f"{name}|{stamp}|{size}".encode()).hexdigest()[:10]
        folder.mkdir(parents=True, exist_ok=True)
        tmp, left = folder / (name + ".part"), size
        try:
            with open(tmp, "wb") as f:
                while left:
                    block = self.rfile.read(min(1 << 20, left))
                    if not block:
                        raise ConnectionError
                    f.write(block)
                    left -= len(block)
            os.replace(tmp, folder / name)
        finally:
            tmp.unlink(missing_ok=True)
        return self.app.add([folder / name])


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"     # on Windows this would let two copies share a port


def already_open(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=2) as r:
            d = json.load(r)
            return d.get("app") == APP and d.get("folder") == str(ROOT)
    except Exception:
        return False


def serve(port=8765, open_page=True, data=None):
    server = None
    for p in range(port, port + 10):
        if already_open(p):
            print(f"NVN Caption Checker is already open at http://127.0.0.1:{p}")
            if open_page:
                webbrowser.open(f"http://127.0.0.1:{p}")
            return 0
        try:
            server = Server(("127.0.0.1", p), Handler)
            break
        except OSError:
            continue           # another program uses this port
    if not server:
        print("No free port was found. Restart the computer and try again.")
        return 1
    Handler.app, Handler.token = App(data), secrets.token_urlsafe(24)
    url = f"http://127.0.0.1:{server.server_port}"
    print(f"\nNVN Caption Checker is open at {url}\nKeep this window open while you use it. Close it to quit.\n", flush=True)
    if open_page:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0
