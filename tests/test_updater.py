"""Exercise updates against a real temporary Git history without installing packages."""

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import updater


class UpdaterTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.real_run = subprocess.run
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.com")
        (self.root / "requirements.txt").write_text("Pillow>=10\n")
        (self.root / "requirements-windows.lock.txt").write_text("Pillow==13.0.0\n")
        self.git("add", ".")
        self.git("commit", "-m", "base")
        self.git("switch", "-c", "incoming")
        (self.root / "fix.txt").write_text("integrated\n")
        self.git("add", ".")
        self.git("commit", "-m", "fix")
        self.git("switch", "main")
        self.calls = []
        self.install_code = 0
        self.addCleanup(patch.stopall)
        patch.object(updater, "ROOT", self.root).start()
        patch.object(updater, "status", return_value={"branch": "incoming"}).start()
        patch.object(updater.shutil, "which", return_value=None).start()
        patch.object(updater.subprocess, "run", side_effect=self.run_command).start()

    def git(self, *args):
        return self.real_run(["git", "-C", str(self.root), *args], capture_output=True,
                             text=True, check=True).stdout.strip()

    def run_command(self, cmd, **kwargs):
        if cmd[0] == "git":
            return self.real_run(cmd, **kwargs)
        self.calls.append(cmd)
        return subprocess.CompletedProcess(cmd, self.install_code)

    def test_windows_uses_lock_and_running_interpreter(self):
        with patch.object(updater.sys, "platform", "win32"):
            ok, _ = updater.update()
        self.assertTrue(ok)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.git("rev-parse", "incoming"))
        self.assertEqual(self.calls[0][:4], [updater.sys.executable, "-m", "pip", "install"])
        self.assertEqual(Path(self.calls[0][-1]).name, "requirements-windows.lock.txt")

    def test_uv_environment_without_pip(self):
        with patch.object(updater.sys, "platform", "win32"), \
                patch.object(updater.shutil, "which", return_value="uv.exe"):
            self.assertTrue(updater.update()[0])
        self.assertEqual(self.calls[0][:5], ["uv.exe", "pip", "install", "--python", updater.sys.executable])

    def test_failed_install_is_reported_and_retried_after_git_advanced(self):
        self.install_code = 1
        self.assertFalse(updater.update()[0])
        self.install_code = 0
        self.assertTrue(updater.update()[0])
        self.assertEqual(len(self.calls), 2)

    def test_diverged_history_does_not_install_or_discard_local_commit(self):
        (self.root / "local.txt").write_text("keep\n")
        self.git("add", ".")
        self.git("commit", "-m", "local")
        before = self.git("rev-parse", "HEAD")
        self.assertFalse(updater.update()[0])
        self.assertEqual(self.git("rev-parse", "HEAD"), before)
        self.assertEqual(self.calls, [])

    def test_macos_uses_standard_requirements(self):
        with patch.object(updater.sys, "platform", "darwin"):
            self.assertTrue(updater.update()[0])
        self.assertEqual(Path(self.calls[0][-1]).name, "requirements.txt")

    def test_restart_requests_task_scheduler_failure_restart(self):
        for platform, code in (("win32", 1), ("darwin", 0)):
            with self.subTest(platform=platform), patch.object(updater.sys, "platform", platform), \
                    patch.object(updater.threading, "Timer") as timer, patch.object(updater.os, "_exit") as exit_fn:
                updater.restart_soon()
                timer.call_args.args[1]()
                exit_fn.assert_called_once_with(code)


if __name__ == "__main__":
    unittest.main()
