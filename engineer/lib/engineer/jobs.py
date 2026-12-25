"""job: one folder per job under ~/Jobs, with the same places inside every one."""
import errno
import json
import os
import re
import sys
import time
import unicodedata

HELP = """job: one folder per job in ~/Jobs, with Drawings, Photos, Quotes, Calcs, Letters and Notes.md

  job list                      every job, the latest first
  job new "Smith Street garage" make the folders and make it the current job
  job open [NAME]               show its folder, and make it the current job
  job path [NAME]               print its folder
  job current                   print the name of the current job
  job note TEXT [--job NAME]    add a line to Notes.md, with the date and time
  job add FILE... [--job NAME] [--to Drawings]
                                copy files in. Photos go to a folder for the day they were taken,
                                a document with "quote" in its name to Quotes, a site check to Calcs.
                                Originals are never moved, and nothing in the job is ever replaced.

Part of a name is enough, such as: job open smith. Without a name, the current job is used.
--json works with list, path and current.
Exit: 0 done, 1 could not (it says why), 2 not understood or more than one job matches."""

FOLDERS = ("Drawings", "Photos", "Quotes", "Calcs", "Letters")
PHOTOS = {"jpg", "jpeg", "heic", "heif", "png", "webp", "mp4", "mov"}
PLACES = {**dict.fromkeys(("pdf", "dwg", "dxf", "dwf", "dgn", "fcstd", "step", "stp", "ifc", "rvt", "skp"), "Drawings"), **dict.fromkeys(PHOTOS, "Photos"),
          **dict.fromkeys(("xlsx", "xls", "xlsm", "ods", "csv"), "Calcs"), **dict.fromkeys(("docx", "doc", "odt", "rtf", "eml", "msg"), "Letters")}


class Problem(Exception):
    """Something to tell the person, in one sentence. code: the exit code."""

    def __init__(self, text, code=1):
        super().__init__(text)
        self.code = code


def trouble(error):
    """An OSError in plain words."""
    return "the disk is full. Delete something and try again" if error.errno in (errno.ENOSPC, errno.EDQUOT) else error.strerror or str(error)


def root():
    return os.path.join(os.path.expanduser("~"), "Jobs")


# ---- Names

def safe_name(text):
    """A folder name any computer accepts. Urdu, accents and spaces stay; slashes, control and direction marks go."""
    text = unicodedata.normalize("NFC", text)
    text = "".join(c for c in text if c in "\u200c\u200d" or c.isspace() or unicodedata.category(c)[0] != "C")
    text = re.sub(r"\s+", " ", re.sub(r'[/\\:*?"<>|]+', "-", text)).strip(" .-~")
    while len(text) > 100 or len(text.encode()) > 200:
        text = text[:-1].rstrip(" .-")
    if not text:
        raise Problem("Please give the job a name, like Smith Street garage.", 2)
    return text


# Arabic and Urdu keyboards type the same letter, or the same number, as different characters: yeh, kaf, heh and the digits.
SAME = str.maketrans({"\u064a": "\u06cc", "\u0649": "\u06cc", "\u0643": "\u06a9", "\u0647": "\u06c1", "\u06be": "\u06c1", **{chr(base + n): str(n) for base in (0x0660, 0x06F0) for n in range(10)}})


