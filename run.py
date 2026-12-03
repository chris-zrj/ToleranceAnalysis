#!/usr/bin/env python3
"""ToleranceAnalysis launcher.

Run:  python run.py                (opens the app window)
      run.pyw / desktop shortcut   (same, with no console window)
      python run.py --tests        (opens the unit tests)
      python run.py --no-browser   (server only, prints the URL)

Standard library only. Python 3.9 or newer.
The server is local (127.0.0.1) and read-only. STEP files and PDFs are read by
the page itself and are never sent to this server.
"""
import argparse
import http.server
import json
import os
import re
import shutil
import signal
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO_URL = "https://github.com/chris-zrj/ToleranceAnalysis"
APP_ID = "tolerance-analysis"
# Fixed port: the browser keeps settings per address (with port), so they stay between starts.
DEFAULT_PORT = 47821
WEB_DIR = ROOT / "web"

# Seconds with no heartbeat before the server stops.
VERSION = "0.1.0"
HEARTBEAT_TIMEOUT = 10.0
# Silence after the page said bye (a reload sends a new beat within this time).
BYE_GRACE = 3.0
# A beat this soon after bye is a late one from the closing page, so it keeps the bye.
STALE_BEAT = 0.5
# Longer wait for the first heartbeat (browser start can be slow).
FIRST_HEARTBEAT_TIMEOUT = 90.0

# MIME types are set here so a bad Windows registry cannot break module loading.
MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".wasm": "application/wasm",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".step": "application/octet-stream",
    ".stp": "application/octet-stream",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/plain; charset=utf-8",
}


class State:
    """Shared state between the HTTP threads and the watchdog."""

    def __init__(self):
        self.last_beat = None  # time of the last heartbeat, None = none yet
        self.started = time.monotonic()
        self.bye = False  # page said it is closing
        self.bye_at = None  # time of the last bye
        self.quit = False  # File > Exit
        self.lock = threading.Lock()

    def beat(self, now=None):
        """Record a heartbeat. A beat within STALE_BEAT of a bye does not cancel the bye."""
        now = time.monotonic() if now is None else now
        with self.lock:
            if self.bye and self.bye_at is not None and now - self.bye_at < STALE_BEAT:
                return
            self.last_beat = now
            self.bye = False

    def said_bye(self, now=None):
        """Record a bye from the page; the silence count starts now."""
        now = time.monotonic() if now is None else now
        with self.lock:
            self.bye = True
            self.bye_at = now
            self.last_beat = now


STATE = State()


def should_stop(state, now, no_timeout=False):
    """Return the reason to stop the server, or None. Pure: time is given as `now`.

    state needs: last_beat (None = no beat yet), started, bye, quit.
    File > Exit always stops. --no-timeout turns off all the silence rules.
    """
    if state.quit:
        return "File > Exit"
    if no_timeout:
        return None
    if state.last_beat is None:
        if now - state.started > FIRST_HEARTBEAT_TIMEOUT:
            return "no page connected"
        return None
    silent = now - state.last_beat
    if state.bye and silent > BYE_GRACE:
        return "window closed"
    if silent > HEARTBEAT_TIMEOUT:
        return "no heartbeat for %d s" % HEARTBEAT_TIMEOUT
    return None


