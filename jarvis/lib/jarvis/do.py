"""jarvis-do: the actions Jarvis may take on this computer, one function each.

Every action prints what really happened, or fails and says why. Nothing here uses sudo,
installs anything, changes settings files, sends a message or writes to the CRM.
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import time
import urllib.parse
import urllib.request

from . import HOME, NAMES, PART, QUIET, RUN, Problem, Unclear, ask_json, layouts, one_line, run, start

CRM = "http://127.0.0.1:8741/api/leads"  # read only
MOST = 12000                             # characters handed to the assistant at once
ACTIONS, HELP = {}, []


def action(usage, about):
    def add(function):
        ACTIONS[usage.split()[0]] = function
        HELP.append((usage, about))
        return function
    return add


def tool(what, *argv, timeout=60, most=MOST):
    """One of the desktop's own commands. Its first words of complaint become ours."""
    if not shutil.which(argv[0]):
        raise Problem(f"{what} is not installed on this computer yet.")
    done = run(*argv, timeout=timeout)
    if done.returncode:
        said = "\n".join(filter(None, [done.stderr, done.stdout])) or f"{what} did not work."
        raise (Unclear if done.returncode == 2 else Problem)(said[-MOST:])
    return done.stdout if len(done.stdout) <= most else done.stdout[:most] + "\n(There is more. This is the first part.)"


def need(words, what):
    """The words as one argument. A leading dash must not read as an option of the tool it goes to."""
    text = " ".join(words).strip()
    if not text:
        raise Unclear(f"Say {what}.")
    return " " + text if text.startswith("-") else text


def number(text, low, high, what):
    if not re.fullmatch(r"\d{1,5}%?", text or "", re.ASCII) or not low <= int(text.rstrip("%")) <= high:
        raise Unclear(f"{what} must be a whole number from {low} to {high}.")
    return int(text.rstrip("%"))


def on_off(words):
    if words[:1] not in (("on",), ("off",)):
        raise Unclear("Say on or off.")
    return words[0] == "on"


def soon(true, seconds=3):
    """Look until it is so. The desktop needs a moment for most things, and does not always do them."""
    late = time.monotonic() + seconds
    while not (done := true()) and time.monotonic() < late:
        time.sleep(0.2)
    return bool(done)


def settled(read, want, name):
    """Read a switch back until it shows what we asked for."""
    if not soon(lambda: read() == want):
        raise Problem(f"{name} did not turn {'on' if want else 'off'}.")
    return f"{name} is {'on' if want else 'off'}."


# ---- Engineering

@action('calc "<sum, conversion or lookup>"', 'every number, for example "12 ft 6 in x 3", "5000 psi in MPa", "area of a #5 bar"')
def calc(*words):
    return tool("The calculator", "eng", need(words, "what to work out"))


@action("job-list", "his jobs (project folders)")
def job_list():
    return tool("The jobs tool", "job", "list") or "There are no jobs yet."


@action("job-current", "the job he opened last")
def job_current():
    return tool("The jobs tool", "job", "current") or "No job is open."


def called(path):
    """The name of a job, from the folder that the jobs tool prints. A path is no use to read out."""
    return os.path.basename(path.strip().split("\n")[0])


def for_job(words):
    """job="..." among the words as an option for our other tools, and the words without it."""
    job = [w[4:] for w in words if w.startswith("job=")]
    return ["--job", job[0]] if job and job[0].strip() else [], [w for w in words if not w.startswith("job=")]


@action('job-open "<name>"', "open a job's folder and make it the current job")
def job_open(*words):
    return f"Opened the job {called(tool('The jobs tool', 'job', 'open', need(words, 'which job'))) or ' '.join(words)}."


@action('job-new "<name>"', "start a new job")
def job_new(*words):
    return f"Started the job {called(tool('The jobs tool', 'job', 'new', need(words, 'a name for the job'))) or ' '.join(words)}."


@action('note "<text>" ["<job>"]', "add a note to a job, the current one if none is named")
def note(text="", job=""):
    said = tool("The jobs tool", "job", "note", *(["--job", job] if job else []), need([text], "what to note")) or "Noted."
    return f"{said}\n“{text.strip()}”"  # so he sees when a word was heard wrong


@action('drawing-find "<words>"', "sheets that mention something")
def drawing_find(*words):
    return tool("The drawings tool", "drawings", "find", need(words, "what to look for")) or "No sheet mentions that."


