"""jarvis-ask: answers one question, spoken or typed.

  jarvis-ask --text "QUESTION"      a typed question
  jarvis-ask --audio FILE.wav       a recording, which is deleted afterwards
  jarvis-ask --file FILE ...        ask about a document or picture (may be repeated)
  --quiet                           do not speak the answer

Everyday commands and sums are answered here. The rest goes to Claude.
"""
import concurrent.futures
import datetime
import fcntl
import html
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time

from . import BAD, CACHE, HOME, ICON, NAMES, OURS, QUIET, RUN, STATE, Problem, Unclear, brain, do, hear, language, osd, phrases, recording, run

LOG = os.path.join(STATE, "log.jsonl")
WAKE = re.compile(r"^(?:(?:hey|hi|hello|ok|okay)[\s,]+)?(?:jarvis|travis|jervis|jarves)[\s,.!?]+(?=\S)|^(?:hey|hi|hello|ok|okay)[\s,]+(?:jarvis|travis)\W*$", re.I)
NUMBER_WORDS = re.compile(r"\d|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|twelve|twenty|thirty|forty|fifty|hundred|thousand|half|quarter|dozen)\b", re.I)
# A part to be made or changed, so Claude gets the FreeCAD tools: "make a base plate", but not "make a list of the plates".
MAKE = r"(?:design|draw|model|make|build|create|cut|drill|add|change|move|round|export)"
PART = (r"(?:parts?|plates?|flanges?|brackets?|angles?|clips?|washers?|spacers?|shafts?|bushings?|gussets?|fillets?|chamfers?|holes?|slots?|bolts?|anchors?|"
        r"jigs?|fixtures?|templates?|moulds?|molds?|enclosures?|housings?|corners?|edges?)")
OTHER = r"(?:of|for|about|from|to|that|what|which|and|up|sure|between|list|table|summary|quote|quotation|estimate|invoice|note|report|schedule|order|price|job)"
DESIGN = re.compile(rf"{phrases.FIRST}{MAKE}(?:\s+(?!{OTHER}\b)\S+)*\s+{PART}\b|.*\b(?:freecad|free cad|step file|stl|3d print\w*|3d model|thicker|thinner)\b", re.I | re.S)
# He wants something read that others wrote. That never goes together with those tools.
READ = re.compile(r"https?:|www\.|\b(?:read|web|websites?|internet|online|google|search|look up|pages?|e-?mails?|letters?|pdfs?|documents?|messages?)\b", re.I)


class Stopped(Exception):
    """He pressed Stop, or asked something new."""


class Screen:
    """What he sees while he waits: one line at the bottom, then one message that turns into the answer.
    Drawn from a thread of its own, in order, so that nothing waits for the screen."""

    def __init__(self):
        self.queue = concurrent.futures.ThreadPoolExecutor(1)
        self.card = None

    def status(self, message, seconds=130, icon=ICON):
        self.queue.submit(lambda: recording() or osd(message, icon, seconds))  # while he speaks again, the line says "Listening…"

    def show(self, headline, text, seconds=15, buttons=(), glyph=ICON):
        self.queue.submit(self._show, headline, text, seconds, buttons, glyph)

    def _show(self, headline, text, seconds, buttons, glyph):
        argv = ["omarchy-notification-send", "-p", "-g", glyph, "-u", "normal", "-t", str(int(seconds * 1000)), *(["-r", self.card] if self.card else []),
                headline, text]
        for label, *words in buttons:
            argv += ["--action", label, *words]
        try:
            said = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10).stdout.strip()
            self.card = said if said.isdigit() else self.card
        except (OSError, subprocess.SubprocessError):
            pass  # no desktop to show it on; the answer is still spoken, printed and logged

    def close(self):
        self.queue.shutdown()


