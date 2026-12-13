"""Converter window: a local web page (this computer only).
Start: start.bat (or python app.py). Closing the window ends the program."""
import json, logging, mimetypes, os, re, shutil, subprocess, sys, threading, time, urllib.parse, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
if sys.stdout is None:                      # started without a console (pythonw): write the log to a file
    _log = ROOT / "app.log"
    # append (so a problem on the first start is not overwritten by the next start); restart the file when it grows
    _mode = "w" if _log.exists() and _log.stat().st_size > 400_000 else "a"
    sys.stdout = sys.stderr = open(_log, _mode, encoding="utf-8", buffering=1)
    print("\n===== start", time.strftime("%Y-%m-%d %H:%M:%S"), "=====")
else:
    sys.stdout.reconfigure(encoding="utf-8")
    if not sys.stdout.isatty():             # started by start.vbs with the output redirected to app.log
        print("\n===== start", time.strftime("%Y-%m-%d %H:%M:%S"), "=====")
try:                                        # hard crashes of the window component end up in the log
    import faulthandler; faulthandler.enable(sys.stderr)
except Exception:
    pass
from mnb import score as S, profiles as P

OUT, INP = ROOT / "out", ROOT / "inputs"
OUT.mkdir(exist_ok=True); INP.mkdir(exist_ok=True)
PORT = int(os.environ.get("MNB_PORT", "8765"))
PYEXE = sys.executable
if PYEXE.lower().endswith("pythonw.exe"):   # child processes need the console version (we read their output)
    PYEXE = PYEXE[:-len("pythonw.exe")] + "python.exe"
LAST_PING = time.time(); BYE_AT = 0.0; WINDOW_MODE = False; WINDOW_CRASHED = False; LAST_PAINT = time.time(); BUILD = "UPD_35"
NOISE = ("WARNING:root", "tensorflow", "oneDNN", "cpu_feature_guard", "To enable the following", "rebuild TensorFlow",
         "Selected model is a bag", "Coremltools", "tflite-runtime", "onnxruntime is not installed")
STEMS = ["bass", "piano", "guitar", "other", "vocals"]
BOOSTY_URL = "https://boosty.to/sigmapabl0/donate"

# --- File copies in the chosen folders ------------------------------------------------------------
# Originals always stay in out/<track>; only a COPY goes to the folder from the settings (if enabled).
SETTINGS_FILE = ROOT / "settings.json"
COPY_KINDS = {"litematic": ".litematic", "nbs": ".nbs"}
SETTINGS = {k: dict(on=False, dir="") for k in COPY_KINDS}


def load_settings():
    try:
        d = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        for k in COPY_KINDS:
            if isinstance(d.get(k), dict):
                SETTINGS[k] = dict(on=bool(d[k].get("on")), dir=str(d[k].get("dir") or ""))
    except Exception:
        pass


