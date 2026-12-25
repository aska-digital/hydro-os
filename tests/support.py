"""A home folder of its own for each test, with stand-ins for everything that could reach the real desktop."""
import json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OMARCHY = Path(os.environ.get("OMARCHY_PATH", "/usr/share/omarchy"))
SCRATCH = Path(os.environ.get("TMPDIR") or Path.home() / ".cache/hydro/tests")
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "lib"))

needs_omarchy = unittest.skipUnless(OMARCHY.is_dir() and shutil.which("lua"), "needs Omarchy")

# Answers like Hyprland: it reads the sandbox's own config, so a wrong setting shows as it would live.
HYPRCTL = r'''#!/bin/bash
[[ $1 == -i ]] && shift 2
load() { lua "$REPO/lib/load-config.lua" "$HOME/.config/hypr/hyprland.lua"; }
case $1 in
  binds) load | jq -cRs '[split("\n")[] | select(startswith("bind\t"))]' ;;
  configerrors) load | sed -n 's/^error\t//p'; cat "$HOME/refuses" 2>/dev/null ;;
  clients) cat "$HOME/windows.json" 2>/dev/null || echo '[]' ;;
  *) echo "hyprctl $*" >> "$HOME/calls"; echo ok ;;
esac
'''
LOG = '#!/bin/bash\necho "${0##*/} $*" >> "$HOME/calls"\n'
# tests/ keeps no copy of anybody's real settings. These lines stand for what other tools add to them.
FOREIGN = {
    "hyprland.lua": '\n-- >>> workshop >>>\no.window("^workshop$", { workspace = "8 silent", maximize = true })\n-- <<< workshop <<<\n'
                    'o.window("^[Cc]ue$", { float = true, pin = true })\n',
    "bindings.lua": '\no.bind("F10", "Cue: listen / answer (toggle)", "cue toggle")\no.bind("SUPER + F10", "Cue window", "cue window")\n'
                    '-- <<< simple-keys <<<\n\n-- >>> workshop >>>\no.bind("SUPER + 7", "Session", "workshop session")\n'
                    'o.bind("SUPER + 8", "Workshop", "workshop open")\n-- <<< workshop <<<\n',
    "looknfeel.lua": '\n-- >>> minar >>>\nhl.config({ general = { gaps_in = 4 } })\n-- <<< minar <<<\n',
}


class HomeTest(unittest.TestCase):
    def setUp(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        top = tempfile.TemporaryDirectory(dir=SCRATCH, prefix="hydro-")
        self.addCleanup(top.cleanup)
        self.home = Path(top.name) / "it's \"my\" گھر"
        self.stubs = Path(top.name) / "stubs"
        self.runtime = Path(top.name) / "run"
        for folder in (self.home / ".config", self.home / ".local/bin", self.stubs, self.runtime):
            folder.mkdir(parents=True)
        self.stub("hyprctl", HYPRCTL)
        for name in ("systemctl", "tmux", "omarchy", "omarchy-shell", "omarchy-notification-send", "notify-send", "uwsm-app",
                     "omarchy-launch-webapp", "gsettings", "update-desktop-database", "jarvis-ptt", "jarvis-chat", "cue",
                     "workshop", "quotes", "drawings", "teams"):
            self.stub(name)
        self.env = {"HOME": str(self.home), "XDG_RUNTIME_DIR": str(self.runtime), "REPO": str(ROOT), "LANG": "C.UTF-8",
                    "PATH": f"{self.stubs}:{OMARCHY}/bin:/usr/bin:/bin", "TMPDIR": str(self.runtime)}

    def stub(self, name, text=LOG):
        (self.stubs / name).write_text(text)
        (self.stubs / name).chmod(0o755)

    def calls(self):
        log = self.home / "calls"
        return log.read_text().splitlines() if log.exists() else []

    def hydro(self, *args, ok=0, root=ROOT, live=False, **env):
        """live: also the steps on the running desktop, which the stand-ins answer. Slower."""
        if args and args[0] != "open" and "--home" not in args and not live:
            args = (*args, "--home", self.home)
        done = subprocess.run([root / "bin/hydro", *args], env={**self.env, **env}, capture_output=True, text=True, timeout=60)
        if ok is not None:
            self.assertEqual(done.returncode, ok, done.stdout + done.stderr)
        return done.stdout + done.stderr

    # ---- homes to start from

    def stock_home(self):
        """What a new Omarchy account looks like."""
        for part in ("hypr", "omarchy"):
            shutil.copytree(Path("/etc/skel/.config", part), self.home / ".config" / part)

    def todays_home(self):
        """A laptop set up by the old scripts: five blocks of ours with other tools' lines in and around them."""
        self.stock_home()
        hypr = self.home / ".config/hypr"
        for name, target in (("rhino-crm", "hyprland.lua"), ("simple-windows", "hyprland.lua"), ("simple-keys", "bindings.lua"),
                             ("simple-autostart", "autostart.lua"), ("simple-input", "input.lua")):
            text = (ROOT / "hyprland" / f"{name}.lua").read_text()
            with open(hypr / target, "a") as f:
                f.write("\n" + text[text.index(f"-- >>> {name} >>>"):])
        for target, lines in FOREIGN.items():
            text = (hypr / target).read_text()
            if target == "bindings.lua":  # cue sits inside our old block, the workshop after it
                text = text.replace("-- <<< simple-keys <<<\n", "")
            (hypr / target).write_text(text + lines)
        entry = (hypr / "hyprland.lua").read_text()
        (hypr / "hyprland.lua").write_text(entry.replace(
            "-- omarchy_preinstalled_bindings = false\n",
            "-- This machine: all Omarchy default bindings are off. The keys in use are\n-- defined in hypr/bindings.lua.\n"
            "omarchy_default_bindings = false\nomarchy_preinstalled_bindings = false\n"))

    def files(self):
        """Every file and link in the home folder, except hydro's own records and what "after" steps made."""
        out = {}
        for path in self.home.rglob("*"):
            name = str(path.relative_to(self.home))
            if path.is_file() and not name.startswith((".local/state/", ".local/share/hydro", ".cache", ".config/gtk-3.0/", "calls")):
                out[name] = os.readlink(path) if path.is_symlink() else path.read_bytes()
        return out

    def assertUntouched(self, before):
        now = self.files()
        self.assertEqual([n for n in sorted(now.keys() | before.keys()) if now.get(n) != before.get(n)], [])

    def binds(self):
        done = subprocess.run(["lua", ROOT / "lib/load-config.lua", self.home / ".config/hypr/hyprland.lua"],
                              env=self.env, capture_output=True, text=True)
        self.assertNotIn("error\t", done.stdout)
        rows = [line.split("\t") for line in done.stdout.splitlines() if line.startswith("bind\t")]
        return {("+".join(sorted(k.strip().upper() for k in r[1].split("+"))), r[2]): r[3] for r in rows}

    def windows(self, *rows):
        (self.home / "windows.json").write_text(json.dumps(
            [{"address": a, "class": c, "focusHistoryID": n} for a, c, n in rows]))