def options(argv):
    wanted = {"audio": None, "text": None, "file": [], "quiet": False}
    rest, argv = [], list(argv)
    while argv:
        word = argv.pop(0)
        if word == "--quiet":
            wanted["quiet"] = True
        elif word in ("--text", "--audio", "--file") and argv:
            if word == "--file":
                wanted["file"].append(argv.pop(0))
            else:
                wanted[word[2:]] = argv.pop(0)
        elif word.startswith("--"):
            raise Unclear(f"I do not know the option {word}, or something is missing after it. See jarvis-ask --help.")
        else:
            rest.append(word)
    lines = " ".join([wanted["text"] or "", *rest]).split("\n")
    wanted["file"] += [line[10:] for line in lines if line.startswith("The file: ")]  # how the right-click menu names them
    wanted["text"] = "\n".join(line for line in lines if not line.startswith("The file: ")).strip()
    if not (wanted["audio"] or wanted["text"] or wanted["file"]):
        raise Unclear("There is no question. See jarvis-ask --help.")
    return wanted


def only_one():
    """Only one request runs. A new one ends the one before it, as when he starts talking again."""
    if os.getpgrp() != os.getpid():
        os.setpgid(0, 0)  # our own group, so that Stop ends everything we started
    lock = open(os.path.join(RUN, "ask.lock"), "a+")
    for signals in (signal.SIGTERM, signal.SIGKILL, None):
        for wait in range(30):
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                lock.truncate(0)
                lock.write(str(os.getpid()))
                lock.flush()
                return lock
            except BlockingIOError:
                if signals and wait == 0:
                    lock.seek(0)
                    end_group(lock.read(), signals)
                time.sleep(0.1)
    raise Problem("The last question is still running and does not stop. Restart the computer if this happens again.")


def end_group(pid, signals=signal.SIGTERM):
    try:
        os.killpg(int(pid), signals)
    except (ValueError, ProcessLookupError, PermissionError):
        pass


def log(**entry):
    entry = {"t": datetime.datetime.now().isoformat(timespec="seconds"), **{k: v for k, v in entry.items() if v not in (None, "", [])}}
    with open(LOG, "a", encoding="utf-8") as file:
        file.write(json.dumps(entry, ensure_ascii=False) + "\n")


def last_quick_answer():
    """Something answered here a moment ago, which Claude has not seen: "and for 6000?" must still make sense."""
    try:
        with open(LOG, "rb") as file:
            file.seek(max(0, os.path.getsize(LOG) - 5000))
            last = json.loads(file.readlines()[-1])
        age = datetime.datetime.now() - datetime.datetime.fromisoformat(last["t"])
        if last["kind"] in ("fast", "sum") and age < datetime.timedelta(minutes=10):
            return f"Just before this he asked “{last['text']}” and was told “{last['reply'][:300]}”."
    except (OSError, ValueError, KeyError, IndexError):
        pass
    return ""


def lend(path):
    """A copy Claude may read, for a day. Office files become PDF, other pictures become JPEG."""
    source = os.path.abspath(os.path.expanduser(path))
    if os.path.isdir(source):
        raise Problem("That is a folder. Choose the files inside it.")
    if not os.path.isfile(source):
        raise Problem(f"{os.path.basename(path) or 'That file'} is not there.")
    for old in os.scandir(CACHE):
        if old.is_file() and old.stat().st_mtime < time.time() - 24 * 3600:
            os.unlink(old.path)
    kind = os.path.splitext(source)[1].lower()
    copy = os.path.join(CACHE, f"{time.time_ns()}{kind if kind.isascii() else ''}")
    shutil.copyfile(source, copy)
    os.chmod(copy, 0o600)
    if kind in (".pdf", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".txt", ".md", ".csv", ".json", ".log", ".eml", ".dxf"):
        return copy
    made = os.path.splitext(copy)[0] + (".pdf" if kind in OFFICE else ".jpg")
    if kind in OFFICE:
        profile = f"-env:UserInstallation=file://{CACHE}/office"  # works while his own LibreOffice is open
        run("soffice", profile, "--headless", "--convert-to", "pdf", "--outdir", CACHE, copy, timeout=90)
    elif kind in (".heic", ".heif", ".tif", ".tiff", ".bmp"):
        run("magick", copy + "[0]", "-auto-orient", "-resize", "2000x2000>", made, timeout=60)
    os.unlink(copy)
    if not os.path.exists(made):
        raise Problem(f"I cannot look inside {os.path.basename(source)}. I can read PDF, pictures, text, Word and Excel files.")
    return made