def save_settings(new):
    for k in COPY_KINDS:
        if isinstance(new.get(k), dict):
            path = str(new[k].get("dir") or "").strip().strip('"').strip()
            SETTINGS[k] = dict(on=bool(new[k].get("on")), dir=path)
    try:
        SETTINGS_FILE.write_text(json.dumps(SETTINGS, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as e:
        print("Could not save settings:", e)


def copy_outputs(track_dir: Path, kinds, force=False):
    """Copies the finished track files to the chosen folders. Returns a list of messages.
    force=True (the "Copy now" button) copies even if auto-copy is off, but a folder is still required."""
    msgs = []
    for k in kinds:
        cfg = SETTINGS[k]
        if not cfg["dir"] or not (cfg["on"] or force):
            if force:
                msgs.append(f"{COPY_KINDS[k]}: no folder chosen for the copy")
            continue
        files = sorted(track_dir.glob("*" + COPY_KINDS[k]))
        if not files:
            if force:
                msgs.append(f"{COPY_KINDS[k]}: no such file in the track folder yet")
            continue
        try:
            dest = Path(cfg["dir"]).expanduser()
            dest.mkdir(parents=True, exist_ok=True)
            for f in files:
                shutil.copy2(f, dest / f.name)
                msgs.append(f"Copy of {COPY_KINDS[k]}: {dest / f.name}")
        except Exception as e:
            msgs.append(f"Copy of {COPY_KINDS[k]} NOT saved ({e}); the original is safe: {track_dir}")
    return msgs


def pick_folder(start=""):
    """System folder dialog (tkinter in a separate process, so it does not disturb the program window)."""
    code = ("import sys, tkinter as tk\nfrom tkinter import filedialog\nr = tk.Tk(); r.withdraw(); r.attributes('-topmost', True)\n"
            "print(filedialog.askdirectory(initialdir=sys.argv[1] or None, title='Choose a folder for the copy') or '')")
    r = subprocess.run([PYEXE, "-c", code, start], capture_output=True, timeout=600,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), env=dict(os.environ, PYTHONUTF8="1"))
    if r.returncode != 0:
        raise RuntimeError("could not open the folder dialog, type the path manually")
    return os.path.normpath(r.stdout.decode("utf-8", "replace").strip()) if r.stdout.strip() else ""


load_settings()


class Job:
    def __init__(self):
        self.lock = threading.Lock()
        self.id = 0; self.kind = ""; self.status = "idle"; self.log = []; self.rc = None
        self.proc = None; self.track = None; self.progress = 0.0; self.stage = ""; self.cancelled = False
        self.copies = []


JOB = Job()


def update_progress(job: Job, line: str):
    m = re.search(r"(\d+)%\|", line)
    if "Converting" in line:
        job.progress, job.stage = 3, "Preparing the audio"
    elif "Demucs:" in line:
        job.progress, job.stage = 8, "Separating stems (Demucs)"
    elif m and job.kind == "recognize" and job.progress < 50:
        job.progress = max(job.progress, 8 + int(m.group(1)) * 0.42)
        job.stage = "Separating stems (Demucs)"
    elif line.startswith("Recognizing:") or line.startswith("Drums") or "Vocals skipped" in line:
        job.progress = min(92, max(job.progress, 50) + 8)
        job.stage = line.strip()
    elif "Notes recognized" in line:
        job.progress, job.stage = 93, "Cleanup and quantization"
    elif job.kind == "build" and "Model check" in line:
        job.progress, job.stage = 70, "Checking the schematic"
    elif job.kind == "build" and line.startswith("Stretch"):
        job.progress, job.stage = 25, "Placing instruments"
    elif line.startswith("Done") or "Written to" in line or line.startswith("Schematic:"):
        job.progress = 98


def run_job(args, jid):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONUNBUFFERED="1")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.Popen(args, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, env=env, creationflags=flags)
    except Exception as e:
        with JOB.lock:
            JOB.log.append(f"Could not start: {e}"); JOB.status = "error"; JOB.rc = -1
        return
    JOB.proc = proc
    buf = b""
    while True:
        chunk = os.read(proc.stdout.fileno(), 4096)
        if not chunk:
            break
        buf += chunk
        parts = re.split(rb"[\r\n]+", buf)
        buf = parts.pop()
        for raw in parts:
            line = raw.decode("utf-8", "replace").rstrip()
            if not line or any(n in line for n in NOISE):
                continue
            with JOB.lock:
                if JOB.id != jid:
                    return
                JOB.log.append(line)
                update_progress(JOB, line)
    rc = proc.wait()
    with JOB.lock:
        if JOB.id == jid:
            JOB.rc = rc
            JOB.status = "cancelled" if JOB.cancelled else ("done" if rc == 0 else "error")
            if JOB.status == "done":
                JOB.progress = 100
                d = OUT / str(JOB.track)               # recognition creates the .nbs, the build creates the .litematic
                if d.is_dir() and JOB.kind in ("recognize", "build"):
                    JOB.copies = copy_outputs(d, ["nbs"] if JOB.kind == "recognize" else ["litematic"])
                    JOB.log.extend(JOB.copies)