@action("drawing-open <sheet>", "open a sheet on his screen, for example S-201")
def drawing_open(*words):
    sheet = need(words, "which sheet")
    return tool("The drawings tool", "drawings", "open", sheet) or f"Sheet {sheet} is open."


@action("drawing-text <sheet>", "the words on a sheet")
def drawing_text(*words):
    return tool("The drawings tool", "drawings", "text", need(words, "which sheet")) or "That sheet has no readable text. Use drawing-image."


@action("drawing-image <sheet>", "a picture of a sheet; Read the file it prints")
def drawing_image(*words):
    path = os.path.join(RUN, f"sheet-{int(time.time())}.png")
    said = tool("The drawings tool", "drawings", "image", need(words, "which sheet"), "-o", path)
    if not os.path.exists(path):
        raise Problem(f"The drawings tool made no picture. {said}")
    return path


@action("quotes", "his quotes and takeoffs")
def quotes():
    return tool("The quote tool", "qb", "jobs") or "There are no quotes yet."


@action('quote-show "<name>"', "one quote with its quantities and prices")
def quote_show(*words):
    want = need(words, "which quote").lower()
    known = {line.split()[0]: line for line in quotes().splitlines() if line.strip()}      # each line is its id, then its trade, state and name
    hits = [k for k in known if k == want] or [k for k in known if all(w in known[k].lower() for w in re.findall(r"\w+", want))]
    if len(hits) != 1:
        raise Unclear("\n".join([f"{'Several quotes match' if hits else 'No quote matches'} “{want}”. Quotes:", *(known[k] for k in hits or known)]))
    return tool("The quote tool", "qb", "quote", hits[0])


@action('site "<address or lat,lon>" [job="<name>"]', "public site data: flood zone, seismic, soil, rain, elevation, weather (takes up to a minute)")
def site(*words):
    job, words = for_job(words)
    found = json.loads(tool("The site check", "site", "--json", *job, need(words, "the address"), timeout=120, most=10 ** 6))
    lines = [f"Site check for {found['address'] or 'that point'}. The page: {found['pdf'] or found['html']}"]
    for part in found["sections"]:
        lines.append(f"{part['title']}: " + (f"not available, {part['problem']}." if part["problem"] else " ".join(filter(None, (part["source"], part["date"])))))
        for row in part["rows"]:
            row = row.items() if isinstance(row, dict) else [(row[0], row[1] if isinstance(row[1], str) else ", ".join(map(str, row[1])))]
            lines.append("  " + "; ".join(f"{name} {value}" for name, value in row))
        lines += [f"  Note: {part['note']}"] * bool(part["note"])
    return "\n".join(lines)[:MOST]


@action("cad-list", "ready-made parametric parts and details, with their dimensions")
def cad_list():
    return tool("The parts tool", "cad", "list", timeout=60)


@action('cad-make <template> name=value ... [job="<name>"]', "make one of those, without opening FreeCAD; with job= it goes to that job's Drawings")
def cad_make(template="", *values):
    if not re.fullmatch(r"[\w-]+", template) or not all(re.match(r"[\w-]+=.", v) for v in values):
        raise Unclear('Say it like this: cad-make <template> width="10 in" thickness="3/4 in". cad-list shows the templates.')
    job, values = for_job(values)
    return tool("The parts tool", "cad", "make", template, *values, *job, timeout=300)


@action("cad-open", "open FreeCAD; takes about twenty seconds to be ready")
def cad_open():
    return open_app("cad")


# ---- Files, apps and the web

DOCUMENTS = (".pdf .png .jpg .jpeg .webp .heic .heif .tif .tiff .bmp .gif .svg .txt .md .csv .doc .docx .odt .rtf .xls .xlsx .ods "
             ".ppt .pptx .odp .dwg .dxf .fcstd .step .stp .stl .igs .iges .kml .kmz .eml .msg .mp4 .mov .zip").split()
CLUTTER = re.compile(r"/(\.[^/]+|node_modules|__pycache__|venv|site-packages|target)(/|$)")


