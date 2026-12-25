"""hydro check: is everything all right? Reads only; starts nothing and changes nothing.

Each check yields (level, id, what a person would say, what to do about it).
Levels: "attention" (something is broken or about to be), "note" (good to know), "fine".
"""
import ctypes, json, os, re, shutil, struct, time
from pathlib import Path

from hydro import HERE, OMARCHY, Config, bind_count, config_errors, is_stock_bar, look, mark, plain_error, read, run

GB = 1 << 30
HELPER = "Ask whoever looks after this laptop."


def was_reset(home):
    """"omarchy refresh hyprland", or a big update, puts Omarchy's own settings back over ours."""
    return bool(home.applied()["files"]) and "-- >>> hydro >>>" not in (read(home.hypr / "hyprland.lua") or "")


def setup(home):
    applied = home.applied()
    if not applied["files"]:
        yield "attention", "setup", "This desktop has not been set up with hydro yet.", "Run: hydro apply"
        return
    if was_reset(home):
        yield "attention", "reset", "The desktop was set back to Omarchy's own keys.", "Run: hydro apply"
    bar = read(home.bar) or ""
    if applied.get("bar") and not any(f'"{ours}"' in bar for ours in applied["bar"].values()) and is_stock_bar(bar):
        yield "attention", "bar", "The bar was set back to Omarchy's own, without the Home button.", "Run: hydro apply"
    changed = [n for n, ours in applied["files"].items() if mark(look(home.path(n))) != ours]
    if changed:
        yield ("note", "edited", f"{count(len(changed), 'installed file')} changed since the last apply: {some(changed)}.",
               "Your versions are kept. To get ours back, delete them and run: hydro apply")


def keys(home):
    if was_reset(home):
        return  # whatever else is wrong with the keys comes from that
    config = Config(home)
    problems = config.broken()
    for problem in problems:
        ours = any("/hypr/hydro/" in e for e in config.errors)
        yield "attention", "keys", problem, "Run: hydro apply" if ours else HELPER
    if home.live and (live := bind_count()) is not None:
        refused = [] if problems else [e for e in config_errors().splitlines() if ".lua:" in e]
        if refused:
            yield "attention", "settings", f"The desktop did not accept one of its settings: {plain_error(refused[0])}", "Run: hydro undo"
        elif not problems and live != len(config.binds):
            yield "attention", "reload", "The desktop is still using older keys.", "Log out and in again."
    if not problems:
        yield "fine", "keys", f"{len(config.binds)} keys work", ""
    table = json.loads((HERE / "apps.json").read_text())["apps"]
    for screen, classes in config.shared_screens().items():
        names = [next((a["name"] for a in table if a["class"] == c), re.sub(r"[\\^$]|__-Default|chrome-", "", c)) for c in classes]
        yield ("note", "screens", f"{' and '.join(names)} both open on screen {screen}.",
               "Give one of them its own number in ~/.config/hypr/hyprland.lua.")


def commands(home):
    broken = [p.name for p in sorted((home.dir / ".local/bin").glob("*")) if p.is_symlink() and not p.exists()]
    if broken:
        yield "note", "links", f"In ~/.local/bin, {some(broken)} no longer lead{'s' * (len(broken) == 1)} anywhere.", "Safe to delete."
    path = f"{home.dir}/.local/bin:{OMARCHY}/bin:{os.environ.get('PATH', '/usr/bin')}"
    dead = []
    for file in sorted((home.dir / ".local/share/applications").glob("*.desktop")):
        entry = dict(re.findall(r"^(Name|Exec|NoDisplay|Hidden)=(.*)$", (read(file) or "").partition("\n[")[0], re.M))
        program = re.match(r'"([^"]+)"|(\S+)', entry.get("Exec", ""))
        if program and "true" not in (entry.get("NoDisplay"), entry.get("Hidden")) \
                and not shutil.which(program[1] or program[2], path=path):
            dead.append(entry.get("Name", file.stem))
    if dead:
        yield "note", "launchers", f"In the app list but not installed: {some(dead)}.", "Install the program or delete the entry."


