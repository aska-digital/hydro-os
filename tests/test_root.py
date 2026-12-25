"""root/setup.sh as "root" in a sandbox: nothing on the real computer can be reached."""
import os, shutil, subprocess, unittest
from support import ROOT, HomeTest

SYSTEMD = "/usr/lib/systemd/systemd"
PACMAN = '''#!/bin/bash
echo "pacman $*" >> "$HOME/calls"
have=$HOME/have
case $1 in
  -T) shift; for p; do grep -qx "$p" "$have" 2>/dev/null || echo "$p"; done; true ;;
  -Sp) shift 4; printf '%s\\n' "$@" $EXTRA ;;
  -S) [[ $OFFLINE ]] && { echo "error: failed retrieving file" >&2; exit 1; }; shift 3; printf '%s\\n' "$@" >> "$have" ;;
  -R) rm "$have" ;;
esac
'''


@unittest.skipUnless(shutil.which("bwrap") and shutil.which("earlyoom"), "needs bwrap and earlyoom")
class Root(HomeTest):
    def setUp(self):
        super().setUp()
        self.stub("pacman", PACMAN)
        (self.home / "etc").mkdir()
        (self.home / "lib").mkdir()

    def setup_sh(self, *args, ok=0, **env):
        done = subprocess.run(["bwrap", "--unshare-user", "--unshare-pid", "--unshare-net", "--uid", "0", "--gid", "0", "--ro-bind", "/", "/",
                               "--proc", "/proc", "--dev", "/dev", "--bind", self.home, self.home, "--bind", self.home / "etc",
                               "/etc/systemd/system", "--bind", self.home / "lib", "/var/lib", ROOT / "root/setup.sh", *args],
                              env={**self.env, **env}, capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, ok, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def test_install_again_and_undo(self):
        self.setup_sh("--dry-run")
        self.assertEqual(list((self.home / "etc").iterdir()), [])
        self.setup_sh()
        self.assertTrue((self.home / "etc/earlyoom.service.d/hydro.conf").exists())
        self.assertIn("systemctl restart earlyoom.service", self.calls())
        again = self.setup_sh()
        self.assertIn("already protects", again)
        self.assertIn("already installed", again)
        self.setup_sh("--undo")
        self.assertFalse((self.home / "etc/earlyoom.service.d/hydro.conf").exists())
        self.assertIn("pacman -R --noconfirm tesseract-data-ara tesseract-data-urd", self.calls())
        self.assertFalse(any(c.startswith("pacman") and "-Sy" in c for c in self.calls()))

    def test_no_partial_upgrade_and_no_internet(self):
        self.assertIn("skipped", self.setup_sh(EXTRA="tesseract"))
        self.assertIn("Without internet, try later", self.setup_sh(OFFLINE="1", ok=1))

    @unittest.skipUnless(os.access(SYSTEMD, os.X_OK), "needs systemd")
    def test_systemd_accepts_the_drop_in(self):
        self.setup_sh()
        folder = self.home / "etc"
        shutil.copy("/usr/lib/systemd/system/earlyoom.service", folder)
        done = subprocess.run(["systemd-analyze", "--man=no", "verify", folder / "earlyoom.service"], env=self.env, capture_output=True, text=True)
        self.assertEqual(done.stderr.strip(), "")
        self.assertIn(r"soffice\\.bin)$$'", (folder / "earlyoom.service.d/hydro.conf").read_text())  # systemd makes that \.bin)$


if __name__ == "__main__":
    unittest.main()