class Handler(http.server.SimpleHTTPRequestHandler):
    """Static files from web/ (a missing web/ gives 404) plus /api/heartbeat and /api/bye."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_DIR), **kwargs)

    def guess_type(self, path):
        ext = os.path.splitext(str(path))[1].lower()
        return MIME_TYPES.get(ext, "application/octet-stream")

    def end_headers(self):
        # No cache: always serve the current files.
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def list_directory(self, path):
        self.send_error(404, "Not found")
        return None

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _update_api(self, p):
        """Update check and pull. Only for this page: POST, own host, custom header
        (a custom header makes other web sites need a preflight that we never allow)."""
        if self.command != "POST" or self.headers.get("X-TA") != "1":
            self.send_error(403, "Forbidden")
            return
        host = self.headers.get("Host", "")
        if not (host.startswith("127.0.0.1:") or host.startswith("localhost:")):
            self.send_error(403, "Forbidden")
            return
        n = int(self.headers.get("Content-Length") or 0)
        if n:
            self.rfile.read(n)
        try:
            if p == "/api/update/check":
                self._json(update_check())
            elif p == "/api/update/apply":
                self._json(update_apply())
            elif p == "/api/update/restart":
                self._json({"ok": True})
                restart_app()
            else:
                self.send_error(404, "Not found")
        except Exception as e:  # report, do not crash the server
            self._json({"ok": False, "error": str(e)})

    def _api(self):
        p = self.path.split("?", 1)[0]
        if p.startswith("/api/update/"):
            self._update_api(p)
            return True
        if p == "/api/ping":
            self._json({"app": APP_ID, "version": VERSION})
            return True
        if p == "/api/heartbeat":
            STATE.beat()
        elif p == "/api/quit":
            with STATE.lock:
                STATE.quit = True
        elif p == "/api/bye":
            STATE.said_bye()
        else:
            return False
        # Read and drop any request body.
        n = int(self.headers.get("Content-Length") or 0)
        if n:
            self.rfile.read(n)
        self.send_response(204)
        self.end_headers()
        return True

    def do_GET(self):
        if not self._api():
            super().do_GET()

    def do_POST(self):
        if not self._api():
            self.send_error(405, "Method not allowed")

    def log_message(self, fmt, *args):
        # Quiet: log only errors.
        if len(args) > 1 and str(args[1])[:1] in ("4", "5"):
            sys.stderr.write("[server] " + (fmt % args) + "\n")


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    # POSIX: lets a restarted copy take the port at once (two listeners are still not allowed).
    # Windows: off, because there it would let two programs share the port.
    allow_reuse_address = not sys.platform.startswith("win")

    def server_bind(self):
        # HTTPServer.server_bind calls socket.getfqdn(), which can stall for seconds
        # on macOS (network name lookup). We do not need the name.
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = host
        self.server_port = port


# ---------------------------------------------------------------- updates with git

# Found git program (path). Only a found path is cached; a miss is looked up again.
_GIT_CACHE = {}


def _app_version_key(name):
    """'app-3.10.0' -> (3, 10, 0). Returns None if the name is not app-<numbers>."""
    m = re.fullmatch(r"app-(\d+(?:\.\d+)*)", name)
    return tuple(int(p) for p in m.group(1).split(".")) if m else None


def find_git(localappdata=None):
    """Return the path of git, or None.

    First the PATH. If git is not on the PATH, use the git that GitHub Desktop
    ships (Windows: %LOCALAPPDATA%\\GitHubDesktop\\app-<version>\\...\\git.exe),
    taking the newest app version. localappdata can be given for tests.
    """
    if localappdata is None and "path" in _GIT_CACHE:
        return _GIT_CACHE["path"]
    exe = shutil.which("git")
    if not exe:
        base = localappdata if localappdata is not None else os.environ.get("LOCALAPPDATA")
        found = []
        if base:
            for d in (Path(base) / "GitHubDesktop").glob("app-*"):
                key = _app_version_key(d.name)
                exe_path = d / "resources" / "app" / "git" / "cmd" / "git.exe"
                if key is not None and exe_path.is_file():
                    found.append((key, str(exe_path)))
        if found:
            exe = max(found)[1]
    if exe and localappdata is None:
        _GIT_CACHE["path"] = exe
    return exe or None


def git(*args, timeout=90, root=None):
    """Run git in the app folder. Returns CompletedProcess, or None if git is not installed."""
    exe = find_git()
    if not exe:
        return None
    kw = {}
    if sys.platform.startswith("win"):
        kw["creationflags"] = 0x08000000  # CREATE_NO_WINDOW: no console flash
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", LC_ALL="C")
    return subprocess.run([exe, "-C", str(root or ROOT)] + list(args), capture_output=True, text=True,
                          timeout=timeout, env=env, stdin=subprocess.DEVNULL, **kw)


def _out(r):
    return (r.stdout or "").strip() if r is not None and r.returncode == 0 else ""


def normalize_url(url):
    """Compare-form of a git URL: no trailing slash or .git, lower case."""
    u = (url or "").strip().rstrip("/")
    if u.lower().endswith(".git"):
        u = u[:-4]
    return u.rstrip("/").lower()


def change_kind(paths):
    """'reload' if every changed path is under web/, docs/ or tools/, else 'restart'."""
    for p in paths:
        p = p.replace("\\", "/")
        if p.startswith("./"):
            p = p[2:]
        if not p.startswith(("web/", "docs/", "tools/")):
            return "restart"
    return "reload"


def _local_status(root):
    """Facts about the repo that need no network. Returns (info, error_dict or None)."""
    exe = find_git()
    if not exe:
        return None, {"ok": False, "reason": "nogit", "repo": REPO_URL,
                      "error": "Git was not found. Install Git for Windows (git-scm.com), or GitHub Desktop."}
    top = _out(git("rev-parse", "--show-toplevel", root=root))
    if not top or Path(top).resolve() != Path(root).resolve():
        return None, {"ok": False, "reason": "norepo", "repo": REPO_URL,
                      "error": "This copy was not installed with Git (for example from a ZIP)."}
    remote = _out(git("remote", "get-url", "origin", root=root))
    st = git("status", "--porcelain", "--untracked-files=no", root=root)
    dirty = st.stdout if st is not None and st.returncode == 0 else ""  # no strip: column 1 can be a space
    info = {"ok": True, "git": exe, "repo": REPO_URL, "remote": remote,
            "origin_ok": normalize_url(remote) == normalize_url(REPO_URL),
            "dirty": [l[3:] for l in dirty.splitlines() if l],
            "current": _out(git("log", "-1", "--format=%h|%cs|%s", root=root)),
            "branch": _out(git("rev-parse", "--abbrev-ref", "HEAD", root=root))}
    return info, None


def _origin_error(info):
    return dict(info, ok=False, reason="origin",
                error="The 'origin' remote is %s, not %s. Update stopped." % (info["remote"] or "missing", REPO_URL))


def update_check(root=None):
    """Fetch and compare with the upstream branch. Does not change any file.
    Never fetches from an origin that is not REPO_URL."""
    root = root or ROOT
    info, err = _local_status(root)
    if err:
        return err
    if not info["origin_ok"]:
        return _origin_error(info)
    upstream = _out(git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", root=root))
    info["upstream"] = upstream
    if not upstream:
        info.update(ok=False, reason="no-upstream",
                    error="Branch '%s' has no upstream branch on GitHub." % info["branch"])
        return info
    f = git("fetch", "--quiet", "--prune", "origin", root=root)
    if f.returncode != 0:
        info.update(ok=False, reason="fetch", error="Could not reach GitHub: " + (f.stderr or "").strip()[-300:])
        return info
    behind = int(_out(git("rev-list", "--count", "HEAD..@{u}", root=root)) or 0)
    ahead = int(_out(git("rev-list", "--count", "@{u}..HEAD", root=root)) or 0)
    log = _out(git("log", "--format=%h|%cs|%s", "-n", "30", "HEAD..@{u}", root=root))
    info.update(behind=behind, ahead=ahead,
                commits=[dict(zip(("sha", "date", "subject"), l.split("|", 2))) for l in log.splitlines() if l])
    return info


def update_apply(root=None):
    """Fast-forward to the upstream branch. Refuses (changing nothing) if origin is
    wrong, the tree is dirty, or it cannot fast-forward."""
    root = root or ROOT
    info, err = _local_status(root)
    if err:
        return err
    if not info["origin_ok"]:
        return _origin_error(info)
    if info["dirty"]:
        return dict(info, ok=False, reason="dirty",
                    error="Files were changed in this folder: " + ", ".join(info["dirty"][:6])
                    + ". Commit or undo them (for example in GitHub Desktop), then update.")
    info = update_check(root)
    if not info.get("ok"):
        return info
    if info["behind"] == 0:
        return dict(info, updated=False, restart=False, reload=False, message="Already up to date.")
    old = _out(git("rev-parse", "HEAD", root=root))
    r = git("merge", "--ff-only", "@{u}", root=root)
    if r.returncode != 0:
        return dict(info, ok=False, reason="merge",
                    error="Could not update (your copy has its own commits?): " + (r.stderr or "").strip()[-300:])
    changed = _out(git("diff", "--name-only", old, "HEAD", root=root)).splitlines()
    kind = change_kind(changed)
    return dict(info, updated=True, changed=changed, restart=kind == "restart", reload=kind == "reload",
                current=_out(git("log", "-1", "--format=%h|%cs|%s", root=root)))


def restart_app():
    """Start a new copy of the app (it opens a new window), then stop this one."""
    args = [sys.executable, str(ROOT / "run.py"), "--wait-port"]
    kw = {"cwd": str(ROOT), "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if sys.platform.startswith("win"):
        kw["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    subprocess.Popen(args, **kw)
    with STATE.lock:
        STATE.quit = True


def app_running(port):
    """True if this app answers on the port."""
    import urllib.request
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/api/ping" % port, timeout=2) as r:
            return json.loads(r.read().decode("utf-8")).get("app") == APP_ID
    except Exception:
        return False


def find_browser():
    """Return the path of Edge or Chrome (or Chromium), or None."""
    cands = []
    if sys.platform.startswith("win"):
        envs = [os.environ.get(k) for k in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
        for base in [e for e in envs if e]:
            cands.append(os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"))
        for base in [e for e in envs if e]:
            cands.append(os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"))
    elif sys.platform == "darwin":
        cands += [
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            os.path.expanduser("~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
        ]
    else:
        for name in ("microsoft-edge", "microsoft-edge-stable", "google-chrome",
                     "google-chrome-stable", "chromium", "chromium-browser"):
            p = shutil.which(name)
            if p:
                cands.append(p)
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def profile_dir():
    """Browser profile for the app window, in a folder that is kept (not temp)."""
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "ToleranceAnalysis" / "browser-profile"


def open_tab(url):
    """macOS: open a normal tab in Chrome or Edge (else the default browser).
    A separate app-mode Chrome on macOS opens an empty window at start and on every
    Dock click, so a tab in the browser that is already open works better there."""
    for app in ("Google Chrome", "Microsoft Edge"):
        for base in ("/Applications", os.path.expanduser("~/Applications")):
            if os.path.isdir(os.path.join(base, app + ".app")):
                try:
                    subprocess.run(["open", "-a", app, url], check=True, timeout=30)
                    return
                except (OSError, subprocess.SubprocessError):
                    pass
    webbrowser.open(url)


def open_window(url, mode="auto"):
    """Open the app. mode: 'app' (window without address bar), 'tab', or 'auto'
    (tab on macOS, app window elsewhere). Returns the browser process or None."""
    if mode == "tab" or (mode == "auto" and sys.platform == "darwin"):
        open_tab(url)
        return None
    exe = find_browser()
    if exe:
        # Own profile folder: the window gets its own process. It is kept between
        # starts, so the browser does not do its first-start work each time.
        profile = profile_dir()
        profile.mkdir(parents=True, exist_ok=True)
        args = [
            exe,
            "--app=" + url,
            "--user-data-dir=" + str(profile),
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-timer-throttling",
            "--window-size=1440,900",
        ]
        try:
            return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            print("Could not start browser:", e)
    print("Edge/Chrome not found. Opening the default browser.")
    webbrowser.open(url)
    return None


LOG_FILE = Path(tempfile.gettempdir()) / "tolerance-analysis.log"


def no_console():
    """True when started with pythonw (no console): print goes nowhere."""
    return sys.stdout is None or sys.stderr is None or Path(sys.executable).stem.lower() == "pythonw"


def use_log_file():
    """Without a console, write all output to a log file."""
    f = open(LOG_FILE, "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = f
    print("\n--- start", time.strftime("%Y-%m-%d %H:%M:%S"))


def error_box(msg):
    """Show an error when there is no console (tkinter is in the standard library)."""
    try:
        import tkinter
        from tkinter import messagebox
        root = tkinter.Tk()
        root.withdraw()
        messagebox.showerror("ToleranceAnalysis", msg)
        root.destroy()
    except Exception:
        pass


def main():
    if no_console():
        use_log_file()
    try:
        return run()
    except Exception as e:  # show start errors also without a console
        import traceback
        traceback.print_exc()
        if no_console() or sys.stdout is not sys.__stdout__:
            error_box("The app could not start:\n%s\n\nLog: %s" % (e, LOG_FILE))
        return 1


def run():
    ap = argparse.ArgumentParser(description="ToleranceAnalysis")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT, help="port (default %d; 0 = any free port)" % DEFAULT_PORT)
    ap.add_argument("--window", choices=("auto", "app", "tab"), default=os.environ.get("TA_WINDOW", "auto"),
                    help="app = window without address bar, tab = browser tab, auto = tab on macOS, app elsewhere")
    ap.add_argument("--no-browser", action="store_true", help="do not open a window")
    ap.add_argument("--no-timeout", action="store_true", help="do not stop on missing heartbeat")
    ap.add_argument("--tests", action="store_true", help="open the browser unit tests (tests.html)")
    ap.add_argument("--wait-port", action="store_true", help=argparse.SUPPRESS)  # used by the update restart
    opts = ap.parse_args()

    if sys.version_info < (3, 9):
        print("Python 3.9 or newer is necessary.")
        return 1
    if not (WEB_DIR / "index.html").is_file():
        print("Warning: web/index.html not found; pages will give 404.")

    # Ctrl+C must always work, also when the parent process ignores SIGINT.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))

    httpd = None
    # After an update restart, the old copy still holds the port for a moment.
    for _ in range(40 if opts.wait_port else 1):
        try:
            httpd = Server(("127.0.0.1", opts.port), Handler)
            break
        except OSError:
            if opts.wait_port:
                time.sleep(0.25)
    if httpd is None:
        # Port in use. If it is this app (already running), just open it again and stop.
        if opts.port and app_running(opts.port):
            url = "http://127.0.0.1:%d/%s" % (opts.port, "tests.html" if opts.tests else "index.html")
            print("Already running: " + url)
            if not opts.no_browser:
                open_window(url, opts.window)
            return 0
        print("Port %d is in use; using a free port (settings of this run are not kept)." % opts.port)
        httpd = Server(("127.0.0.1", 0), Handler)  # something else uses the port
    port = httpd.server_address[1]
    url = "http://127.0.0.1:%d/%s" % (port, "tests.html" if opts.tests else "index.html")
    threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
    print("ToleranceAnalysis: " + url)
    print("Close the window or push Ctrl+C to stop.")

    proc = None if opts.no_browser else open_window(url, opts.window)

    reason = ""
    try:
        while True:
            time.sleep(0.1)  # short poll keeps the stop within BYE_GRACE of the bye
            with STATE.lock:
                reason = should_stop(STATE, time.monotonic(), opts.no_timeout) or ""
            if reason:
                break
    except KeyboardInterrupt:
        reason = "Ctrl+C"
    finally:
        print("Stopping server (%s)." % (reason or "exit"))
        httpd.shutdown()
        httpd.server_close()
        if proc is not None and proc.poll() is None and reason == "Ctrl+C":
            try:
                proc.terminate()
            except OSError:
                pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