def services(home):
    for args, level, whose in ((["--user"], "attention", "of this account"), ([], "note", "of the computer")):
        names = [line.split()[0] for line in
                 run(["systemctl", *args, "--failed", "--plain", "--no-legend"], timeout=5).stdout.splitlines() if line.strip()]
        if names:
            yield level, "services", f"{count(len(names), 'background service')} {whose} stopped working: {some(names)}.", HELPER
        elif args:
            yield "fine", "services", "background services run", ""


def memory(home):
    info = {k: int(v) * 1024 for k, v in re.findall(r"^(\w+):\s+(\d+) kB", read(Path("/proc/meminfo")) or "", re.M)}
    free, swap, swap_free = info["MemAvailable"], info["SwapTotal"], info["SwapFree"]
    if free < 0.1 * info["MemTotal"] or swap and swap_free < 0.15 * swap:
        yield ("attention", "memory", f"Memory is nearly used up: {size(free)} free, and {size(swap_free)} of {size(swap)} overflow space left.",
               "Close windows you do not need, big AI jobs first.")
    else:
        yield "fine", "memory", f"{size(free)} of memory free", ""


def tmp_use():
    """How full /tmp is for this person, 0 to 1: their own quota if there is one, else the folder."""
    stat, answer = os.statvfs("/tmp"), ctypes.create_string_buffer(256)
    use = 1 - stat.f_bavail / stat.f_blocks if stat.f_blocks else 0
    folder = os.open("/tmp", os.O_RDONLY)
    try:  # quotactl_fd(Q_GETQUOTA) is call 443 on every platform; 0x80000700 is that request for a user
        if ctypes.CDLL(None).syscall(443, folder, 0x80000700, os.getuid(), answer) == 0:
            limit, _, used = struct.unpack("3Q", answer.raw[:24])
            use = max(use, used / (limit * 1024)) if limit else use
    finally:
        os.close(folder)
    return use


def biggest_in_tmp():
    """Names the folder to look at first: it may be somebody's work, and a restart would delete it."""
    rows = [line.split("\t") for line in run(["du", "-xk", "--max-depth=1", "/tmp"], timeout=10).stdout.splitlines()]
    size_, name = max(((int(kb), path) for kb, path in rows if path != "/tmp"), default=(0, ""))
    return f"Most of it is {name} ({size(size_ * 1024)}). " if size_ > 200 * 1024 else ""


def disk(home):
    use = tmp_use()
    if use > 0.85:
        yield ("attention", "tmp", f"The scratch space (/tmp) is {use:.0%} full, so some programs may stop working.",
               f"{biggest_in_tmp()}A restart empties /tmp for good, so first move out whatever is still needed.")
    space = shutil.disk_usage(home.dir)
    if space.free < max(10 * GB, 0.03 * space.total):
        yield "attention", "disk", f"Only {size(space.free)} of disk space is left.", "Empty the bin and move old files to another disk."
    else:
        yield "fine", "disk", f"{size(space.free)} of disk free", ""


def phone(home):
    """systemd says "running" even when the assistant was signed out, so read its screen."""
    if run(["systemctl", "--user", "is-active", "jarvis-remote.service"], timeout=5).stdout.strip() != "active":
        return
    screen = run(["tmux", "capture-pane", "-p", "-t", "jarvis"], timeout=5).stdout
    if re.search(r"Remote Control disconnected|login expired|run /login", screen, re.I):
        yield ("attention", "phone", "Jarvis on the phone is signed out, so it does not answer there.",
               "In a terminal run: jarvis-remote attach. Then type /login and follow the steps.")
    elif screen.strip():
        yield "fine", "phone", "Jarvis on the phone is connected", ""


