"""What every jarvis-* command shares: where things live, running tools, and the screen."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

HOME = os.path.expanduser("~")
PART = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", ".."))  # the jarvis folder of this release
OURS = os.path.join(HOME, ".local/share/jarvis")    # voices, the voice's Python, the private notes about the owner
STATE = os.path.join(HOME, ".local/state/jarvis")   # the log and today's conversation
CACHE = os.path.join(HOME, ".cache/hydro/jarvis")   # copies of files he asked about
RUN = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or CACHE, "jarvis")  # screenshots, locks
QUIET = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
ICON, BAD = "󰭻", "󰀨"


class Problem(Exception):
    """It did not work, and the message says why in plain words."""
    code = 1


class Unclear(Problem):
    """The request itself was not understood."""
    code = 2


def folders():
    for folder in (RUN, STATE, CACHE):
        os.makedirs(folder, mode=0o700, exist_ok=True)


def run(*argv, timeout=30, **options):
    """Run a tool and keep what it says. Files, not pipes: a window or server that the
    tool leaves behind would hold a pipe open, and we would wait for it to close."""
    with tempfile.TemporaryFile(dir=RUN) as out, tempfile.TemporaryFile(dir=RUN) as err:
        try:
            code = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=err, timeout=timeout, **options).returncode
        except FileNotFoundError:
            raise Problem(f"{os.path.basename(argv[0])} is not installed on this computer.") from None
        except subprocess.TimeoutExpired:
            raise Problem("That took too long, so I stopped it.") from None
        out.seek(0), err.seek(0)
        return subprocess.CompletedProcess(argv, code, out.read().decode(errors="replace").strip(),
                                           err.read().decode(errors="replace").strip())


def ask_json(*argv):
    """What a tool prints as JSON, or None."""
    try:
        return json.loads(run(*argv, timeout=10).stdout)
    except (Problem, ValueError):
        return None


def start(*argv):
    """Open a window that stays when we finish."""
    if not shutil.which(argv[2] if argv[0] == "uwsm-app" else argv[0]):
        raise Problem(f"{argv[-1] if argv[0] == 'uwsm-app' else argv[0]} is not installed on this computer.")
    subprocess.Popen(argv, start_new_session=True, **QUIET)


def one_line(text):
    """Line breaks and other control characters become spaces."""
    return " ".join("".join(" " if unicodedata.category(c) == "Cc" else c for c in str(text)).split())


# Hyprland lists power buttons and an input-method helper as keyboards too. Same rule as Omarchy's bar.
NOT_TYPED_ON = re.compile(r"^(hl-virtual-keyboard|power-button|sleep-button|lid-switch|video-bus)"
                          r"|(-wmi-hotkeys|-wireless-radio-control)(-\d+)?$")
LANGUAGES = {"us": "en", "gb": "en", "ara": "ar", "pk": "ur"}
NAMES = {"en": "English", "ar": "Arabic", "ur": "Urdu"}


def layouts():
    """The keyboard languages, and the number of the one in use."""
    keyboards = [k for k in (ask_json("hyprctl", "devices", "-j") or {}).get("keyboards", []) if not NOT_TYPED_ON.search(k["name"])]
    if not keyboards:
        return ["en"], 0
    used = max(keyboards, key=lambda k: k.get("active_layout_index") or 0)
    return [LANGUAGES.get(name.strip(), "en") for name in used["layout"].split(",")], used.get("active_layout_index") or 0


def language():
    known, now = layouts()
    return known[now] if now < len(known) else "en"


def recording():
    """Is he speaking to Jarvis now? jarvis-ptt writes down its recorder while the key is held."""
    try:
        with open(os.path.join(RUN, "rec.pid")) as file:
            os.kill(int(file.read().split()[0]), 0)
        return True
    except (OSError, ValueError, IndexError):
        return False


def osd(message, icon=ICON, seconds=1.5):
    """The small line at the bottom of the screen. An empty message takes it away."""
    show = ["omarchy-osd", "-i", icon, "-m", message, "-d", str(int(seconds * 1000))]
    try:
        subprocess.run(show if message else ["omarchy-shell", "-q", "osd", "close"], **QUIET)
    except FileNotFoundError:
        pass  # not on this desktop: nothing to show it on


def main(function):
    """Run a command: a plain sentence on stderr when it fails, never a stack trace."""
    os.environ["PATH"] = f"{os.environ.get('PATH', '/usr/bin')}:{PART}/bin:{HOME}/.local/bin"  # a key binding may start us without them
    try:
        folders()
        return function(sys.argv[1:]) or 0
    except Problem as problem:
        print(problem, file=sys.stderr)
        return problem.code
    except KeyboardInterrupt:
        return 130
