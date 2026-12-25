#!/usr/bin/python3 -I
"""hydro plan | apply | check | undo | keys | advanced. "hydro open" is in bin/hydro.

How apply works: read every install.json, work out what each file should become (merging,
never overwriting), test the result in a copy, save the old files, rename the new ones into
place, reload the desktop once, ask it whether all is well, and put everything back if not.
"""
import argparse, contextlib, difflib, fcntl, hashlib, json, os, pathlib, re, shutil, subprocess, sys, tempfile, time
from collections import defaultdict

Path = pathlib.Path
HERE = Path(__file__).resolve().parent.parent       # the checkout, or the installed release
OMARCHY = Path(os.environ.get("OMARCHY_PATH", "/usr/share/omarchy"))
SKIP = {".git", "__pycache__", ".github", "tests"}  # not copied into a release
KEEP = 5                                            # how many undo steps to keep
MUST_WORK = ("SUPER + SPACE", "SUPER + ESCAPE", "SUPER + W", "SUPER + RETURN")


class Refused(Exception):
    """Nothing was changed, and the message says why in plain words."""


def run(argv, **options):
    """Run a command; a missing program is just a failed command."""
    try:
        return subprocess.run([str(a) for a in argv], capture_output=True, text=True, errors="replace",
                              stdin=subprocess.DEVNULL, **{"timeout": 60, **options})
    except (OSError, subprocess.TimeoutExpired) as error:
        return subprocess.CompletedProcess(argv, 127, "", str(error))


def last_line(text):
    return (text.strip().splitlines() or [""])[-1].strip()