def updates(home):
    if not Path("/usr/lib/modules", os.uname().release).is_dir():
        yield "attention", "restart", "An update is waiting for a restart.", "Save your work and restart the laptop."
    tested = re.search(r"^omarchy (\S+)", read(HERE / "VERSION") or "", re.M)
    installed = next(Path("/var/lib/pacman/local").glob("omarchy-[0-9]*"), None)
    installed = installed and installed.name.split("-")[1]
    if tested and installed and installed != tested[1]:
        yield ("note", "version", f"Omarchy is now {installed}; this desktop was last tested with {tested[1]}.",
               "Fine if everything works. If something looks wrong, mention this.")
    with open("/var/log/pacman.log", "rb") as log:
        log.seek(max(0, os.fstat(log.fileno()).st_size - 4_000_000))
        last = re.findall(rb"^\[(\d{4}-\d\d-\d\d)\S*\] \[PACMAN\] starting full system upgrade", log.read(), re.M)
    if last:
        days = int((time.time() - time.mktime(time.strptime(last[-1].decode(), "%Y-%m-%d"))) / 86400)
        if days > 30:
            yield ("attention" if days > 90 else "note", "updates", f"The last update was {days} days ago.",
                   "When you have half an hour and no call coming up: Home > Settings and help > Update this computer, then restart.")


def safety(home):
    known = re.compile(r"backup|restic|borg|kopia|rclone|duplic|btrbk|vorta|deja-dup|pika", re.I)
    places = [home.dir / ".config/systemd/user", Path("/etc/systemd/system"), home.dir / ".config/autostart"]
    if not any(known.search(p.name) for folder in places if folder.is_dir() for p in folder.iterdir()):
        yield "note", "backup", "No backup of your files is set up. If the laptop is lost, so are they.", HELPER
    printers = Path("/etc/cups/printers.conf")
    if printers.parent.is_dir() and not (printers.exists() and printers.stat().st_size):
        yield "note", "printer", "No printer is set up.", "Open http://localhost:631 in the browser and choose Administration."


# ------------------------------------------------------------------------ the report

def count(n, noun):
    return f"One {noun}" if n == 1 else f"{n} {noun}s"


def some(names, most=4):
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")


def size(amount):
    return f"{amount / GB:.1f} GB" if amount < 10 * GB else f"{amount / GB:.0f} GB"


def report(home):
    found = {"attention": [], "note": [], "fine": []}
    checks = [setup, keys, commands] + ([services, memory, disk, phone, updates, safety] if home.live else [])
    for check in checks:
        try:
            for level, name, text, fix in check(home):
                found[level].append({"id": name, "text": text, "fix": fix})
        except Exception as error:  # one check that cannot run must not hide the others
            found["note"].append({"id": check.__name__, "text": f"Could not look at {check.__name__}: {error}.", "fix": HELPER})
    bad = found["attention"]
    say = ("Everything is fine." if not bad else f"One thing needs attention. {bad[0]['text']}" if len(bad) == 1
           else f"{len(bad)} things need attention. " + " ".join(b["text"] for b in bad[:3]))
    return {"ok": not bad, "say": say, "attention": bad, "good_to_know": found["note"], "fine": [f["text"] for f in found["fine"]]}


def main(home, as_json, notify):
    result = report(home)
    title = count(len(result["attention"]), "thing") + (" needs" if len(result["attention"]) == 1 else " need") + " attention"
    if as_json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    elif notify:
        if not result["ok"]:
            body = "\n".join(row["text"] for row in result["attention"][:3])
            run(["omarchy-notification-send", "-g", "󰋼", title, body, "--exec", "hydro-ui", "health"])
    else:
        for title, rows in ((title, result["attention"]), ("Good to know", result["good_to_know"])):
            if rows:
                print(title, *(f"  {row['text']}\n      {row['fix']}" for row in rows), "", sep="\n")
        if result["ok"]:
            print("Everything is fine: " + ", ".join(result["fine"]) + ".")
        elif result["fine"]:
            print("The rest is fine: " + ", ".join(result["fine"]) + ".")
    return 0
