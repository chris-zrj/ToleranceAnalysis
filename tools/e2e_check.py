#!/usr/bin/env python3
"""Developer check: P0 end-to-end checks in Chrome (Playwright).

    python tools/e2e_check.py [http://127.0.0.1:8765/]

The URL is a server that is already running (started with --no-timeout). The lifetime checks
start their own run.py without --no-timeout, on the next port. Set CHROME=/path/to/chrome to use a given browser.
"""
import os
import re
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765/"
RESULTS = []


def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (("  " + str(info)) if info != "" else ""), flush=True)


def start_server(port, no_timeout):
    cmd = [sys.executable, os.path.join(ROOT, "run.py"), "--no-browser", "--port", str(port)]
    if no_timeout:
        cmd.append("--no-timeout")
    return subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wait_up(proc, port, secs=15):
    end = time.monotonic() + secs
    while time.monotonic() < end and proc.poll() is None:
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/api/ping" % port, timeout=2):
                return True
        except OSError:
            time.sleep(0.2)
    return False


def check_page(browser):
    """Page loads cleanly and Help > Check for updates shows a status note."""
    pg = browser.new_context().new_page()
    errs = []
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    pg.goto(BASE + "index.html")
    pg.wait_for_function("window.app")
    pg.wait_for_timeout(500)
    check("page loads with no console errors", not errs, errs)
    check("title is ToleranceAnalysis", pg.title() == "ToleranceAnalysis", pg.title())
    pg.evaluate("localStorage.clear()")
    pg.evaluate("app.status('')")
    pg.click(".mtitle:text('Help')")
    pg.click(".mitem:has-text('Check for updates')")
    try:
        pg.wait_for_function("document.getElementById('statusText').textContent.trim().length > 0", timeout=20000)
    except Exception:
        pass
    note = pg.inner_text("#statusText")
    check("Help > Check for updates shows a status note", note.strip() != "", note)
    check("dialog is open with text", pg.is_visible("dialog.update-dlg"))
    pg.close()


def check_lifetime(browser, port):
    """Close page -> server exits within 3 s of bye (plus margin). Reload keeps it up."""
    proc = start_server(port, no_timeout=False)
    try:
        if not wait_up(proc, port):
            check("lifetime server starts", False)
            return
        url = "http://127.0.0.1:%d/index.html" % port
        ctx = browser.new_context()
        pg = ctx.new_page()
        pg.goto(url)
        pg.wait_for_function("window.app")
        pg.wait_for_timeout(2500)  # at least one worker heartbeat
        pg.reload()
        pg.wait_for_function("window.app")
        pg.wait_for_timeout(12000)
        check("reload: server still up after 12 s", proc.poll() is None)
        t0 = time.monotonic()
        pg.close()
        try:
            proc.wait(timeout=3 + 2.5)  # 3 s silence after bye, plus the 0.5 s poll and process exit
            dt = time.monotonic() - t0
            check("close page: server exits <= 3 s after bye", dt <= 3.0 + 1.0, "%.1f s" % dt)
        except subprocess.TimeoutExpired:
            check("close page: server exits <= 3 s after bye", False, "still running")
        ctx.close()
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def main():
    m = re.search(r":(\d+)/", BASE)
    port = int(m.group(1)) + 1 if m else 8766
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME") or None)
        try:
            check_page(browser)
            check_lifetime(browser, port)
        finally:
            browser.close()
    bad = [n for n, ok in RESULTS if not ok]
    print("%d/%d e2e checks passed" % (len(RESULTS) - len(bad), len(RESULTS)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