def words(text):
    """What counts when comparing names: letters and digits, without case or accents, whichever keyboard typed them."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", text).casefold() if not unicodedata.combining(c))
    return re.findall(r"[^\W_]+", plain.translate(SAME))


def names():
    try:
        with os.scandir(root()) as entries:
            return [e.name for e in entries if not e.name.startswith(".") and e.is_dir()]
    except FileNotFoundError:
        return []
    except OSError as error:
        raise Problem(f"I cannot read the Jobs folder: {error.strerror}.") from None


def find(text):
    """The one job meant by a name or part of a name."""
    jobs = names()
    if text in jobs:
        return text
    asked = words(text)
    if asked:
        known = {job: words(job) for job in jobs}
        for wanted in (asked, [w for w in asked if w not in ("the", "a", "job", "project", "folder")]):
            joined = "".join(wanted)
            for fits in (lambda k: "".join(k) == joined, lambda k: "".join(k).startswith(joined), lambda k: all(w in "".join(k) for w in wanted)):
                matches = [job for job in jobs if joined and fits(known[job])]
                if len(matches) == 1:
                    return matches[0]
                if matches:
                    raise Problem(f"More than one job fits “{text.strip()}”: {', '.join(sorted(matches))}. Please say more of the name.", 2)
    import difflib
    spellings = {piece: job for job in jobs for piece in (*words(job), " ".join(words(job)))}
    near = difflib.get_close_matches(" ".join(asked), spellings, 1, 0.7)
    hint = f" Did you mean {spellings[near[0]]}?" if near else f" The jobs are: {', '.join(sorted(jobs))}." if 0 < len(jobs) <= 6 else ""
    raise Problem(f"There is no job called “{text.strip()}”.{hint}")


def current():
    try:
        with open(os.path.join(root(), ".current"), encoding="utf-8") as f:
            name = f.read().strip()
    except (OSError, UnicodeDecodeError):
        name = ""
    if not name:
        raise Problem("No job is open yet. Open one first, or start a new one.")
    if name not in names():
        raise Problem(f"The last job, {name}, is no longer in the Jobs folder. Open another one.")
    return name


def make_current(name):
    draft = os.path.join(root(), f".current.{os.getpid()}")
    with open(draft, "w", encoding="utf-8") as f:
        f.write(name + "\n")
    os.replace(draft, os.path.join(root(), ".current"))


def chosen(name):
    """The job named, or the current one."""
    return find(name) if name and name.strip() else current()


def place(name):
    return os.path.join(root(), name)


# ---- Commands

def listing():
    try:
        now = current()
    except Problem:
        now = None

    def changed(name):
        times = [os.stat(place(name)).st_mtime]
        with os.scandir(place(name)) as entries:
            times += [e.stat().st_mtime for e in entries if not e.is_symlink()]
        return max(times)

    found = []
    for name in names():
        try:
            when = changed(name)
        except OSError:
            when = 0
        found.append((when, name))
    return [{"name": name, "path": place(name), "current": name == now, "changed": time.strftime("%Y-%m-%d %H:%M", time.localtime(when))}
            for when, name in sorted(found, reverse=True)]


def new(text):
    name = safe_name(text)
    same = [job for job in names() if words(job) == words(name) and (words(name) or job == name)]
    if same:
        raise Problem(f"There is already a job called {same[0]}. Open that one, or choose another name.")
    os.makedirs(root(), exist_ok=True)
    os.mkdir(place(name))
    try:
        for folder in FOLDERS:
            os.mkdir(os.path.join(place(name), folder))
        with open(os.path.join(place(name), "Notes.md"), "x", encoding="utf-8") as f:
            f.write(f"# {name}\n\nStarted {time.strftime('%Y-%m-%d')}.\n\n")
        make_current(name)
    except OSError:
        import shutil
        shutil.rmtree(place(name), ignore_errors=True)      # half a job is in the way of the next try
        raise
    return name


def show(path):
    """Open the folder in Files."""
    import subprocess
    quiet = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    for command in ("gio", "open"), ("xdg-open",):
        try:
            if subprocess.run([*command, path], start_new_session=True, timeout=20, **quiet).returncode == 0:
                return True
        except (OSError, subprocess.TimeoutExpired):
            pass
    return False


def note(text, name):
    text = "\n".join(line.rstrip() for line in text.strip().splitlines())
    if not text:
        raise Problem("What should the note say?", 2)
    path = os.path.join(place(name), "Notes.md")
    line = f"- {time.strftime('%Y-%m-%d %-I:%M %p')}: " + text.replace("\n", "\n  ") + "\n"
    with open(path, "a+b") as f:
        if f.tell():
            f.seek(-1, os.SEEK_END)
            line = line if f.read(1) == b"\n" else "\n" + line
        else:
            line = f"# {name}\n\n{line}"
        f.write(line.encode())


# ---- Files

def date_in_photo(path):
    """The day in the photo's own data (Exif), as in JPEG and iPhone HEIC files."""
    import mmap
    import struct
    try:
        with open(path, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
            start = min((i + 6 for i in (data.find(b"Exif\0\0II*\0"), data.find(b"Exif\0\0MM\0*")) if i >= 0), default=None)
            if start is None:
                return None
            order = "<" if data[start:start + 2] == b"II" else ">"

            def entries(at):
                for n in range(struct.unpack_from(order + "H", data, start + at)[0]):
                    tag, _, length, value = struct.unpack_from(order + "HHII", data, start + at + 2 + 12 * n)
                    yield tag, length, value

            first = {tag: value for tag, _, value in entries(struct.unpack_from(order + "I", data, start + 4)[0])}
            inner = {tag: value for tag, _, value in entries(first[0x8769])} if 0x8769 in first else {}
            for at in (inner.get(0x9003), inner.get(0x9004), first.get(0x0132)):      # taken, digitised, changed
                if at and (found := re.match(rb"(\d{4}):(\d\d):(\d\d)", data[start + at:start + at + 10])):
                    return tuple(map(int, found.groups()))
    except (OSError, ValueError, struct.error):
        pass
    return None


def day_taken(path):
    """2026-12-25, from the photo itself, else from its name, else from the file's date."""
    named = re.search(r"(?<!\d)(20\d\d)[-_.]?([01]\d)[-_.]?([0-3]\d)(?!\d)", os.path.basename(path))
    video = os.path.splitext(path)[1].lower() in (".mp4", ".mov")       # has no Exif, and looking for it reads all of it
    for found in (not video and date_in_photo(path), named and tuple(map(int, named.groups()))):
        if found and 1990 <= found[0] <= time.localtime().tm_year + 1:
            try:
                time.strptime("%d-%d-%d" % found, "%Y-%m-%d")
                return "%04d-%02d-%02d" % found
            except ValueError:
                pass
    return time.strftime("%Y-%m-%d", time.localtime(os.stat(path).st_mtime))


def copy_in(source, folder):
    """Copy a file into a folder without ever replacing one. True if it was copied, False if the same file is there."""
    import filecmp
    import shutil
    os.makedirs(folder, exist_ok=True)
    stem, ending = os.path.splitext(os.path.basename(source))
    # A browser or phone calls a second copy "IMG_1 (1).jpg". Those are the same photo, not two.
    plain = lambda name: re.sub(r" ?\(\d+\)$", "", os.path.splitext(name)[0]) + os.path.splitext(name)[1].lower()
    with os.scandir(folder) as entries:
        if any(plain(e.name) == plain(stem + ending) and e.is_file() and filecmp.cmp(source, e.path, shallow=False) for e in entries):
            return False
    number, target = 1, os.path.join(folder, stem + ending)
    while True:
        try:
            out = open(target, "xb")
            break
        except FileExistsError:             # another file with this name
            number += 1
            target = os.path.join(folder, f"{stem} ({number}){ending}")
    try:
        with out, open(source, "rb") as given:
            shutil.copyfileobj(given, out, 1 << 20)
        times = os.stat(source)
        os.utime(target, ns=(times.st_atime_ns, times.st_mtime_ns))
    except BaseException:
        os.unlink(target)
        raise
    return True


def folder_for(source):
    """Where a file belongs: by what its name says it is, else by its kind. "" is the job's own folder."""
    stem, ending = os.path.splitext(os.path.basename(source))
    folder = PLACES.get(ending[1:].lower(), "")
    if folder in ("Drawings", "Calcs", "Letters"):
        named = words(stem)
        if {"quote", "quotes", "quotation"} & set(named):
            return "Quotes"
        if named[:2] == ["site", "check"]:      # the name that the site command gives its page
            return "Calcs"
    return os.path.join(folder, day_taken(source)) if folder == "Photos" else folder


def files_in(path):
    """The file itself, or every file in a folder. Hidden files and the Jobs folder are left out."""
    if not os.path.isdir(path):
        return [path]
    jobs, found = os.path.realpath(root()), []
    for folder, inner, files in os.walk(path):
        inner[:] = sorted(d for d in inner if not d.startswith(".") and os.path.realpath(os.path.join(folder, d)) != jobs)
        found += [os.path.join(folder, f) for f in sorted(files) if not f.startswith(".") and os.path.isfile(os.path.join(folder, f))]
    return found


def add(paths, name, to=None):
    job = place(name)
    if to:
        with os.scandir(job) as entries:
            folders = {*FOLDERS, *(e.name for e in entries if e.is_dir() and not e.name.startswith("."))}
        matches = [f for f in folders if words(f) == words(to)] or [f for f in folders if words(to) and "".join(words(f)).startswith("".join(words(to)))]
        if len(matches) != 1:
            raise Problem(f"There is no place called “{to}” in {name}. Choose one of: {', '.join(sorted(folders))}.", 2)
        to = matches[0]
    missing = [p for p in paths if not (os.path.isfile(p) or os.path.isdir(p))]
    if missing:
        raise Problem(f"I cannot find {missing[0]}" + (f" and {len(missing) - 1} more" if missing[1:] else "") + ". Nothing was added.")
    added, there, inside = {}, 0, os.path.realpath(job) + os.sep
    for source in [f for p in paths for f in files_in(p)]:
        if os.path.realpath(source).startswith(inside):
            there += 1
            continue
        try:
            photo = os.path.splitext(source)[1][1:].lower() in PHOTOS
            folder = folder_for(source) if not to or (to == "Photos" and photo) else to
            if copy_in(source, os.path.join(job, folder)):
                added[folder] = added.get(folder, 0) + 1
            else:
                there += 1
        except OSError as error:
            done = sum(added.values())
            raise Problem(f"{os.path.basename(source)} was not copied: {trouble(error)}. {done or 'No'} file{'s were' if done != 1 else ' was'} added before that.") from None
    return added, there


def files(count):
    return f"{count} file{'' if count == 1 else 's'}"


# ---- The command

def options(argv, flags=("json", "help"), valued=("job", "to")):
    """Split the options we know from the words. Everything after -- is words."""
    known, rest, argv = {}, [], list(argv)
    while argv:
        word = argv.pop(0)
        name, equals, value = word[2:].partition("=") if word.startswith("--") else ("help" if word == "-h" else None, "", "")
        if word == "--":
            return known, rest + argv
        if name in flags and not equals:
            known[name] = True
        elif name in valued:
            if not equals and not argv:
                raise Problem(f"--{name} needs a value after it.", 2)
            known[name] = value if equals else argv.pop(0)
        else:
            rest.append(word)
    return known, rest


def run(argv):
    known, rest = options(argv)
    if "help" in known or rest[:1] == ["help"]:
        print(HELP)
        return
    if not rest:
        raise Problem("Say what to do: list, new, open, path, current, note or add. See: job --help", 2)
    command, *rest = rest
    text = " ".join(rest).strip()
    if command == "list" and not rest:
        jobs = listing()
        if "json" in known:
            print(json.dumps(jobs, ensure_ascii=False))
        elif jobs:
            print("\n".join(f"{'>' if j['current'] else ' '} {j['name']}" for j in jobs))
        else:
            print("There are no jobs yet.", file=sys.stderr)
    elif command == "new":
        name = new(text)
        print(place(name))
        if name != text:
            print(f"The folder is called {name}.", file=sys.stderr)
    elif command == "open":
        name = chosen(text or known.get("job"))
        make_current(name)
        print(place(name))
        if not show(place(name)):
            raise Problem(f"{name} is now the current job, but I could not open its folder in Files.")
    elif command in ("path", "current") and not (command == "current" and rest):
        name = chosen(text or known.get("job"))
        print(json.dumps({"name": name, "path": place(name)}, ensure_ascii=False) if "json" in known else name if command == "current" else place(name))
    elif command == "note":
        name = chosen(known.get("job"))
        note(sys.stdin.read() if text == "-" else text, name)
        print(f"Noted in {name}.")
    elif command == "add":
        if not rest:
            raise Problem("Which files? Type: job add FILE... [--job NAME] [--to Drawings]", 2)
        name = chosen(known.get("job"))
        added, there = add(rest, name, known.get("to"))
        where = ", ".join(f"{files(n)} in {folder or 'the job folder'}" for folder, n in sorted(added.items()))
        print(f"Added to {name}: {where}." if added else f"Nothing new to add to {name}.")
        if there:
            print(f"{files(there)} {'was' if there == 1 else 'were'} already there.")
    else:
        raise Problem(f"I do not know “{' '.join([command, *rest])}”. Say list, new, open, path, current, note or add.", 2)


def main(argv):
    try:
        run(argv)
        return 0
    except Problem as problem:
        print(problem, file=sys.stderr)
        return problem.code
    except OSError as error:
        print(f"That did not work: {trouble(error)}{f' ({error.filename})' if error.filename else ''}.", file=sys.stderr)
        return 1
