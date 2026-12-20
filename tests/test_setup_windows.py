"""Run setup in a disposable checkout, replacing scheduled tasks and hook installation."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@unittest.skipUnless(sys.platform == "win32" and sys.version_info[:2] == (3, 12)
                     and shutil.which("pwsh") and shutil.which("uv"), "Windows, Python 3.12, pwsh and uv required")
class WindowsSetupTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="agentdeck setup ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "scripts").mkdir()
        shutil.copyfile(ROOT / "scripts/setup-windows.ps1", self.root / "scripts/setup-windows.ps1")
        (self.root / "scripts/install-task.ps1").write_text(
            "Add-Content -LiteralPath (Join-Path $PSScriptRoot '../calls.log') -Value 'install'\n")
        (self.root / "scripts/install-hooks.py").write_text(
            "from pathlib import Path\np=Path(__file__).parent.parent/'calls.log'\n"
            "with p.open('a') as f: f.write('hooks\\n')\n")
        (self.root / "config.windows.example.json").write_text('{"device":{"model":"d200h"}}\n')
        (self.root / ".gitignore").write_text(".venv/\nconfig.json\nconfig.json.*.bak\ncalls.log\n")
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.com")
        self.git("remote", "add", "fork", "https://github.com/offense360/agentdeck.git")
        self.git("add", ".")
        self.git("commit", "-m", "base")
        self.git("update-ref", "refs/remotes/fork/main", "HEAD")
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(self.root / ".venv")], check=True,
                       capture_output=True)

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True,
                              text=True).stdout.strip()

    def setup(self, *args):
        # The Git fetch is simulated from a prepared local ref; all merge operations remain real.
        # These functions shadow task cmdlets only in this subprocess; no real task is touched.
        wrapper = r'''
param($SetupRoot, $SetupOptions)
$script:TaskState = 'Running'
function Get-ScheduledTask { [pscustomobject]@{ State=$script:TaskState; Actions=@{Execute=(Join-Path $SetupRoot '.venv\Scripts\pythonw.exe')} } }
function Stop-ScheduledTask { $script:TaskState='Ready'; Add-Content (Join-Path $SetupRoot 'calls.log') 'stop' }
function Start-ScheduledTask { Add-Content (Join-Path $SetupRoot 'calls.log') 'start' }
function git {
    if ($args -contains 'fetch') { return }
    & (Get-Command git.exe).Source @args
}
& (Join-Path $SetupRoot 'scripts/setup-windows.ps1') @SetupOptions
'''
        # Use named switch splatting and quote the temporary path for PowerShell.
        options = ";".join(arg.lstrip("-") + "=$true" for arg in args)
        command = wrapper.replace("param($SetupRoot, $SetupOptions)",
                                  "$SetupRoot = " + "'" + str(self.root).replace("'", "''") + "'\n" +
                                  "$SetupOptions = @{" + options + "}")
        return subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-Command", command],
                              capture_output=True, text=True, encoding="utf-8", timeout=60,
                              env={**os.environ, "PYTHONUTF8": "1"})

    def calls(self):
        path = self.root / "calls.log"
        return path.read_text().splitlines() if path.exists() else []

    def test_common_profile_is_backed_up_and_task_starts_after_hooks(self):
        config = self.root / "config.json"
        config.write_text('{"custom":"keep in backup"}')
        result = self.setup("-UseSharedConfig")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(config.read_bytes(), (self.root / "config.windows.example.json").read_bytes())
        backups = list(self.root.glob("config.json.*.bak"))
        self.assertEqual(len(backups), 1)
        self.assertIn("keep in backup", backups[0].read_text())
        self.assertEqual(self.calls(), ["stop", "install", "hooks", "start"])
        self.assertEqual(self.git("rev-parse", "--abbrev-ref", "@{u}"), "fork/main")

    def test_existing_config_is_preserved_and_no_start_is_respected(self):
        config = self.root / "config.json"
        config.write_text('{"custom":true}')
        result = self.setup("-NoStart")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(config.read_text(), '{"custom":true}')
        self.assertEqual(self.calls(), ["stop", "install", "hooks"])

    def test_dirty_update_stops_before_touching_running_task(self):
        with (self.root / "config.windows.example.json").open("a") as f:
            f.write(" ")
        result = self.setup("-Update")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("local source changes", result.stderr)
        self.assertEqual(self.calls(), [])

    def test_diverged_update_is_rejected_before_stopping_task(self):
        (self.root / "local.txt").write_text("keep")
        self.git("add", ".")
        self.git("commit", "-m", "local")
        before = self.git("rev-parse", "HEAD")
        result = self.setup("-Update")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("diverged", result.stderr)
        self.assertEqual(self.git("rev-parse", "HEAD"), before)
        self.assertEqual(self.calls(), [])

    def test_update_fast_forwards_and_applies_new_shared_profile(self):
        self.git("switch", "-c", "incoming")
        profile = self.root / "config.windows.example.json"
        profile.write_text('{"device":{"model":"d200h"},"ui_lang":"ko"}\n')
        self.git("add", ".")
        self.git("commit", "-m", "shared profile update")
        incoming = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/remotes/fork/main", incoming)
        self.git("switch", "main")
        result = self.setup("-Update", "-UseSharedConfig")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.git("rev-parse", "HEAD"), incoming)
        self.assertIn('"ui_lang":"ko"', (self.root / "config.json").read_text())
        self.assertEqual(self.calls(), ["stop", "install", "hooks", "start"])


if __name__ == "__main__":
    unittest.main()