def hyprctl(*args):
    return run(["hyprctl", *([] if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") else ["-i", "0"]), *args], timeout=3)


def plain_error(message):
    """Lua's message, cut down to the file, the line and what is wrong there."""
    found = re.findall(r"([^/\s']+\.lua):(\d+): (.*)", re.sub(r"\S*/(?=[^/\s]+\.lua:)", "", message))
    return "{0} line {1}: {2}".format(*found[-1]) if found else message


def bind_count():
    """How many keys the running desktop answers to, or None when it is not running."""
    try:
        return len(json.loads(hyprctl("binds", "-j").stdout))
    except ValueError:
        return None


def config_errors():
    return hyprctl("configerrors").stdout.strip()


# --------------------------------------------------------------- the home folder

class Home:
    """The home folder being set up. Only the person's own running desktop is "live"."""

    def __init__(self, folder=None):
        self.dir = Path(folder).resolve() if folder else Path.home()
        self.live = folder is None
        self.state = self.dir / ".local/state/hydro"
        self.share = self.dir / ".local/share/hydro"
        self.hypr = self.dir / ".config/hypr"
        self.was_advanced = (self.state / "advanced").exists()
        self.checkout = None  # where the installed copy came from, when it is re-applied as it is

    def path(self, dest):
        dest = str(dest)
        path = self.dir / dest[2:] if dest.startswith("~/") else Path(dest)
        if not path.is_relative_to(self.dir) or ".." in path.parts:
            raise Refused(f"{dest} is outside the home folder.")
        return path

    def short(self, path):
        return f"~/{path.relative_to(self.dir)}" if path.is_relative_to(self.dir) else str(path)

    def env(self):
        keep = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}
        return {**keep, "HOME": str(self.dir)}

    def applied(self):
        return read_json(self.state / "applied.json") or {"files": {}, "ini": {}}


def read_json(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def read(path):
    try:
        return path.read_text()
    except (OSError, UnicodeDecodeError):
        return None


# What a path holds, or should hold: None (nothing), ("link", target) or ("file", bytes, mode).

def look(path):
    if path.is_symlink():
        return ("link", os.readlink(path))
    if path.is_file():
        return ("file", path.read_bytes(), path.stat().st_mode & 0o777)
    return None


def mark(thing):
    """A short fingerprint, to tell later whether somebody changed it."""
    if thing is None or thing[0] == "link":
        return thing and f"link {thing[1]}"
    return f"{thing[2]:o} {hashlib.sha256(thing[1]).hexdigest()}"


def last_things_last(path):
    """The bar names plugins and hyprland.lua names our files, so those two change last."""
    return ("shell.json", "hyprland.lua").index(path.name) + 1 if path.name in ("shell.json", "hyprland.lua") else 0


def put(path, thing):
    """Make the path hold the thing in one step, so nobody ever sees half a file."""
    if thing is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(f".{path.name}.hydro-new")
    new.unlink(missing_ok=True)
    if thing[0] == "link":
        new.symlink_to(thing[1])
    else:
        new.write_bytes(thing[1])
        new.chmod(thing[2])
    os.replace(new, path)


# ----------------------------------------------------------------- install.json

FIELDS = {"files": {"src", "dest"}, "dirs": {"src", "dest"}, "merge_ini": {"src", "dest"},
          "generate": {"run", "dest"}, "units": {"name", "enable"}}


def parts(root):
    return [f.parent for f in [root / "install.json", *sorted(root.glob("*/install.json"))] if f.exists()]


def manifest_problems(part, manifest):
    """Everything wrong with one install.json, as sentences."""
    def words(value):
        return isinstance(value, list) and value and all(isinstance(v, str) and v for v in value)

    if not isinstance(manifest, dict):
        return ["it is not valid JSON"]
    bad = [f'unknown entry "{k}"' for k in manifest if k not in {*FIELDS, "bins", "bar", "after"}]
    for source in manifest.get("bins", []):
        if not os.access(part / source, os.X_OK) or not (part / source).is_file():
            bad.append(f"{source} is missing or is not a program")
    for name, fields in FIELDS.items():
        for row in manifest.get(name, []):
            if not isinstance(row, dict) or set(row) != fields:
                bad.append(f"{name} rows need exactly: {', '.join(sorted(fields))}")
                continue
            if "dest" in row and not row["dest"].startswith("~/"):
                bad.append(f"{row['dest']} must start with ~/")
            if "src" in row and not (part / row["src"]).exists():
                bad.append(f"{row['src']} does not exist")
            if "src" in row and (part / row["src"]).is_dir() != (name == "dirs"):
                bad.append(f"{row['src']} belongs in {'dirs' if name == 'files' else 'files'}")
            if "run" in row and not (words(row["run"]) and os.access(part / row["run"][0], os.X_OK)):
                bad.append(f"generate cannot run {row['run']}")
    if set(manifest.get("bar", {"replace": 0})) != {"replace"}:
        bad.append('bar needs exactly: "replace"')
    if not all(words(argv) for argv in manifest.get("after", [])):
        bad.append("after must be a list of commands, each a list of words")
    return bad


# --------------------------------------------------------------- merging, by item

def set_ini(text, wanted, ours):
    """Add or set keys and keep every other line. `ours` is what we set last time:
    a key the person changed since then stays theirs. Returns the text and those keys."""
    lines, kept, section, seen, ends = (text or "").splitlines(), [], "", set(), {}
    for i, line in enumerate(lines):
        if m := re.fullmatch(r"\s*\[(.+)\]\s*", line):
            section = m[1]
        elif m := re.match(r"\s*([^#;=\s][^=]*?)\s*=\s*(.*?)\s*$", line):
            value = wanted.get(section, {}).get(m[1])
            seen.add((section, m[1]))
            last = ours.get(section, {}).get(m[1])
            if value is not None and value != m[2]:
                if last is not None and last != m[2]:
                    kept.append(m[1])
                else:
                    lines[i] = f"{m[1]}={value}"
        if line.strip():
            ends[section] = i
    for name in sorted(wanted, key=lambda s: ends.get(s, -1), reverse=True):  # bottom up: line numbers stay right
        new = [f"{k}={v}" for k, v in wanted[name].items() if (name, k) not in seen]
        if not new:
            continue
        if name in ends:
            lines[ends[name] + 1:ends[name] + 1] = new
        elif not name:
            lines[:0] = new
        else:
            lines += [*([""] if lines else []), f"[{name}]", *new]
    return "\n".join(lines) + "\n", kept


def read_ini(text):
    values, section = defaultdict(dict), ""
    for line in text.splitlines():
        if m := re.fullmatch(r"\s*\[(.+)\]\s*", line):
            section = m[1]
        elif m := re.match(r"\s*([^#;=\s][^=]*?)\s*=\s*(.*?)\s*$", line):
            values[section][m[1]] = m[2]
    return dict(values)


def swap_widgets(text, replace):
    """Swap bar widgets in shell.json where they stand. Returns the text and the ids not found."""
    config = json.loads(text)
    rows = [w for side in config["bar"]["layout"].values() for w in side]
    ids = {w.get("id") for w in rows}
    missing = [old for old, new in replace.items() if not ids & {old, new}]
    for widget in rows:
        widget["id"] = replace.get(widget.get("id"), widget.get("id"))
    for old, new in replace.items():  # edit the text itself, so the rest keeps its layout
        text = re.sub(rf'("id"\s*:\s*)"{re.escape(old)}"', lambda m: f"{m[1]}{json.dumps(new)}", text)
    return (text if json.loads(text) == config else json.dumps(config, indent=2, ensure_ascii=False) + "\n"), missing


# ------------------------------------------------------- Hyprland's own config files

BLOCK = '''\
-- >>> hydro >>>
-- Keys, screens and window rules: ~/.config/hypr/hydro/ ("hydro keys" lists the keys).
omarchy_default_bindings, omarchy_preinstalled_bindings = false, false
hl.config({ debug = { suppress_errors = true } }) -- drawing its error bar can freeze Hyprland 0.56; use "hydro check"
require("default.hypr.omarchy")
hydro_keys_ready = nil -- keys.lua sets this last; Hyprland reports a broken file but carries on
pcall(require, "hypr.hydro.main")
if not hydro_keys_ready then -- never leave the person without keys
  require("default.hypr.bindings")
  o.exec_on_start("sleep 5; " .. o.notify("The desktop keys did not load, so Omarchy's own keys are on. Run: hydro check"))
end
-- <<< hydro <<<

'''
OMARCHY_LINE = re.compile(r'^(?:-- Load Omarchy defaults\.\n)?require\("default\.hypr\.omarchy"\)', re.M)
# Lines older versions typed into hyprland.lua by hand, and the stock line they replaced.
OLD_FLAGS = re.compile(r"^-- .*machine: all Omarchy default bindings are off\..*\n(?:--.*\n)?"
                       r"omarchy_default_bindings = false\nomarchy_preinstalled_bindings = false\n", re.M)


def without_old_blocks(text, old_blocks):
    """Take out the blocks older versions appended, and keep every line somebody else put in them."""
    for name, shipped in old_blocks.items():
        block = re.compile(rf"^-- >>> {re.escape(name)} >>>\n(.*?)^-- <<< {re.escape(name)} .*?(?:\n|\Z)", re.S | re.M)
        if not (found := block.search(text)):
            continue
        live, foreign = found[1].splitlines(), []
        for kind, _, _, a, b in difflib.SequenceMatcher(None, shipped, live, autojunk=False).get_opcodes():
            if kind in ("insert", "replace"):
                foreign += live[a:b]
        kept = "\n".join(foreign).strip("\n")
        before, after = text[:found.start()].rstrip("\n"), text[found.end():].lstrip("\n")
        text = "\n\n".join(piece for piece in (before, kept, after) if piece)
        text = text if text.endswith("\n") else text + "\n"
    return text


def hypr_files(home, root):
    """hyprland.lua with our one block in it, and its neighbours without the old blocks."""
    entry = read(home.hypr / "hyprland.lua")
    if entry is None:
        raise Refused(f"{home.short(home.hypr / 'hyprland.lua')} is missing. Run \"omarchy refresh hyprland\" first.")
    old = {}
    for file in sorted((root / "hyprland").glob("*.lua")):
        old[file.stem] = file.read_text().partition(f"-- >>> {file.stem} >>>\n")[2].splitlines()[:-1]
    out = {}
    for path in sorted(home.hypr.glob("*.lua")):
        text = read(path)
        if text is not None and (new := without_old_blocks(text, old)) != text:
            out[path] = new
    entry = OLD_FLAGS.sub("-- omarchy_preinstalled_bindings = false\n", out.get(home.hypr / "hyprland.lua", entry))
    entry = re.sub(r"^-- >>> hydro >>>\n.*?^-- <<< hydro <<<\n\n?", "", entry, flags=re.S | re.M)
    if not (line := OMARCHY_LINE.search(entry)):
        raise Refused(f"{home.short(home.hypr / 'hyprland.lua')} does not load Omarchy's defaults, so there is no safe place for the keys.")
    out[home.hypr / "hyprland.lua"] = entry[:line.start()] + BLOCK + entry[line.start():]
    return out


# -------------------------------------------------------- testing a config without a desktop

class Config:
    """What a Hyprland config asks for, read without a compositor in about 0.05 s."""

    def __init__(self, home, extra_bins=()):
        done = run(["lua", HERE / "lib/load-config.lua", home.hypr / "hyprland.lua"], env=home.env())
        rows = [line.split("\t") for line in done.stdout.splitlines()]
        self.errors = [r[1] for r in rows if r[0] == "error"]
        if done.returncode:
            self.errors.append(last_line(done.stderr) or "they do not load")
        self.binds = [dict(zip(("keys", "when", "runs", "does", "from"), r[1:])) for r in rows if r[0] == "bind"]
        self.rules = [r[1:] for r in rows if r[0] == "rule"]
        self.starts = [r[1] for r in rows if r[0] == "start"]
        self.home, self.extra_bins = home, set(extra_bins)

    @staticmethod
    def same(keys):
        return "+".join(sorted(k.strip().upper() for k in keys.split("+")))

    def keys(self):
        return {(self.same(b["keys"]), b["when"]) for b in self.binds}

    def broken(self):
        """Mistakes that must never go live."""
        if self.errors:
            return [f"There is a mistake in the desktop settings: {plain_error(e)}" for e in self.errors]
        out, where = [], defaultdict(list)
        for bind in self.binds:
            where[self.same(bind["keys"]), bind["when"]].append(bind)
        for binds in where.values():
            if len(binds) > 1:
                places = " and ".join(sorted({self.home.short(Path(b["from"].rpartition(":")[0])) for b in binds}))
                out.append(f'{nice_keys(binds[0]["keys"])} is set {len(binds)} times, in {places}. Keep one of them.')
        out += [f"{nice_keys(k)} does nothing any more." for k in MUST_WORK if (self.same(k), "press") not in where]
        return out + [*dict.fromkeys(f'{nice_keys(b["keys"])} runs "{program}", which is not installed.' for b, program in self.missing())]

    def missing(self):
        path = f"{self.home.dir}/.local/bin:{OMARCHY}/bin:{os.environ.get('PATH', '/usr/bin')}"
        for bind in self.binds:
            program = bind["runs"].split(" ")[0]
            if program and not program.startswith(("hl.", "function:")) and program not in self.extra_bins \
                    and not shutil.which(program, path=path):
                yield bind, program

    def shared_screens(self):
        """Two apps that would open on the same screen."""
        screens = defaultdict(set)
        for rule, place in self.rules:
            app, screen = re.search(r"class=([^},]+)", rule), re.search(r"workspace=(\d+)", rule)
            if app and screen and "/.config/hypr/" in place:
                screens[int(screen[1])].add(app[1])
        return {screen: sorted(apps) for screen, apps in screens.items() if len(apps) > 1}


# ------------------------------------------------------------------------ planning

class Plan:
    """What apply would do: `want` maps each path to what it should hold."""

    def __init__(self, home, root):
        self.home, self.root = home, root
        self.want, self.notes, self.units, self.after, self.bins = {}, [], [], [], []
        self.old = home.applied()
        self.files, self.ini = {}, {}  # what we own, for next time
        if not OMARCHY.is_dir():
            raise Refused("This computer does not run Omarchy, so there is nothing to set up.")
        found = parts(root)
        if not found:
            raise Refused(f"{root} does not hold a hydro desktop.")
        bad = [f"{f.name}/install.json: {p}" for f in found for p in manifest_problems(f, read_json(f / "install.json"))]
        if bad:
            raise Refused("The parts list is wrong:\n  " + "\n  ".join(bad))
        self.release = self.release_id()
        self.want[home.share / "current"] = ("link", f"releases/{self.release}")
        for part in found:
            self.add_part(part, read_json(part / "install.json"))
        self.hide_launchers()
        self.retire()
        for path, text in hypr_files(home, root).items():
            self.merge(path, text)
        self.changes = {p: t for p, t in self.want.items() if mark(look(p)) != mark(t)}

    def release_files(self):
        for folder, names, files in os.walk(self.root):
            names[:] = sorted(n for n in names if n not in SKIP)
            for name in sorted(files):
                file = Path(folder, name)
                if name != ".git" and not name.endswith((".pyc", ".hydro-new")) and file.is_file():
                    yield file.relative_to(self.root), file

    def release_id(self):
        digest = hashlib.sha256()
        for name, file in self.release_files():
            digest.update(f"{name}\0{os.access(file, os.X_OK)}\0".encode() + hashlib.sha256(file.read_bytes()).digest())
        return digest.hexdigest()[:12]

    def add_part(self, part, manifest):
        home, inside = self.home, part.relative_to(self.root)
        for source in manifest.get("bins", []):
            link = os.path.relpath(home.share / "current" / inside / source, home.dir / ".local/bin")
            self.bins.append(Path(source).name)
            self.own(home.dir / ".local/bin" / Path(source).name, ("link", link))
        for row in manifest.get("files", []):
            self.own(home.path(row["dest"]), self.copy_of(part / row["src"]))
        for row in manifest.get("dirs", []):
            for file in sorted((part / row["src"]).rglob("*")):
                if file.is_file() and "__pycache__" not in file.parts:
                    self.own(home.path(row["dest"]) / file.relative_to(part / row["src"]), self.copy_of(file))
        for row in manifest.get("generate", []):
            made = run([part / row["run"][0], *row["run"][1:]], cwd=part, env=home.env())
            if made.returncode or not made.stdout.strip():
                raise Refused(f"{inside / row['run'][0]} could not make {row['dest']}: {last_line(made.stderr) or 'it printed nothing'}")
            self.own(home.path(row["dest"]), ("file", made.stdout.encode(), 0o644))
        for row in manifest.get("merge_ini", []):
            path, wanted = home.path(row["dest"]), read_ini((part / row["src"]).read_text())
            text, kept = set_ini(self.current(path), wanted, self.old["ini"].get(home.short(path), {}))
            self.merge(path, text)
            for section, values in wanted.items():
                self.ini.setdefault(home.short(path), {}).setdefault(section, {}).update(values)
            self.notes += [f"Kept your own choice for {key} in {home.short(path)}." for key in kept]
        if swaps := manifest.get("bar", {}).get("replace"):
            self.swap_bar(swaps)
        self.units += [u["name"] for u in manifest.get("units", []) if u["enable"]]
        self.after += manifest.get("after", [])

    @staticmethod
    def copy_of(file):
        return ("file", file.read_bytes(), 0o755 if os.access(file, os.X_OK) else 0o644)

    def current(self, path):
        """The text a merge starts from: another part's merge, or what is there now."""
        thing = self.want.get(path)
        return thing[1].decode() if thing else read(path)

    def merge(self, path, text):
        path = path.resolve() if path.is_symlink() else path  # a dotfiles link stays a link
        thing = look(path)
        self.want[path] = ("file", text.encode(), thing[2] if thing else 0o644)

    def swap_bar(self, swaps):
        path = self.home.dir / ".config/omarchy/shell.json"
        text = self.current(path) or read(Path("/etc/skel/.config/omarchy/shell.json"))
        try:
            text, missing = swap_widgets(text, swaps)
        except (TypeError, ValueError, KeyError, AttributeError):
            self.notes.append(f"The bar was left alone: {self.home.short(path)} cannot be read.")
            return
        self.merge(path, text)
        self.notes += [f"The bar has no {name}, so nothing was swapped for it." for name in missing]

    def own(self, path, thing):
        """A whole file or link of ours. One that somebody else wrote or edited is kept."""
        if path in self.want:
            raise Refused(f"Two parts both install {self.home.short(path)}.")
        name, there = self.home.short(path), look(path)
        if path.is_dir() and not path.is_symlink():
            raise Refused(f"{name} is a folder, but a file belongs there.")
        ours = self.old["files"].get(name)
        stock = mark(look(Path("/etc/skel", path.relative_to(self.home.dir))))  # as Omarchy delivered it
        if there and mark(there) not in (mark(thing), ours, stock) and not self.is_old_copy(there):
            if not (ours and self.stops_the_keys(path)):
                self.notes.append(f"Kept {name}: " + ("you changed it." if ours else "it was there already and is not ours."))
                if ours:
                    self.files[name] = ours
                return
            self.notes.append(f"Replaced {name}: there was a mistake in it. hydro undo brings your version back.")
        self.want[path], self.files[name] = thing, mark(thing)

    def stops_the_keys(self, path):
        """Is the desktop's settings mistake in this file? Then keeping it would leave no way out."""
        return path.parent == self.home.hypr / "hydro" and any(f"/hydro/{path.name}" in e for e in Config(self.home).errors)

    def is_old_copy(self, thing):
        """Did an earlier version of this repository put it there? Then it may be replaced."""
        if thing[0] == "link":
            return "/jarvis/bin/" in thing[1] or "share/hydro/" in thing[1]
        if re.fullmatch(rb"\[Desktop Entry\]\nType=Application\nName=.*\nHidden=true\nNoDisplay=true\n", thing[1]):
            return True  # the stub launchers that broke double-clicking text files
        blobs = {thing[1], thing[1].replace(str(self.home.dir).encode(), b"@HOME@")}
        return any(run(["git", "-C", self.root, "cat-file", "-e",
                        hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()]).returncode == 0 for b in blobs)

    def hide_launchers(self):
        """Take tools nobody here starts out of the app list. They still open files."""
        for name in (read(self.root / "launchers/hide.txt") or "").split("\n"):
            source = Path("/usr/share/applications", f"{name}.desktop")
            if name and not name.startswith("#") and (text := read(source)):
                head, sep, rest = text.partition("[Desktop Entry]\n")
                rest = re.sub(r"^NoDisplay=.*\n", "", rest, flags=re.M)
                self.own(self.home.dir / ".local/share/applications" / source.name,
                         ("file", f"{head}{sep}NoDisplay=true\n{rest}".encode(), 0o644))

    def retire(self):
        """Remove what we installed earlier and no longer ship, unless somebody edited it."""
        for name, ours in self.old["files"].items():
            path = self.home.path(name)
            if name not in self.files and (there := look(path)):
                if mark(there) == ours:
                    self.want[path] = None
                else:
                    self.notes.append(f"Kept {name}: you changed it.")
        for link in sorted((self.home.dir / ".local/bin").glob("jarvis-*")):  # links into an old checkout
            if link not in self.want and link.is_symlink() and not link.exists() and self.is_old_copy(look(link)):
                self.want[link] = None

    def test(self):
        """Load the result in a copy of the home folder. Returns what is wrong and the number of keys."""
        home = self.home
        cache = home.dir / ".cache/hydro"
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache, prefix="test-") as folder:
            copy = Home(folder)
            for part in (".config/hypr", ".config/omarchy/extensions", ".local/state/omarchy/toggles",
                         ".local/state/omarchy/current/theme", ".local/state/omarchy/windows"):
                if (home.dir / part).is_dir():
                    shutil.copytree(home.dir / part, copy.dir / part, symlinks=False, ignore_dangling_symlinks=True,
                                    ignore=shutil.ignore_patterns("*.png", "*.jpg", "backgrounds"))
            if (home.state / "advanced").exists():
                put(copy.state / "advanced", ("file", b"", 0o644))
            for path, thing in self.changes.items():
                if path.is_relative_to(home.dir / ".config") and (thing is None or thing[0] == "file"):
                    put(copy.dir / path.relative_to(home.dir), thing)
            before, after = Config(home), Config(copy, self.bins)
        same = set(before.broken())
        wrong = [p.replace(str(copy.dir), "~") for p in after.broken() if p not in same]
        ours_before = any(re.search(rb"^-- >>> (hydro|simple-keys) >>>", t[1], re.M)
                          for f in home.hypr.glob("*.lua") if (t := look(f)) and t[0] == "file")
        if ours_before and not (before.errors or after.errors):  # else those are Omarchy's own keys, which we replace
            wrong += [f"{nice_keys(k)} would stop working." for k, when in sorted(before.keys() - after.keys()) if when == "press"]
        return wrong, len(after.binds)


def describe(plan):
    """One line for each change; many alike in one folder become one line."""
    alike = defaultdict(list)
    for path, thing in sorted(plan.changes.items()):
        if path != plan.home.share / "current":
            there = path.exists() or path.is_symlink()
            alike["remove" if thing is None else "change" if there else "add", path.parent].append(path)
    for (word, folder), paths in alike.items():
        if len(paths) > 6:
            yield f"  {word:7}{len(paths)} files in {plan.home.short(folder)}"
        else:
            yield from (f"  {word:7}{plan.home.short(path)}" for path in paths)


def cmd_plan(home, root):
    plan = Plan(home, root)
    if not plan.changes:
        print("Nothing to do: everything is up to date.")
    else:
        wrong, keys = plan.test()
        print("hydro apply would make these changes:", *describe(plan), sep="\n")
        print(f"The desktop would answer to {keys} keys.")
        if wrong:
            print("It would refuse, because:", *wrong, sep="\n  ")
    for note in plan.notes:
        print(note)
    return 0


# ------------------------------------------------------------------ apply and undo

@contextlib.contextmanager
def only_one(home):
    """Two runs at once would undo each other's work."""
    home.state.mkdir(parents=True, exist_ok=True)
    with open(home.state / "lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Refused("hydro is already running. Wait for it to finish, then try again.") from None
        yield


def snapshots(home):
    return sorted(p for p in (home.state / "undo").glob("*") if (p / "manifest.json").exists())


def save(home, plan):
    """Keep the old version of everything about to change."""
    folder = home.state / "undo" / time.strftime("%Y%m%d-%H%M%S")
    while folder.exists():
        folder = folder.with_name(folder.name + "x")
    folder.mkdir(parents=True)
    rows, missing = [], set()
    for i, (path, thing) in enumerate(plan.changes.items()):
        old = look(path)
        if old and old[0] == "file":
            put(folder / f"{i}", old)
        rows.append({"path": home.short(path), "old": f"{i}" if old and old[0] == "file" else old and {"link": old[1]},
                     "now": mark(thing)})
        for parent in path.parents:
            if parent.exists():
                break
            missing.add(home.short(parent))
    manifest = {"rows": rows, "made_dirs": sorted(missing, reverse=True), "applied": read_json(home.state / "applied.json"),
                "units": [], "advanced": home.was_advanced}
    put(folder / "manifest.json", ("file", json.dumps(manifest, indent=1).encode(), 0o600))
    return folder


def restore(home, folder, everything=False):
    """Put the saved versions back. Files changed since then are left alone and returned."""
    manifest = read_json(folder / "manifest.json")
    rows = {home.path(r["path"]): r for r in manifest["rows"]}
    changed = [] if everything else [p for p, r in rows.items() if mark(look(p)) != r["now"]]
    leave = set(changed)
    if any(p.is_relative_to(home.hypr) for p in changed):
        # Keys, the commands they run and the release belong together: half of them would leave dead keys.
        leave |= {p for p in rows if p.is_relative_to(home.hypr) or p.is_relative_to(home.dir / ".local/bin")
                  or p.is_relative_to(home.share)}
    if home.live:
        for unit in manifest["units"]:
            run(["systemctl", "--user", "disable", "--now", unit])
    for path in sorted(rows.keys() - leave, key=last_things_last):
        old = rows[path]["old"]
        if isinstance(old, dict):
            put(path, ("link", old["link"]))
        else:
            put(path, look(folder / old) if old else None)
    for name in manifest["made_dirs"]:
        with contextlib.suppress(OSError):
            home.path(name).rmdir()  # only when empty
    put(home.state / "advanced", ("file", b"", 0o644) if manifest["advanced"] else None)
    if manifest["applied"]:
        applied = manifest["applied"]
        now = home.applied()["files"]
        applied["files"].update({home.short(p): now[home.short(p)] for p in leave if home.short(p) in now})
        write_json(home.state / "applied.json", applied)
    elif not leave:
        (home.state / "applied.json").unlink(missing_ok=True)
    if home.live:
        run(["systemctl", "--user", "daemon-reload"])
        hyprctl("reload")
    shutil.rmtree(folder)
    return changed


def write_json(path, value):
    put(path, ("file", json.dumps(value, indent=1, sort_keys=True).encode(), 0o600))


def cmd_apply(home, root):
    with only_one(home):
        plan = Plan(home, root)
        for note in plan.notes:
            print(note)
        if not plan.changes:
            print("Nothing to do: everything is up to date.")
            return 0
        wrong, keys = plan.test()
        if wrong:
            raise Refused("Nothing was changed, because the result would not work:\n  " + "\n  ".join(wrong))
        errors_before = config_errors() if home.live else ""
        copy_release(home, plan)
        print("Changing:", *describe(plan), sep="\n")
        folder = save(home, plan)
        try:
            for path in sorted(plan.changes, key=last_things_last):
                put(path, plan.changes[path])
            write_json(home.state / "applied.json", {"files": plan.files, "ini": plan.ini, "release": plan.release,
                                                     "from": str(home.checkout or root), "when": int(time.time())})
            problem = go_live(plan, folder, keys, errors_before) if home.live else ""
        except (OSError, KeyboardInterrupt) as error:
            problem = f"It stopped halfway ({error or 'interrupted'})."
        if problem:
            restore(home, folder, everything=True)
            raise Refused(f"{problem}\nEverything was put back as it was.")
        tidy(home)
        print(f"Done. The desktop answers to {keys} keys." if home.live else f"Done. The settings hold {keys} keys.")
        for argv in plan.after if home.live else []:
            done = run(argv, cwd=root)
            if done.returncode:
                print(f"One last step did not work: {' '.join(argv)}: {last_line(done.stderr)}")
        print('To go back: hydro undo')
        return 0


def go_live(plan, folder, keys, errors_before):
    """Switch the running desktop over. Returns what went wrong, or nothing."""
    run(["systemctl", "--user", "daemon-reload"])
    new = [u for u in plan.units if run(["systemctl", "--user", "is-enabled", "--quiet", u]).returncode]
    manifest = read_json(folder / "manifest.json")
    write_json(folder / "manifest.json", {**manifest, "units": new})
    for unit in new:
        done = run(["systemctl", "--user", "enable", "--now", unit])
        if done.returncode:
            return f"The background service {unit} would not start: {last_line(done.stderr)}"
    if bind_count() is None:
        print("The desktop is not running, so the new keys start at the next login.")
        return ""
    hyprctl("reload")
    count, errors, start = None, errors_before, time.monotonic()
    # The desktop needs a moment to read its settings again; a mistake shows at once.
    while time.monotonic() < start + (5 if errors in ("", errors_before) else 1):
        time.sleep(0.15)
        count, errors = bind_count(), config_errors()
        if count == keys and errors in ("", errors_before):
            return ""
    if errors not in ("", errors_before):
        return f"The desktop did not accept the new settings: {(errors.splitlines() or ['no answer'])[0]}"
    return f"The desktop answers to {count or 'no'} keys instead of {keys}."


def copy_release(home, plan):
    """Commands run from this copy, so changing the checkout never changes a running desktop."""
    target = home.share / "releases" / plan.release
    if target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    building = Path(tempfile.mkdtemp(dir=target.parent, prefix=".new-"))
    try:
        for name, file in plan.release_files():
            (building / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, building / name)
        building.chmod(0o755)
        building.rename(target)
    except OSError as error:
        shutil.rmtree(building, ignore_errors=True)
        raise Refused(f"Nothing was changed: could not copy the files ({error.strerror}).") from None


def tidy(home):
    """Keep the last few undo steps and only the releases they need."""
    for old in snapshots(home)[:-KEEP]:
        shutil.rmtree(old)
    needed = {Path(os.readlink(home.share / "current")).name} if (home.share / "current").is_symlink() else set()
    for snap in snapshots(home):
        for row in read_json(snap / "manifest.json")["rows"]:
            if row["path"].endswith("share/hydro/current") and isinstance(row["old"], dict):
                needed.add(Path(row["old"]["link"]).name)
    for release in (home.share / "releases").glob("*"):
        if release.name not in needed:
            shutil.rmtree(release)
    for folder in (home.share / "releases", home.share, home.state / "undo"):
        with contextlib.suppress(OSError):
            folder.rmdir()  # only when empty


def cmd_undo(home, root):
    with only_one(home):
        if not (steps := snapshots(home)):
            raise Refused("There is nothing to undo.")
        changed = restore(home, steps[-1])
        tidy(home)
        if not changed:
            print("Undone. Everything is back as it was before the last apply.")
            return 0
        print("Undone, except for files somebody changed since then. These were left alone:")
        print(*(f"  {home.short(p)}" for p in changed), sep="\n")
        if any(p.is_relative_to(home.hypr) for p in changed):
            print("The keys and their commands belong with them, so those stay as they are too.")
        return 0


# ---------------------------------------------------------------------------- keys

NICE = {"MENU": "Caps Lock", "PRINT": "Print Screen", "RETURN": "Enter", "EQUAL": "=", "COMMA": "comma",
        "ESCAPE": "Escape", "SPACE": "Space", "TAB": "Tab", "XF86CALCULATOR": "Calculator key"}


def nice_keys(keys):
    order = ("SUPER", "CTRL", "ALT", "SHIFT")
    names = sorted((k.strip().upper() for k in keys.split("+")), key=lambda k: order.index(k) if k in order else 9)
    return " + ".join(NICE.get(k, k if len(k) == 1 or re.fullmatch(r"F\d+", k) else k.title()) for k in names)


def key_rows(home):
    """(title, [(keys, what it does)]) from the settings themselves, so the list is always true."""
    config = Config(home)
    if config.errors:
        raise Refused(f"There is a mistake in the desktop settings: {plain_error(config.errors[0])}")
    groups = {"Apps": [], "Everything else": [], "Added on this computer": []}
    merged = {}
    for b in config.binds:
        if not b["does"] or b["when"] == "release" or "XF86" in b["keys"] and "Calc" not in b["keys"]:
            continue
        ours = "/hypr/hydro/" in b["from"] or str(OMARCHY) in b["from"]
        group = "Added on this computer" if not ours else "Apps" if b["runs"].startswith("hydro open ") else "Everything else"
        does = re.sub(r"^Universal (\w)", lambda m: m[1].upper(), b["does"])
        merged.setdefault((group, does), []).append(nice_keys(b["keys"]))
    for (group, does), keys in merged.items():
        groups[group].append((" or ".join(keys), does))
    return [(title, rows) for title, rows in groups.items() if rows]


def cmd_keys(home, root, markdown=False):
    if markdown:
        print("# The keys\n\nThe **Super key** has the Windows logo, next to the space bar. Hold it, then press the other key.")
        print("Every app has its own full-size screen, and its key jumps straight to it.")
    for title, rows in key_rows(home):
        if markdown:
            print(f"\n## {title}\n\n| Press | What happens |\n|---|---|")
            print(*(f"| **{keys}** | {does} |" for keys, does in rows), sep="\n")
        else:
            print(f"{title}\n" + "\n".join(f"  {keys:28}{does}" for keys, does in rows) + "\n")
    also = ["Three fingers sideways on the touchpad: the next screen.", "Both Shift keys together: CAPITALS on or off.",
            "Left Alt + Right Alt together: English, Arabic or Urdu keyboard."]
    print(*(["\n## Also\n"] if markdown else ["Also"]), *(f"{'-' if markdown else ' '} {line}" for line in also), sep="\n")
    return 0


def cmd_advanced(home, root, switch):
    flag = home.state / "advanced"
    before, after = look(flag), ("file", b"", 0o644) if switch == "on" else None
    put(flag, after)
    try:
        with contextlib.redirect_stdout(None):  # the menu file and the keys both depend on the flag
            cmd_apply(home, root)
    except Refused:
        put(flag, before)
        raise
    if home.live:
        hyprctl("reload")
    print("Advanced mode is on: Super + Shift + Space opens all of Omarchy's menu." if switch == "on"
          else "Advanced mode is off.")
    return 0


# ---------------------------------------------------------------------------- main

HELP = """hydro keeps this desktop installed, healthy and easy to undo.

  hydro check            is everything all right? (--json for programs, --notify to say it on screen)
  hydro keys             the keys this desktop answers to
  hydro open APP         jump to an app, or start it: whatsapp, gmail, quotes, drawings, cad ...
  hydro plan             show what apply would change
  hydro apply            install or update; it tests first and puts everything back if something is wrong
  hydro undo             go back to how it was before the last apply
  hydro advanced on|off  show or hide Omarchy's full menu

  --home DIR             work on another home folder and leave the running desktop alone
  --installed            with apply: do the installed version again, for example after an Omarchy update
"""


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help") or "--help" in argv or "-h" in argv:
        print(HELP, end="")
        return 0
    parser = argparse.ArgumentParser(add_help=False, exit_on_error=False)
    parser.add_argument("command", choices=["plan", "apply", "check", "undo", "keys", "advanced"])
    parser.add_argument("switch", nargs="?", choices=["on", "off"])
    parser.add_argument("--home")
    for flag in ("--json", "--notify", "--markdown", "--installed"):
        parser.add_argument(flag, action="store_true")
    try:
        args, extra = parser.parse_known_args(argv)
        if extra or (args.command == "advanced") != bool(args.switch) or args.home and not Path(args.home).is_dir():
            raise argparse.ArgumentError(None, "")
    except argparse.ArgumentError:
        print(f'hydro does not understand "{" ".join(argv)}". Try: hydro --help', file=sys.stderr)
        return 2
    sys.stdout.reconfigure(line_buffering=True)  # keep our lines and error lines in order
    if os.geteuid() == 0:
        print("Run hydro as yourself, without sudo.", file=sys.stderr)
        return 1
    home = Home(args.home)
    root, installed = HERE, (home.share / "current").resolve()
    checkout = Path(home.applied().get("from", ""))
    if (args.installed or args.command == "advanced") and installed.exists():
        root, home.checkout = installed, checkout
    elif HERE == installed and (checkout / "lib/hydro.py").exists():
        root = checkout  # the installed copy updates from where it came from
    try:
        if args.command == "check":
            sys.dont_write_bytecode = True  # a check changes nothing, not even here
            sys.path.insert(0, str(HERE / "lib"))
            import check
            return check.main(home, args.json, args.notify)
        more = {"keys": [args.markdown], "advanced": [args.switch]}.get(args.command, [])
        return globals()[f"cmd_{args.command}"](home, root, *more)
    except Refused as why:
        print(why, file=sys.stderr)
        return 1
    except BrokenPipeError:  # "hydro check | head" is fine
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0


if __name__ == "__main__":
    sys.modules["hydro"] = sys.modules["__main__"]
    sys.exit(main(sys.argv[1:]))