OFFICE = (".doc", ".docx", ".odt", ".rtf", ".xls", ".xlsx", ".ods", ".ppt", ".pptx", ".odp")


def situation(wanted, spoken):
    """What he would expect somebody sitting next to him to know."""
    window, facts = do.focused(), [f"It is {datetime.datetime.now():%A %d %B %Y, %I:%M %p}.", f"He {'said' if spoken else 'typed'} this."]
    if window.get("class"):
        facts.append(f"The window in front is {window['class']}, titled “{do.one_line(window.get('title', ''))[:80]}”.")
    try:
        with open(os.path.join(HOME, "Jobs/.current"), encoding="utf-8") as file:
            facts.append(f"His current job is “{do.one_line(file.read())[:80]}”.")
    except OSError:
        pass
    facts += [last_quick_answer(), *(f"He asks about the file “{do.one_line(os.path.basename(path))}”. Read it at {lend(path)}" for path in wanted["file"])]
    return "[" + " ".join(filter(None, facts)) + "]\n\n"


def two_parts(answer):
    """The line to say and the text to show."""
    answer = re.sub(r"\*\*|__|^#+ ", "", answer, flags=re.M)
    first, _, rest = answer.partition("\n")
    return first.strip(), f"{first.strip()}\n{rest.strip()}".strip()


def calculate(text):
    """What the calculator says to a sentence, or None when it is not a sum."""
    if not NUMBER_WORDS.search(text) or not shutil.which("eng"):
        return None
    done = run("eng", "--json", " " + text if text.startswith("-") else text, timeout=10)
    return json.loads(done.stdout) if done.returncode == 0 else None


def think(text, wanted, screen, spoken):
    """(what kind of answer, what to say, what to show)"""
    unsure = None
    action = None if wanted["file"] else phrases.match(text)
    if action == ("nothing",):
        return "fast", "", ""
    if action:
        try:
            done = do.perform(action)
            first = done.partition("\n")[0]
            return "fast", "" if "/" in first else first, done
        except Problem as problem:
            if not isinstance(problem, Unclear) and action[0] not in ("job-open", "drawing-open"):
                raise
            unsure = problem  # Claude can ask which one he means, or see that this was no name at all: "open the PDF for the Smith job"
    if not wanted["file"] and (done := calculate(text)):
        lines = [done["answer"], *(line for line in done.get("lines") or [] if line != done["answer"]), done.get("note")]
        return "sum", done.get("say") or done["answer"], "\n".join(filter(None, lines))
    screen.status("Thinking…")
    screen.show(f"“{short(text)}”", "One moment…", 130)
    part = False if wanted["file"] or READ.search(text) else bool(DESIGN.match(text)) or None
    try:
        say, show = two_parts(brain.ask(situation(wanted, spoken) + text, part, screen.status))
    except brain.NoAnswer as failure:
        raise unsure or failure  # without internet, "Did you mean Smith Street?" helps more
    return "claude", say, show


def page(question, answer):
    """A long answer on a page of its own: the message on the screen holds only a few lines."""
    path = os.path.join(RUN, "answer.html")
    with open(path, "w", encoding="utf-8") as file:
        file.write("<!doctype html><meta charset=utf-8><title>Jarvis</title><style>body{font:19px/1.6 sans-serif;max-width:44em;margin:2em auto;padding:0 1em;"
                   "color:#222;background:#fdfdfb}h1{font-size:1.1em;color:#666}p{white-space:pre-wrap}</style>"
                   f"<h1 dir=auto>{html.escape(question)}</h1><p dir=auto>{html.escape(answer)}</p>")
    return "file://" + path