def start_job(kind, args, track):
    with JOB.lock:
        if JOB.status == "running":
            return False
        JOB.id += 1; JOB.kind = kind; JOB.status = "running"; JOB.log = []; JOB.rc = None
        JOB.track = track; JOB.progress = 0; JOB.stage = "Starting"; JOB.cancelled = False; JOB.copies = []
        jid = JOB.id
    threading.Thread(target=run_job, args=(args, jid), daemon=True).start()
    return True


def py(script, *a):
    return [PYEXE, "-u", str(ROOT / script), *map(str, a)]


def common_args(p, for_build):
    """Parameters shared by recognition and build (instruments, repeats, stretch)."""
    try:
        sv = max(0.0, min(40.0, float(p.get("sustain") or 0)))
    except (TypeError, ValueError):
        sv = 0.0
    sv = round(sv * 2) / 2
    a = ["--sustain", (str(sv) if for_build else str(int(sv + 0.5)))]      # build: steps of 0.5 (beta); recognition (.nbs): whole ticks
    st = str(p.get("stretch", "auto")).strip().replace(",", ".")
    if st != "auto":
        a += ["--stretch", str(float(st))]
    for stem, inst in (p.get("inst") or {}).items():
        names = [n for n in (inst if isinstance(inst, list) else [inst]) if n in S.INSTRUMENTS]
        if stem in STEMS and names:
            a += ["--inst", f"{stem}={','.join(names)}"]
    allow = [k for k in (p.get("allow") or []) if k in S.INSTRUMENTS or k in S.DRUM_KEYS]
    if allow:
        a += ["--allow", ",".join(allow)]
    return a


def safe_track(name):
    name = os.path.basename(str(name))
    d = OUT / name
    return d if d.is_dir() else None