@action('find-file "<words from its name>"', "documents, newest first")
def find_file(*words):
    terms = need(words, "part of the file's name").split()
    found = set()
    if shutil.which("plocate"):
        found.update(run("plocate", "-0", "-i", "-l", "20000", "--", HOME + "/", *terms).stdout.split("\0"))
    folders = [f for f in (os.path.join(HOME, n) for n in ("Jobs", "Downloads", "Documents", "Desktop", "Designs", "Pictures")) if os.path.isdir(f)]
    if folders and shutil.which("fd"):  # the index is a day old, so look for the newest ones directly
        found.update(run("fd", "-0", "-a", "-i", "-F", *(f"--and={t}" for t in terms[1:]), "--", terms[0], *folders).stdout.split("\0"))
    rows = []
    for path in found:
        name = os.path.basename(path).lower()
        if name.endswith(tuple(DOCUMENTS)) and any(t.lower() in name for t in terms) and not CLUTTER.search(path[len(HOME):]):
            try:
                rows.append((os.stat(path).st_mtime, path))
            except OSError:
                pass  # deleted since the index was made
    if not rows:
        raise Problem(f"No document here has “{' '.join(terms)}” in its name.")
    rows.sort(reverse=True)
    return "\n".join([f"{len(rows)} found, newest first:" if len(rows) > 1 else "1 found:",
                      *(f"{path}  ({datetime.date.fromtimestamp(when):%d %b %Y})" for when, path in rows[:10])])


@action('open-file "<full path>"', "open a document on his screen")
def open_file(*words):
    path = os.path.realpath(os.path.expanduser(need(words, "which file")))
    if not path.startswith(HOME + "/") or CLUTTER.search(path[len(HOME):]) or not path.lower().endswith(tuple(DOCUMENTS)):
        raise Problem("I only open documents from his own folders.")
    if not os.path.isfile(path):
        raise Problem(f"{os.path.basename(path)} is not there.")
    if run("gio", "open", path).returncode:
        raise Problem(f"Nothing here can open {os.path.basename(path)}.")
    return f"Opened {os.path.basename(path)}."


@action("open <app>", "whatsapp, gmail, drive, meet, browser, crm, quotes, drawings, cad, teams, files, calculator")
def open_app(*words):
    name = need(words, "which app").lower()
    if name in ("files", "file manager", "my files", "folders"):
        start("uwsm-app", "--", "nautilus", "--new-window")
        return "Opening Files."
    if name in ("calculator", "the calculator"):
        start("hydro-ui", "calc")          # the one in the Home menu
        return "Opening the calculator."
    if "terminal" in name:
        raise Problem("I do not open a terminal. Super+Enter opens one.")
    tool("The app opener", "hydro", "open", name)
    return f"Opening {APPS.get(name, name)}."


def app_names():
    """Every name an app goes by, from the desktop's own list."""
    try:
        with open(os.path.join(os.path.dirname(PART), "apps.json")) as file:
            return {word.lower(): app["name"] for app in json.load(file)["apps"] for word in (app["id"], app["name"], *app["keywords"])}
    except (OSError, ValueError, KeyError):
        return {}


APPS = app_names()


@action("web <address>", "open a web page")
def web(url=""):
    url = url if re.match(r"https?://", url) else "https://" + url
    if not re.fullmatch(r"https?://[^\s/]+\.[^\s]+", url):
        raise Unclear("That is not a web address.")
    start("uwsm-app", "--", "chromium", url)
    return f"Opening {url}"


@action('search "<words>"', "search the web in his browser")
def search(*words):
    text = need(words, "what to search for")
    start("uwsm-app", "--", "chromium", "https://www.google.com/search?q=" + urllib.parse.quote_plus(text))
    return f"Searching the web for {text}."


# ---- Messages. Nothing here is ever sent: he presses Send or Enter himself.

def phones(text):
    """Telephone numbers in a piece of text, as WhatsApp wants them: digits with the country code."""
    found = []
    for piece in re.findall(r"\+?\(?\d[\d\s().-]{6,}\d", str(text)):
        digits = re.sub(r"\D", "", piece)
        digits = digits[2:] if digits.startswith("00") else "1" + digits if len(digits) == 10 and not piece.startswith("+") else digits
        if 8 <= len(digits) <= 15 and digits not in found:
            found.append(digits)
    return found


