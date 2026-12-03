#!/usr/bin/env python3
"""Unit tests for run.py: git lookup, update gates, change_kind, should_stop. Standard library only.

    python3 tools/test_run.py
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("run_app", ROOT / "run.py")
run = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run)


def make_desktop_git(base, version):
    """Create base/GitHubDesktop/app-<version>/resources/app/git/cmd/git.exe."""
    exe = Path(base) / "GitHubDesktop" / ("app-" + version) / "resources" / "app" / "git" / "cmd" / "git.exe"
    exe.parent.mkdir(parents=True)
    exe.write_text("fake")
    return exe


class FindGitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = self.tmp.name
        run._GIT_CACHE.clear()
        # No git on PATH unless a test says so.
        self.which = mock.patch.object(run.shutil, "which", return_value=None)
        self.which.start()

    def tearDown(self):
        self.which.stop()
        run._GIT_CACHE.clear()
        self.tmp.cleanup()

    def test_newest_version_wins_numerically(self):
        make_desktop_git(self.base, "3.9.2")
        make_desktop_git(self.base, "3.10.0")
        make_desktop_git(self.base, "2.0.0")
        got = run.find_git(localappdata=self.base)
        self.assertIsNotNone(got)
        self.assertIn(os.path.join("app-3.10.0", "resources"), got)

    def test_ignores_non_version_folders(self):
        make_desktop_git(self.base, "foo")
        self.assertIsNone(run.find_git(localappdata=self.base))
        make_desktop_git(self.base, "1.2.0")
        self.assertIn("app-1.2.0", run.find_git(localappdata=self.base))

    def test_path_git_wins(self):
        make_desktop_git(self.base, "3.10.0")
        with mock.patch.object(run.shutil, "which", return_value="/usr/bin/git"):
            self.assertEqual(run.find_git(localappdata=self.base), "/usr/bin/git")

    def test_none_when_nothing_exists(self):
        self.assertIsNone(run.find_git(localappdata=self.base))
        self.assertIsNone(run.find_git(localappdata=os.path.join(self.base, "missing")))

    def test_missing_exe_is_skipped(self):
        d = Path(self.base) / "GitHubDesktop" / "app-4.0.0"
        d.mkdir(parents=True)  # folder without git.exe
        make_desktop_git(self.base, "3.0.0")
        self.assertIn("app-3.0.0", run.find_git(localappdata=self.base))

    def test_found_path_is_cached(self):
        make_desktop_git(self.base, "3.0.0")
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": self.base}):
            first = run.find_git()
            self.assertIsNotNone(first)
            shutil.rmtree(Path(self.base) / "GitHubDesktop")
            self.assertEqual(run.find_git(), first)


def sh(cwd, *args):
    subprocess.run(["git", "-C", str(cwd)] + list(args), check=True, capture_output=True, text=True)


def make_repo(base, origin):
    """Temp repo with one commit and the given origin URL."""
    d = Path(base) / "repo"
    d.mkdir()
    sh(d, "init", "-q")
    sh(d, "config", "user.email", "t@example.com")
    sh(d, "config", "user.name", "t")
    (d / "a.txt").write_text("one\n")
    sh(d, "add", "a.txt")
    sh(d, "commit", "-q", "-m", "init")
    sh(d, "remote", "add", "origin", origin)
    return d


@unittest.skipUnless(shutil.which("git"), "git not on PATH")
class UpdateGateTests(unittest.TestCase):
    def setUp(self):
        run._GIT_CACHE.clear()
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        run._GIT_CACHE.clear()
        self.tmp.cleanup()

    def head(self, d):
        return subprocess.run(["git", "-C", str(d), "rev-parse", "HEAD"], capture_output=True, text=True).stdout

    def test_dirty_tree_refuses_and_changes_nothing(self):
        d = make_repo(self.tmp.name, run.REPO_URL + ".git")
        (d / "a.txt").write_text("edited\n")
        before = self.head(d)
        r = run.update_apply(root=d)
        self.assertFalse(r["ok"])
        self.assertEqual(r["reason"], "dirty")
        self.assertEqual(r["dirty"], ["a.txt"])
        self.assertEqual((d / "a.txt").read_text(), "edited\n")
        self.assertEqual(self.head(d), before)

    def test_wrong_origin_refuses(self):
        d = make_repo(self.tmp.name, "https://github.com/someone/else")
        (d / "a.txt").write_text("edited\n")  # dirty too: origin is reported first
        r = run.update_apply(root=d)
        self.assertFalse(r["ok"])
        self.assertEqual(r["reason"], "origin")
        self.assertEqual((d / "a.txt").read_text(), "edited\n")
        c = run.update_check(root=d)
        self.assertFalse(c["origin_ok"])

    def test_origin_normalized(self):
        d = make_repo(self.tmp.name, run.REPO_URL)
        for url in (run.REPO_URL, run.REPO_URL + "/", run.REPO_URL + ".git", run.REPO_URL + ".git/"):
            sh(d, "remote", "set-url", "origin", url)
            info, err = run._local_status(d)
            self.assertIsNone(err)
            self.assertTrue(info["origin_ok"], url)

    def test_no_upstream(self):
        d = make_repo(self.tmp.name, run.REPO_URL)
        r = run.update_check(root=d)
        self.assertEqual(r["reason"], "no-upstream")
        self.assertTrue(r["origin_ok"])


class ChangeKindTests(unittest.TestCase):
    def test_web_only_reloads(self):
        self.assertEqual(run.change_kind(["web/js/app.js", "docs/SPEC.md", "tools/x.py"]), "reload")

    def test_launcher_restarts(self):
        self.assertEqual(run.change_kind(["web/a.js", "run.py"]), "restart")
        self.assertEqual(run.change_kind(["webx/a.js"]), "restart")


class ShouldStopTests(unittest.TestCase):
    def st(self, **kw):
        s = run.State()
        s.started = 100.0
        for k, v in kw.items():
            setattr(s, k, v)
        return s

    def test_first_beat_window(self):
        s = self.st()
        self.assertIsNone(run.should_stop(s, 189.0))
        self.assertEqual(run.should_stop(s, 191.0), "no page connected")

    def test_heartbeat_timeout(self):
        s = self.st(last_beat=150.0)
        self.assertIsNone(run.should_stop(s, 159.0))
        self.assertIn("no heartbeat", run.should_stop(s, 161.0))

    def test_bye_grace(self):
        s = self.st(last_beat=150.0, bye=True)
        self.assertIsNone(run.should_stop(s, 152.9))
        self.assertEqual(run.should_stop(s, 153.1), "window closed")

    def test_no_timeout_disables_silence_rules(self):
        self.assertIsNone(run.should_stop(self.st(), 10000.0, no_timeout=True))
        self.assertIsNone(run.should_stop(self.st(last_beat=1.0, bye=True), 10000.0, no_timeout=True))

    def test_late_beat_after_bye_is_ignored(self):
        s = run.State()
        s.beat(now=100.0)
        s.said_bye(now=101.0)
        s.beat(now=101.2)  # late beat from the closing page
        self.assertTrue(s.bye)
        self.assertEqual(run.should_stop(s, 104.1), "window closed")

    def test_reload_beat_cancels_bye(self):
        s = run.State()
        s.said_bye(now=101.0)
        s.beat(now=101.6)  # new page after a reload
        self.assertFalse(s.bye)
        self.assertIsNone(run.should_stop(s, 104.1))

    def test_quit_always_stops(self):
        self.assertEqual(run.should_stop(self.st(quit=True), 100.0, no_timeout=True), "File > Exit")


if __name__ == "__main__":
    unittest.main(verbosity=2)