class Voice:
    """Loaded while Claude thinks, so the answer is heard sooner."""

    def __init__(self):
        self.process = subprocess.Popen(["jarvis-say"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)

    def say(self, text):
        """Hand over the text and wait until it is heard. Says whether it was."""
        try:
            self.process.stdin.write(text)
            self.process.stdin.close()
        except OSError:
            return False
        return bool(self.process.stdout.readline())


def main(argv):
    if argv[:1] in ([], ["-h"], ["--help"]):
        print(__doc__)
        return 0 if argv else 2
    wanted, began, times = options(argv), time.monotonic(), {}
    text, heard, spoken, tongue = wanted["text"], "", bool(wanted["audio"]), "en"

    def lap(name, since):
        times[name] = round(time.monotonic() - since, 2)

    if spoken:
        length, sound = hear.seconds(wanted["audio"])
        if length < 0.5 or not sound:
            remove(wanted["audio"])
            osd(*(("Hold and speak",) if 0 < length < 0.5 else ("Microphone is silent", "󰍭")), seconds=3)
            return 1

    def stop(*_):
        raise Stopped
    signal.signal(signal.SIGTERM, stop)
    lock, screen, voice = only_one(), Screen(), None  # noqa: F841  the lock is held until we end
    kind = say = show = why = ""
    try:
        if not wanted["quiet"]:
            voice = Voice()
        if spoken:
            tongue = language()
            screen.status("Understanding…" if tongue == "en" else f"Understanding {NAMES[tongue]}…")
            heard, text = hear.transcribe(wanted["audio"], tongue)
            lap("hear", began)
            text = WAKE.sub("", text).strip()
            if not text:
                screen.status("I heard nothing", 2, "󰍭")
                log(kind="silence", secs=times)
                return 1
        question = text or "What is this? Give me the main points."
        since = time.monotonic()
        kind, say, show = think(question, wanted, screen, spoken)
        lap("think", since)
    except Stopped:
        screen.show("Stopped", short(text), 3)
        screen.status("")
        log(kind="stopped", text=text)
        return 130
    except Exception as problem:  # our own mistakes too: he must never be left waiting
        kind, show = "error", str(problem) if isinstance(problem, Problem) else "Something went wrong in Jarvis. Please try again."
        say, why = show.partition("\n")[0], getattr(problem, "why", "") if isinstance(problem, Problem) else repr(problem)
        question = text or "Your question"
    finally:
        if spoken:
            remove(wanted["audio"])

    try:
        screen.status("")
        if show:
            long = len(show) > 160 or show.count("\n") > 2
            screen.show(f"“{short(question)}”", show, min(40, 8 + len(show) / 15), glyph=BAD if kind == "error" else ICON, buttons=[
                *([("Read it all", "omarchy-launch-webapp", page(question, show))] if long else []), ("Copy", "wl-copy", "--", show)] if kind != "error" else [])
            print(show)
        else:
            screen.show("OK", "", 2)
        since = time.monotonic()
        if voice and say and voice.say(say):
            lap("speak", since)
        lap("total", began)
        log(kind=kind, text=question, heard=heard if heard != text else "", reply=show, why=why, language=tongue if tongue != "en" else "", typed=not spoken, secs=times)
        if voice:
            voice.process.wait()
        brain.finish()
    except Stopped:
        return 130
    finally:
        if voice and voice.process.poll() is None:
            end_group(voice.process.pid)
        screen.close()
    return 1 if kind == "error" else 0


def short(text, most=70):
    text = " ".join(text.split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def remove(path):
    try:
        os.unlink(path)
    except OSError:
        pass