@action('whatsapp "<phone or name in the CRM>" ["<message>"]', "open a chat with the message typed in; he sends it")
def whatsapp(*words):
    message = words[1] if len(words) == 2 else ""
    who = one_line(words[0] if message else " ".join(words))
    if not who:
        return open_app("whatsapp")
    numbers, name = phones(who), ""
    if not numbers:
        rows = [(lead, phones(lead.get("phone"))) for lead in matching(crm(), who, ("company", "contact"), begins=True)]
        if not rows:
            raise Problem(f"Nobody called “{who}” is in the CRM. Give me the phone number, or open WhatsApp and pick the chat.")
        numbers = sorted({n for _, found in rows for n in found})
        if len(numbers) != 1 or not all(found for _, found in rows):  # somebody without a number may be the one he means
            raise Unclear("\n".join(["Ask him which one he means, then use that phone number:" if numbers else "Ask him for the phone number. The CRM has none:",
                                     *(f"- {brief(lead)}: {lead.get('phone') or 'no phone'}" for lead, _ in rows[:8])]))
        name = one_line(brief(rows[0][0]).replace(" | ", ", ")) + ", "
    url = "https://web.whatsapp.com/send?" + urllib.parse.urlencode({"phone": numbers[0], **({"text": message} if message else {})}, quote_via=urllib.parse.quote)
    start("omarchy-launch-webapp", url)
    typed = " The message is typed in; he presses Enter to send it." if message else ""
    return f"Opening the WhatsApp chat with {name}+{numbers[0]}.{typed} If WhatsApp asks, he clicks Use Here."


@action('email-draft "<to>" "<subject>" "<body>"', "open a Gmail message ready to check; he sends it")
def email_draft(to="", subject="", body=""):
    if to and not all(re.fullmatch(r"[^@\s,;<>\"]+@[^@\s,;<>\"]+\.[^@\s,;<>\"]+", a.strip()) for a in to.split(",")):
        raise Unclear("The first part must be an email address, or empty.")
    if not subject and not body:
        raise Unclear("Say what the email is about.")
    url = "https://mail.google.com/mail/?" + urllib.parse.urlencode({"view": "cm", "fs": 1, "to": to, "su": subject, "body": body}, quote_via=urllib.parse.quote)
    if len(url) > 8000:
        raise Problem("That email is too long to hand to Gmail. Make it shorter, or draft it in the chat and copy it.")
    start("omarchy-launch-webapp", url)
    return f"A Gmail draft{' to ' + to if to else ''} is opening. Nothing is sent until he presses Send."


TERMINAL = re.compile(r"foot|alacritty|kitty|ghostty|wezterm|konsole|xterm|rxvt|console|terminal|tmux|omarchy|^jarvis$|^st$", re.I)


def focused():
    return ask_json("hyprctl", "activewindow", "-j") or {}


@action('type "<text>"', "type into the window he is looking at, on one line; never into a terminal")
def type_text(*words):
    text, window = one_line(need(words, "what to type")), focused()  # a line break would press Enter
    if not window.get("class"):
        raise Problem("No window is selected, so there is nowhere to type.")
    try:
        with open(f"/proc/{int(window.get('pid', 0))}/comm") as file:
            program = file.read().strip()
    except (OSError, ValueError):
        program = ""
    if any(TERMINAL.search(name) for name in (window["class"], window.get("initialClass", ""), program)):
        raise Problem("The selected window is a terminal, and I do not type into those.")
    if run("wtype", "--", text).returncode:
        raise Problem("The typing did not work.")
    return f"Typed {len(text)} characters into {window['class']}. Nothing was sent."


@action("clipboard", "what he copied last")
def clipboard():
    kinds = run("wl-paste", "--list-types").stdout
    if "image/png" in kinds:
        path = os.path.join(RUN, "clipboard.png")
        with open(path, "wb") as file:
            subprocess.run(["wl-paste", "--type", "image/png"], **{**QUIET, "stdout": file}, timeout=10)
        return f"A picture. Read it at {path}"
    return run("wl-paste", "--no-newline").stdout[:4000] or "The clipboard is empty."


# ---- The CRM, read only

def crm():
    try:
        with urllib.request.urlopen(CRM, timeout=5) as reply:
            return json.load(reply)["leads"]
    except (OSError, ValueError, KeyError):
        raise Problem("The CRM is not answering.") from None