def list_tracks():
    res = []
    for d in sorted(OUT.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if (d / "score.json").exists():
            summ = None
            if (d / "build_summary.json").exists():
                try:
                    summ = json.loads((d / "build_summary.json").read_text(encoding="utf-8"))
                except Exception:
                    pass
            res.append(dict(name=d.name, built=(d / "map.html").exists(), summary=summ,
                            mtime=int(d.stat().st_mtime)))
    return res


class H(BaseHTTPRequestHandler):
    server_version = "mnb"

    def log_message(self, *a):
        pass

    def _ok_host(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(body)

    def _file(self, path: Path, download=False):
        if not path.is_file():
            return self._json({"error": "no such file"}, 404)
        data = path.read_bytes()
        ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        if path.suffix in (".html", ".txt", ".json"):
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if download:
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(path.name))
        self.end_headers(); self.wfile.write(data)

    def do_GET(self):
        if not self._ok_host():
            return self._json({"error": "host"}, 403)
        u = urllib.parse.urlparse(self.path); q = urllib.parse.parse_qs(u.query)
        if u.path == "/":
            return self._file(ROOT / "ui" / "index.html")
        if u.path == "/api/meta":
            ins = [dict(key=k, label=v.label, block=v.block, lo=v.lo) for k, v in S.INSTRUMENTS.items()]
            return self._json(dict(profiles=P.PROFILES, base=P.BASE, instruments=ins, stems=STEMS))
        if u.path == "/api/ping":
            global LAST_PING, LAST_PAINT
            LAST_PING = time.time()
            if "paint" in (u.query or ""):          # sent from requestAnimationFrame: the page is really being drawn
                LAST_PAINT = LAST_PING
            return self._json({"ok": True, "window": WINDOW_MODE})
        if u.path == "/api/settings":
            return self._json(SETTINGS)
        if u.path == "/api/tracks":
            return self._json(list_tracks())
        if u.path == "/api/job":
            since = int(q.get("since", ["0"])[0])
            with JOB.lock:
                return self._json(dict(id=JOB.id, kind=JOB.kind, status=JOB.status, rc=JOB.rc, track=JOB.track,
                                       progress=round(JOB.progress, 1), stage=JOB.stage, copies=JOB.copies,
                                       log=JOB.log[since:], total=len(JOB.log)))
        if u.path.startswith("/files/"):
            parts = urllib.parse.unquote(u.path[len("/files/"):]).split("/")
            d = safe_track(parts[0]) if parts else None
            if d and len(parts) == 2 and os.path.basename(parts[1]) == parts[1]:
                return self._file(d / parts[1], download=("dl" in q))
        if u.path == "/api/detect_result":
            f = INP / (os.path.basename(q.get("name", [""])[0]) + ".detect.json")
            return self._file(f)
        self._json({"error": "not found"}, 404)

    def do_POST(self):
        if self.path.startswith("/api/bye"):      # sendBeacon cannot set its own headers: we check the Origin
            origin = self.headers.get("Origin") or ""
            if self._ok_host() and origin in ("", f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"):
                global BYE_AT
                BYE_AT = time.time()
            return self._json({"ok": True})
        if not self._ok_host() or self.headers.get("X-MNB") != "1":
            return self._json({"error": "forbidden"}, 403)
        u = urllib.parse.urlparse(self.path); q = urllib.parse.parse_qs(u.query)
        n = int(self.headers.get("Content-Length") or 0)
        if u.path == "/api/upload":
            if n > 400 * 1024 * 1024:
                return self._json({"error": "file is too large"}, 413)
            name = os.path.basename(urllib.parse.unquote(q.get("name", ["track.mp3"])[0])) or "track.mp3"
            dest = INP / name
            with open(dest, "wb") as f:
                left = n
                while left > 0:
                    b = self.rfile.read(min(1 << 20, left))
                    if not b: break
                    f.write(b); left -= len(b)
            return self._json(dict(name=name, path=str(dest)))
        body = json.loads(self.rfile.read(n) or b"{}") if n else {}
        if u.path == "/api/recognize":
            src = INP / os.path.basename(body.get("name", ""))
            if not src.is_file():
                return self._json({"error": "choose a file first"}, 400)
            p = body.get("params", {})
            a = py("pipeline.py", src, "--out", OUT / src.stem, "--model", "htdemucs" if p.get("model") == "htdemucs" else "htdemucs_6s",
                   "--min-vel", float(p.get("min_vel", 0.15)))
            if p.get("vocals"): a.append("--vocals")
            if p.get("fast"): a.append("--fast")
            if p.get("no_separate"): a.append("--no-separate")
            if p.get("poly"): a += ["--poly", str(int(p["poly"]))]
            a += common_args(p, False)
            return self._json(dict(started=start_job("recognize", a, src.stem)))
        if u.path == "/api/build":
            d = safe_track(body.get("track", ""))
            if not d or not (d / "score.json").exists():
                return self._json({"error": "no recognized track"}, 400)
            p = body.get("params", {})
            mode = p.get("mode") if p.get("mode") in ("snake", "cart-top", "cart-mid", "cart-bottom") else "snake"
            w = max(10, min(400, int(p.get("width") or (100 if mode == "snake" else 10))))
            a = py("build.py", d / "score.json", "--max-lanes", max(1, min(22 if mode == "cart-mid" else 11, int(p.get("max_lanes", 5)))),
                   "--width", w + (w % 2), "--mode", mode)
            try:
                a += ["--cart-trim", str(max(0.8, min(1.25, float(p.get("cart_trim") or 0.97))))]
            except (TypeError, ValueError):
                pass
            try:
                a += ["--cart-shift", str(max(0.0, min(20.0, float(p.get("cart_shift") if p.get("cart_shift") is not None else 3.0))))]
            except (TypeError, ValueError):
                pass
            if p.get("beta"):
                a.append("--beta")
            if p.get("cart_gap"):
                a += ["--cart-gap", str(max(1, min(40, int(p["cart_gap"]))))]
            a += common_args(p, True)
            return self._json(dict(started=start_job("build", a, d.name)))
        if u.path == "/api/detect":
            src = INP / os.path.basename(body.get("name", ""))
            if not src.is_file():
                return self._json({"error": "choose a file first"}, 400)
            return self._json(dict(started=start_job("detect", py("detect.py", src, INP / (src.name + ".detect.json")), src.stem)))
        if u.path == "/api/settings":
            save_settings(body)
            return self._json(SETTINGS)
        if u.path == "/api/pick_folder":
            try:
                return self._json(dict(path=pick_folder(str(body.get("start") or ""))))
            except Exception as e:
                return self._json(dict(error=str(e)), 500)
        if u.path == "/api/copy_now":
            d = safe_track(body.get("track", ""))
            if not d:
                return self._json(dict(error="no such track"), 400)
            return self._json(dict(copies=copy_outputs(d, list(COPY_KINDS), force=True)))
        if u.path == "/api/cancel":
            with JOB.lock:
                if JOB.status == "running" and JOB.proc:
                    JOB.cancelled = True
                    try: JOB.proc.terminate()
                    except Exception: pass
            return self._json({"ok": True})
        if u.path == "/api/open_url":             # only the author's Boosty link; other addresses are not opened
            if body.get("url") == BOOSTY_URL:
                webbrowser.open(BOOSTY_URL)
            return self._json({"ok": True})
        if u.path == "/api/open_map":
            d = safe_track(body.get("track", ""))
            if d and (d / "map.html").exists():
                webbrowser.open(f"http://127.0.0.1:{PORT}/files/{urllib.parse.quote(d.name)}/map.html")
            return self._json({"ok": True})
        if u.path == "/api/open_folder":
            d = safe_track(body.get("track", ""))
            if d:
                try:
                    if os.name == "nt": os.startfile(str(d))
                    else: subprocess.Popen(["xdg-open", str(d)])
                except Exception as e:
                    return self._json({"error": str(e)}, 500)
            return self._json({"ok": True})
        self._json({"error": "not found"}, 404)


def stop_job():
    with JOB.lock:
        if JOB.proc and JOB.status == "running":
            JOB.cancelled = True
            try: JOB.proc.terminate()
            except Exception: pass


def make_server():
    global PORT
    for port in range(PORT, PORT + 12):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", port), H)
            PORT = port
            return srv
        except OSError:
            continue
    raise SystemExit("Could not take a port for the program window")


def browser_watchdog(srv):
    """"Browser" mode: close the program when the tab is closed (or has not answered for a long time)."""
    timeout = float(os.environ.get("MNB_PING_TIMEOUT", "120"))
    while True:
        time.sleep(1.5)
        with JOB.lock:
            busy = JOB.status == "running"
        if busy:
            continue
        now = time.time()
        gone = (BYE_AT and now - BYE_AT > 6 and LAST_PING < BYE_AT) or (now - LAST_PING > timeout)
        if gone:
            print("Tab closed - exiting.", flush=True)
            os._exit(0)


def on_window_crash(w, url):
    """The WebView2 process died (white window). Starts the program again (up to 3 times) when no task is running;
    otherwise (or after 3 failures) continues in an Edge app window / the browser so a running task is not lost."""
    global WINDOW_MODE, LAST_PING
    n = int(os.environ.get("MNB_RESTARTS", "0"))
    with JOB.lock:
        busy = JOB.status == "running"
    threading.Thread(target=lambda: w.destroy(), daemon=True).start()   # may fail on a dead window; harmless
    if os.environ.get("MNB_WV_VARIANT"):
        print("Window crashed (test mode)", flush=True); os._exit(3)
    if not busy and n < 3:
        print(f"Window crashed - restarting the program ({n + 1}/3)", flush=True)
        subprocess.Popen([sys.executable, str(ROOT / "app.py")], cwd=str(ROOT), env=dict(os.environ, MNB_RESTARTS=str(n + 1)),
                         stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        time.sleep(0.5)
        os._exit(0)
    print("Window crashed - continuing in Edge / the browser", flush=True)
    try: (ROOT / "window_failed.flag").write_text(time.strftime("%Y-%m-%d %H:%M:%S"))
    except Exception: pass
    WINDOW_MODE = False
    LAST_PING = time.time()
    if not open_app_window(url):
        webbrowser.open(url)
    browser_watchdog(None)


def run_window(url):
    global LAST_PING
    # The window component (WebView2) sometimes shows a black window on the first starts. Software rendering
    # (no GPU) avoids the usual cause; the watchdog below reloads the page if it stops responding.
    # WebView2 variants (test_window.bat tries them one by one): name -> (browser arguments, own profile folder)
    variants = {"A": ("", False, {}), "B": ("", True, {}),
                "C": ("--disable-gpu --disable-gpu-compositing --disable-features=CalculateNativeWinOcclusion", True, {}),
                "D": ("--disable-gpu", False, {}), "E": ("--use-angle=warp", False, {}),
                "F": ("--disable-features=CalculateNativeWinOcclusion", False, {}),
                "G": ("--disable-smooth-scrolling", False, {}),
                "H": ("--disable-gpu --disable-smooth-scrolling", False, {}),
                "M": ("", False, dict(zoomable=False, text_select=False)),
                "N": ("--disable-gpu", False, dict(zoomable=False, text_select=False))}
    vname = os.environ.get("MNB_WV_VARIANT") or "N"   # N: CPU rendering (the game uses the GPU), no zoom / text selection
    vargs, own_profile, wopts = variants.get(vname, variants["A"])
    if vargs:
        os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", vargs)
    print("Window variant:", vname, "| args:", os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "(none)"), "| own profile:", own_profile, "| options:", wopts)
    try:
        import faulthandler; faulthandler.enable(file=sys.stdout, all_threads=True)   # native crash -> app.log
    except Exception:
        pass
    logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="%(asctime)s %(name)s: %(message)s")
    import webview
    try:
        webview.settings["ALLOW_DOWNLOADS"] = True
    except Exception:
        pass
    # The window stays hidden until the page is loaded and has settled: scrolling during the first second after
    # the start crashed the WebView2 process (white / black window). Off by default (the pause was uncomfortable and did not help); MNB_HIDE=1 turns it on.
    hide = bool(os.environ.get("MNB_HIDE"))
    try:
        w = webview.create_window("Note Block Converter", url, width=1240, height=940, min_size=(900, 600),
                                  **dict(dict(text_select=True, zoomable=True, hidden=hide), **wopts))
    except TypeError:
        hide = False
        w = webview.create_window("Note Block Converter", url, width=1240, height=940, min_size=(900, 600),
                                  **dict(dict(text_select=True, zoomable=True), **wopts))
    state = dict(loaded=0, t0=time.time(), first=0.0)

    def on_loaded():
        state["loaded"] += 1
        state["first"] = state["first"] or time.time()
        print("Window: page loaded", state["loaded"])

    def on_closing():
        with JOB.lock:
            busy = JOB.status == "running"
        if busy:
            try:
                return bool(w.create_confirmation_dialog("Note Block Converter", "A task is running. Close the window and cancel it?"))
            except Exception:
                return True
        return True
    try:
        w.events.loaded += on_loaded
        w.events.closing += on_closing
    except Exception:
        pass

    def guard():
        """Reloads the page when it never loaded, or when the page stopped answering (black / frozen window)."""
        global LAST_PING, LAST_PAINT
        if hide:
            t_start = time.time()
            while state["loaded"] == 0 and time.time() - t_start < 10:
                time.sleep(0.2)
            time.sleep(2.0)                 # let the first frames and the page script finish before any mouse input
            try:
                w.show()
                print("Window: shown", flush=True)
            except Exception as e:
                print("Window: could not show the window:", str(e).splitlines()[0][:200], flush=True)
                on_window_crash(w, url)
                return
            LAST_PING = LAST_PAINT = time.time()
        tries, opened = 0, False        # tries = reloads in total (not reset: a window that keeps dying is replaced)
        time.sleep(6)
        while True:
            time.sleep(3)
            now = time.time()
            never = state["loaded"] == 0 and now - state["t0"] > 10
            # the page pings every 5 s; only the first 3 minutes are watched (a minimized window throttles timers later)
            silent = state["loaded"] > 0 and now - min(LAST_PING, LAST_PAINT) > 12 and now - state["first"] < 180
            if not (never or silent):
                continue
            tries += 1
            print(f"Window watchdog: page {'never loaded' if never else 'stopped responding'} "
                  f"(silent {now - LAST_PING:.0f}s, uptime {now - state['t0']:.0f}s); attempt {tries}")
            if tries <= 2:
                try:
                    w.load_url(url)
                except Exception as e:
                    print("Reload failed:", str(e).splitlines()[0][:200])
                    if "no longer valid" in str(e) or "crashed" in str(e):
                        print("Window watchdog: the WebView2 process crashed", flush=True)
                        on_window_crash(w, url)
                        return
                LAST_PING = LAST_PAINT = time.time(); state["t0"] = time.time()
            elif not opened:                       # last resort: the same program in the normal browser
                opened = True
                print("Window watchdog: opening the program in the browser instead")
                webbrowser.open(url)
                LAST_PING = time.time()
    try:
        if own_profile:
            webview.start(guard, private_mode=False, storage_path=str(ROOT / "webview_data"))
        else:
            webview.start(guard)
    except TypeError:
        webview.start(guard)


def find_edge():
    """Path of Microsoft Edge on Windows (it ships with Windows 11), else None."""
    if os.name != "nt":
        return None
    for var in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(var)
        if base:
            p = Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
            if p.exists():
                return str(p)
    return None


def open_app_window(url):
    """Program window without WebView2: Edge in app mode (no tabs / address bar), own profile folder."""
    exe = find_edge()
    if not exe:
        return False
    try:
        subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={ROOT / 'edge_profile'}", "--window-size=1240,940",
                          "--no-first-run", "--no-default-browser-check"], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print("Window: Edge app window")
        return True
    except Exception as e:
        print("Edge app window failed:", e)
        return False