def matching(leads, words, fields, begins=False):
    """The leads with all these words in those fields. `begins`: only where a word begins with it, so that "Ali" is not found in "Quality"."""
    terms = [rf"(?<!\w){t}" for t in re.findall(r"\w+", words)] if begins else [re.escape(t) for t in words.split()]
    return [lead for lead in leads if terms and all(any(re.search(t, str(lead.get(f) or ""), re.I) for f in fields) for t in terms)]


def brief(lead):
    return " | ".join(str(lead[f]) for f in ("company", "contact") if lead.get(f)) or "?"


def row(lead, *fields):
    coming = f"next: {lead.get('nextAction') or '-'} {str(lead.get('nextDate') or '')[:10]}".strip()
    return " | ".join(["- " + str(lead.get("company") or "?"), *(str(lead[f]) for f in fields if lead.get(f)), coming])


@action("crm-followups", "leads whose next step is due today or overdue: who to call")
def crm_followups():
    today = datetime.date.today().isoformat()
    due = sorted((l for l in crm() if l.get("nextDate") and l["nextDate"][:10] <= today), key=lambda l: l["nextDate"])
    if not due:
        return "No follow-ups are due today."
    return "\n".join([f"{len(due)} follow-up{'s are' if len(due) > 1 else ' is'} due.", *(row(l, "contact", "phone", "city") for l in due[:15])])


@action('crm-search "<words>"', "leads by company, person, project, city or phone")
def crm_search(*words):
    hits = matching(crm(), need(words, "who or what to look for"), ("company", "contact", "project", "city", "state", "phone", "email"))
    if not hits:
        return "No lead matches that."
    return "\n".join([f"{len(hits)} lead{'s match' if len(hits) > 1 else ' matches'}.", *(row(l, "contact", "role", "project", "city", "state", "phone") for l in hits[:10])])


@action('crm-lead "<company or person>"', "one lead in full, with what was discussed and when")
def crm_lead(*words):
    want, leads = need(words, "which company"), crm()
    hits = next(filter(None, (matching(leads, want, (field,), begins) for begins in (True, False) for field in ("company", "contact"))), [])
    if not hits:
        return f"No lead matches “{want}”."
    lead, lines = hits[0], []
    if len(hits) > 1:
        lines.append(f"{len(hits)} leads match; this is the first. The others: " + "; ".join(l.get("company", "?") for l in hits[1:8]))
    lines += [f"{f}: {lead[f]}" for f in ("company contact role phone email project ptype products city state stage status bidDate value "
                                          "source nextAction nextDate updatedAt").split() if lead.get(f) not in (None, "", [])]
    history = sorted(lead.get("log") or [], key=lambda e: e.get("d", ""), reverse=True)[:8]
    return "\n".join(lines + ["history, latest first:"] * bool(history) + [f"  {e.get('d', '')}: {str(e.get('t', ''))[:400]}" for e in history])


@action("crm-recent [how many]", "the leads updated most recently")
def crm_recent(count="10"):
    many = number(count, 1, 50, "How many")
    return "\n".join(f"{str(l.get('updatedAt') or '')[:10]} {row(l, 'contact', 'city', 'state')}" for l in sorted(crm(), key=lambda l: l.get("updatedAt") or "", reverse=True)[:many])


@action("crm-state <two letters>", "leads that cover a state")
def crm_state(state=""):
    if not re.fullmatch(r"[A-Za-z]{2}", state):
        raise Unclear("Say the state in two letters, like TN.")
    hits = [l for l in crm() if state.upper() in re.findall(r"\w+", str(l.get("state") or "").upper())]
    return "\n".join([f"{len(hits)} leads cover {state.upper()}.", *(row(l, "contact", "city", "phone") for l in sorted(hits, key=lambda l: l.get("company") or ""))])


@action("crm-list", "every lead, one line each")
def crm_list():
    return "\n".join(row(l, "contact", "city", "state", "ptype", "stage") for l in sorted(crm(), key=lambda l: (l.get("state") or "", l.get("company") or "")))


# ---- The computer

@action("screenshot", "a picture of his screen; Read the file it prints")
def screenshot():
    for old in os.listdir(RUN):
        if re.match(r"(screenshot|sheet)-\d+\.png$", old) and os.stat(os.path.join(RUN, old)).st_mtime < time.time() - 3600:
            os.unlink(os.path.join(RUN, old))
    screen = next((m["name"] for m in ask_json("hyprctl", "monitors", "-j") or [] if m.get("focused")), None)
    path = os.path.join(RUN, f"screenshot-{int(time.time())}.png")
    if run("grim", *(["-o", screen] if screen else []), path).returncode or not os.path.exists(path):
        raise Problem("The screenshot did not work.")
    return path