def main():
    global WINDOW_MODE, LAST_PING
    srv = make_server()
    url = f"http://127.0.0.1:{PORT}/"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"Note Block Converter {BUILD}: {url}")
    if not os.environ.get("MNB_NO_BROWSER"):
        # MNB_WINDOW_KIND: edge (default on Windows when Edge exists) | webview (pywebview) | browser
        kind = os.environ.get("MNB_WINDOW_KIND") or "webview"
        if os.environ.get("MNB_NO_WINDOW"):
            kind = "browser"
        opened = False
        if kind == "edge":
            opened = open_app_window(url)
            if not opened:
                kind = "webview"
        if kind == "webview" and not opened:
            failed = (ROOT / "window_failed.flag").exists() and not os.environ.get("MNB_WINDOW")
            if failed:
                print("The WebView2 window crashed before (delete window_failed.flag or set MNB_WINDOW=1 to retry) - using the browser")
            else:
                try:
                    WINDOW_MODE = True
                    run_window(url)               # blocks while the window is open
                    if not WINDOW_CRASHED:
                        stop_job()
                        try: sys.stdout.flush()
                        except Exception: pass
                        os._exit(0)
                    if os.environ.get("MNB_WV_VARIANT"):
                        print("Window crashed (test mode)", flush=True); os._exit(3)
                    WINDOW_MODE = False           # the window died: the same program goes on elsewhere
                    LAST_PING = time.time()
                    opened = open_app_window(url)
                except Exception as e:
                    WINDOW_MODE = False
                    print("The window did not open (", e, "), opening in the browser")
        if not opened:
            webbrowser.open(url)
    try:
        browser_watchdog(srv)
    except KeyboardInterrupt:
        stop_job()


if __name__ == "__main__":
    main()