@action("save-screenshot", "save a picture of the whole screen in his Pictures folder")
def save_screenshot():
    folder = os.path.join(HOME, "Pictures/Screenshots")
    os.makedirs(folder, exist_ok=True)
    before = set(os.listdir(folder))
    failed = run("omarchy-capture-screenshot", "fullscreen", "save", env={**os.environ, "OMASNAP_SCREENSHOT_DIR": folder}).returncode
    if failed or not soon(lambda: set(os.listdir(folder)) - before, 1):  # it also ends well when it only closes a screenshot he had begun
        raise Problem("The screenshot did not work. Please try again.")
    return "The screenshot is saved in Pictures, under Screenshots."


@action("window", "which window he is looking at")
def window():
    seen = focused()
    return f"{seen['class']}: {one_line(seen.get('title', ''))}" if seen.get("class") else "No window is selected."


def dispatch(lua):
    if run("hyprctl", "dispatch", lua).stdout != "ok":
        raise Problem("The desktop did not do that.")


@action("close-window", "close the window he is looking at")
def close_window():
    seen = focused()
    if not seen.get("class"):
        raise Problem("No window is selected.")
    dispatch("hl.dsp.window.close()")
    gone = lambda: (windows := ask_json("hyprctl", "clients", "-j")) is not None and all(w["address"] != seen["address"] for w in windows)
    if not soon(gone):
        raise Problem("The window is still open. It may be asking you to save.")
    return "Closed."


@action("workspace <1-20>", "go to a numbered screen")
def workspace(which=""):
    n = number(which, 1, 20, "The screen")
    dispatch(f"hl.dsp.focus({{ workspace = {n} }})")
    return f"On screen {n}."


def volume_now():
    sink = run("omarchy-audio-output-sink").stdout or "@DEFAULT_SINK@"
    level = re.search(r"(\d+)%", run("pactl", "get-sink-volume", sink, env={**os.environ, "LC_ALL": "C"}).stdout)
    muted = run("pactl", "get-sink-mute", sink, env={**os.environ, "LC_ALL": "C"}).stdout.endswith("yes")
    if not level:
        raise Problem("The sound is not answering.")
    return sink, int(level[1]), muted


@action("volume [up|down|mute|unmute|0-100|+N|-N]", "sound; without a word it says how loud it is")
def volume(change=""):
    sink = volume_now()[0]
    step = {"up": "+10", "down": "-10"}.get(change, change)
    if change in ("mute", "unmute"):
        run("pactl", "set-sink-mute", sink, str(int(change == "mute")))
    elif re.fullmatch(r"[+-]\d{1,2}", step, re.ASCII):
        run("omarchy-audio-output-volume", step)
    elif change:
        level = number(change, 0, 100, "The volume")
        run("pactl", "set-sink-mute", sink, "0")
        run("pactl", "set-sink-volume", sink, f"{level}%")
    _, level, muted = volume_now()
    if change in ("mute", "unmute") and muted != (change == "mute"):
        raise Problem("The sound did not change.")
    return "The sound is off." if muted else f"The volume is {level} percent."


@action("brightness [up|down|5-100|+N|-N]", "the screen; without a word it says how bright it is")
def brightness(change=""):
    def level():
        if not re.fullmatch(r"\d+", said := run("omarchy-brightness-display").stdout):
            raise Problem("This screen's brightness cannot be changed from here.")
        return int(said)
    step = {"up": "+10", "down": "-10"}.get(change, change)
    want = level() + int(step) if re.fullmatch(r"[+-]\d{1,2}", step, re.ASCII) else number(change, 0, 100, "The brightness") if change else None
    if want is not None:
        run("omarchy-brightness-display", f"{min(100, max(5, want))}%")  # never so dark that he cannot see how to undo it
    return f"The brightness is {level()} percent."


@action("keyboard [en|ar|ur]", "typing language, which is also the language Jarvis listens for")
def keyboard(want=""):
    known, now = layouts()
    want = {"english": "en", "arabic": "ar", "urdu": "ur"}.get(want.lower(), want.lower())
    if want:
        if want not in known:
            raise Unclear(f"The keyboard has {', '.join(NAMES[k] for k in dict.fromkeys(known))}.")
        run("hyprctl", "switchxkblayout", "all", str(known.index(want)))
        known, now = layouts()
        if known[now] != want:
            raise Problem(f"The keyboard did not change to {NAMES[want]}.")
    return f"The keyboard and Jarvis's ears are set to {NAMES[known[now]]}."


@action("nightlight <on|off>", "warm screen colours")
def nightlight(*words):
    want = on_off(words)
    read = lambda: (ask_json("omarchy-toggle-nightlight", "--status") or {}).get("enabled")
    if read() != want:
        run("omarchy-toggle-nightlight")
    return settled(read, want, "Night light")


@action("dnd <on|off>", "hold back notifications")
def dnd(*words):
    want = on_off(words)
    run("omarchy-shell", "notifications", "setDnd", words[0])
    run("omarchy-shell", "-q", "omarchy.indicators", "refresh")
    return settled(lambda: run("omarchy-shell", "notifications", "isDnd").stdout == "on", want, "Do not disturb")


def moment(text):
    """When that is: 20 (minutes from now), 1:30pm, 4 pm, 16:30 or 2026-01-31 16:30."""
    now, then = datetime.datetime.now(), None
    if re.fullmatch(r"\d{1,5}", text, re.ASCII):
        then = now + datetime.timedelta(minutes=int(text))
    elif re.fullmatch(r"\d{4}-\d\d-\d\d[ T]\d\d:\d\d", text, re.ASCII):
        try:
            then = datetime.datetime.fromisoformat(text)
        except ValueError:
            raise Unclear("There is no such day or time.") from None
    if then:
        if not datetime.timedelta(minutes=1) <= then - now <= datetime.timedelta(days=7):
            raise Unclear("A reminder can be from a minute to a week away.")
        return then
    at = re.fullmatch(r"(\d{1,2})(?::(\d\d))?\s*(?:([ap])\.?m\.?)?", text.strip().lower(), re.ASCII)
    if not at or not (at[2] or at[3]) or int(at[1]) > (12 if at[3] else 23) or int(at[2] or 0) > 59:
        raise Unclear("Say the time as minutes from now, or like 4:30pm or 2026-01-31 16:30.")
    hour = int(at[1])
    # "4:30" alone means the next half past four, morning or afternoon.
    hours = [hour % 12 + 12 * (at[3] == "p")] if at[3] else [hour % 12, hour % 12 + 12] if 1 <= hour <= 12 else [hour]
    times = [now.replace(hour=h, minute=int(at[2] or 0), second=0, microsecond=0) for h in hours]
    return min(t if t > now else t + datetime.timedelta(days=1) for t in times)


def clock(then):
    return f"{then:%-I:%M %p}" + ("" if then.date() == datetime.date.today() else f" on {then:%A}")


REMIND = """omarchy-notification-send -g 󰢌 Reminder "$1"; rm -f "$2"; omarchy-shell -q omarchy.indicators refresh"""


@action('reminder "<20, 4:30pm or 2026-01-31 16:30>" "<text>"', "a message on the screen after so many minutes or at that time, at most a week away; lost if the computer is switched off before")
def reminder(when="", *words):
    if words and re.fullmatch(r"[ap]\.?m\.?", words[0], re.I):
        when, words = when + words[0], words[1:]
    then, text, now = moment(when), need([one_line(" ".join(words)) or "Time is up"], "what to remind him of"), time.time()
    # omarchy-reminder counts minutes, and the count stands still while the computer sleeps. So this sets a timer by the clock,
    # with Omarchy's own names, for its bar and for "reminders".
    name = f"omarchy-reminder-{max(1, round((then.timestamp() - now) / 60))}m-{int(now)}"
    file = os.path.join(os.path.dirname(RUN), "omarchy-reminders", name + ".message")
    os.makedirs(os.path.dirname(file), exist_ok=True)
    with open(file, "w", encoding="utf-8") as message:
        message.write(text)
    if run("systemd-run", "--user", "--quiet", "--collect", f"--unit={name}", f"--on-calendar=@{int(then.timestamp())}", "--timer-property=AccuracySec=1s",
           "--expand-environment=no", "bash", "-c", REMIND, "bash", text, file).returncode:
        os.unlink(file)
        raise Problem("The reminder was not set.")
    run("omarchy-shell", "-q", "omarchy.indicators", "refresh")
    return f"I will remind you at {clock(then)}: {text.strip()}"


@action("reminders", "the reminders that are set")
def reminders():
    data = ask_json("omarchy-reminder", "show", "--json")
    if data is None:
        raise Problem("The reminders cannot be read.")
    rows = [f"- {clock(datetime.datetime.fromtimestamp(r['at']))}: {r['label']}" for r in data["reminders"]]
    return "\n".join([f"{len(rows)} reminder{'s' if len(rows) > 1 else ''} set.", *rows]) if rows else "No reminders are set."


@action("time", "the date and time")
def the_time():
    return f"It is {datetime.datetime.now():%-I:%M %p on %A, %B %-d, %Y}."


@action("battery", "how full it is")
def battery():
    for name in sorted(os.listdir("/sys/class/power_supply")):
        try:
            read = lambda what: open(f"/sys/class/power_supply/{name}/{what}").read().strip()
            if read("type") == "Battery" and read("capacity"):
                plugged = {"Charging": " and charging", "Discharging": ", running down", "Full": ", plugged in", "Not charging": ", plugged in"}
                return f"The battery is at {read('capacity')} percent{plugged.get(read('status'), '')}."
        except OSError:
            pass
    return "This computer has no battery."


@action("weather", "the weather here")
def weather():
    try:
        with urllib.request.urlopen("https://wttr.in/?format=%l:+%t,+%C,+wind+%w,+humidity+%h&u", timeout=6) as reply:
            return one_line(reply.read(300).decode())
    except (OSError, ValueError):
        raise Problem("The weather service is not answering.") from None


@action("health", "is this computer OK")
def health():
    return tool("The health check", "hydro", "check", timeout=60)


@action("keys", "every key on this desktop and what it does")
def keys():
    return tool("The key list", "hydro", "keys")


@action("show-keys", "show the list of keys on his screen")
def show_keys():
    start("omarchy-menu-keybindings")
    return "Here are the keys."


@action("examples", "what he can ask for")
def examples():
    return """Hold the key, say it, let go. For example:
"Open WhatsApp" or "Open the Smith Street job"
"What is 5,000 psi in MPa?" or "Add 12 feet 6 and 3 feet 9 and a half"
"Show me sheet S-201" or "Where do the drawings mention epoxy?"
"Who do I need to call today?"
"Make a note that the soffit is spalled at grid B4"
"Remind me in 20 minutes to check the primer"
"Make a base plate, 10 inches square, with four three-quarter inch holes"
"Write to Sam that I will send the numbers on Thursday"
"What does this say?" (I look at your screen)"""


@action('say "<text>"', "speak aloud at the computer")
def say(*words):
    start("jarvis-say", need(words, "what to speak"))
    return "Speaking."


@action('notify "<text>"', "show a message on the screen")
def notify(*words):
    if run("omarchy-notification-send", "-g", "󰭻", "-u", "normal", "Jarvis", need(words, "what to show")).returncode:
        raise Problem("The message could not be shown.")
    return "Shown."


@action("lock", "lock the screen")
def lock():
    run("omarchy-system-lock")  # says nothing about whether it worked
    if not soon(lambda: (ask_json("omarchy-shell", "lock", "status") or {}).get("secure"), 5):
        raise Problem("The screen did not lock.")
    return "Locked."


@action("system-menu", "log out, restart, shut down: opens the menu and he picks")
def system_menu():
    if run("omarchy-menu", "summon", "system").stdout != "ok":
        raise Problem("The menu did not open.")
    return "Here is the menu. Pick what you want."


def usage():
    width = 46
    return "\n".join(["jarvis-do <action> ...", *(f"  {u:<{width}} {about}" for u, about in HELP)])


def perform(argv):
    """Run one action and return its answer. Raises Problem when it did not work."""
    if not argv or argv[0] in ("help", "--help", "-h"):
        return usage()
    if argv[0] not in ACTIONS:
        raise Unclear(f"There is no action called {argv[0]}. jarvis-do help lists them.")
    try:
        return ACTIONS[argv[0]](*argv[1:])
    except TypeError as error:
        if "positional argument" not in str(error):
            raise
        raise Unclear("Say it like this: jarvis-do " + next(u for u, _ in HELP if u.split()[0] == argv[0])) from None


def main(argv):
    print(perform(argv))
