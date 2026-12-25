"""job, run as a person would run it, in a home folder of its own."""
import errno
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

PART = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PART, "lib"))
from engineer import jobs  # noqa: E402


def exif(day, order="<"):
    """The smallest photo data with a date taken: a first list that points to a second one."""
    mark = b"II*\0" if order == "<" else b"MM\0*"
    text = day.encode() + b" 10:20:30\0"
    first = struct.pack(order + "HHHIII", 1, 0x8769, 4, 1, 26, 0)
    second = struct.pack(order + "HHHIII", 1, 0x9003, 2, len(text), 44, 0)
    return b"Exif\0\0" + mark + struct.pack(order + "I", 8) + first + second + text


class Job(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home, self.jobs = self.temp.name, os.path.join(self.temp.name, "Jobs")
        stub = os.path.join(self.home, "gio")
        with open(stub, "w") as f:
            f.write('#!/bin/sh\nprintf "%s" "$2" > "$HOME/opened"\n')
        os.chmod(stub, 0o755)

    def job(self, *argv, code=0, text=None):
        result = subprocess.run([os.path.join(PART, "bin", "job"), *argv], capture_output=True, text=True, input=text or "", timeout=20,
                                env={"HOME": self.home, "PATH": self.home + ":/usr/bin", "LANG": "C.UTF-8"})
        self.assertEqual(result.returncode, code, (argv, result.stdout, result.stderr))
        self.assertNotIn("Traceback", result.stderr)
        if code:
            self.assertEqual(len(result.stderr.strip().splitlines()), 1, result.stderr)
            return result.stderr.strip()
        return result.stdout.strip()

    def write(self, name, data=b"x", when=None):
        path = os.path.join(self.home, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        if when:
            os.utime(path, (when, when))
        return path

    def read(self, *path):
        with open(os.path.join(self.jobs, *path), encoding="utf-8") as f:
            return f.read()

    def test_new_makes_every_folder_and_is_current(self):
        path = self.job("new", "Smith Street garage")
        self.assertEqual(path, os.path.join(self.jobs, "Smith Street garage"))
        self.assertEqual(sorted(os.listdir(path)), ["Calcs", "Drawings", "Letters", "Notes.md", "Photos", "Quotes"])
        self.assertEqual(self.job("current"), "Smith Street garage")
        self.assertEqual(self.read(".current"), "Smith Street garage\n")
        self.assertIn("already a job", self.job("new", "  smith street GARAGE ", code=1))

    def test_names_cannot_leave_the_jobs_folder(self):
        for given, name in (("../../etc/passwd", "etc-passwd"), ("/etc", "etc"), ("a/b\\c:d", "a-b-c-d"), (".hidden", "hidden"), ("-rf", "rf"), ("two\nlines", "two lines"), ("x\u202egpj", "xgpj"),
                            ("گلشن اقبال پل", "گلشن اقبال پل"), ("Cafe\u0301", "Café"), ("O'Brien \"A\"", "O'Brien -A")):
            self.assertEqual(jobs.safe_name(given), name)
        for given in ("", "...", "/", " \t", "\u202e"):
            with self.assertRaises(jobs.Problem):
                jobs.safe_name(given)
        self.assertLessEqual(len(jobs.safe_name("پل" * 300).encode()), 200)
        self.job("new", "../../escape")
        self.assertEqual(sorted(os.listdir(self.home)), ["Jobs", "gio"])

    def test_part_of_a_name_is_enough(self):
        for name in ("Smith Street garage", "Smith Bridge", "Café Noël", "گلشن اقبال پل"):
            self.job("new", name)
        for text, name in (("smith b", "Smith Bridge"), ("garage", "Smith Street garage"), ("cafe", "Café Noël"), ("گلشن", "گلشن اقبال پل"), ("the bridge job", "Smith Bridge"), ("Smith Bridge", "Smith Bridge"), ("smithbridge", "Smith Bridge")):
            self.assertEqual(self.job("path", text), os.path.join(self.jobs, name), text)
        many = self.job("path", "smith", code=2)
        self.assertIn("Smith Bridge, Smith Street garage", many)
        self.assertIn("Did you mean Smith Bridge?", self.job("open", "smth brige", code=1))
        self.assertIn("no job called", self.job("path", "../Jobs", code=1))

    def test_arabic_and_urdu_keyboards(self):
        for urdu, arabic in (("\u0639\u0644\u06cc \u0679\u0627\u0648\u0631", "\u0639\u0644\u064a \u0679\u0627\u0648\u0631"), ("\u06a9\u06c1\u0641 \u06f1\u06f2", "\u0643\u0647\u0641 \u0661\u0662")):
            path = self.job("new", urdu)
            self.assertEqual(os.path.basename(path), urdu)               # the folder keeps the letters typed
            self.assertEqual(self.job("path", arabic), path)
            self.assertIn("already a job", self.job("new", arabic, code=1))
        self.assertEqual(self.job("path", "\u06a9\u06c1\u0641 12"), path)
        self.assertEqual(len(jobs.words("\u0627\u06cc\u06a9 \u062f\u0648")), 2)

    def test_open(self):
        self.job("new", "One")
        self.job("new", "Two")
        self.job("open", "one")
        with open(os.path.join(self.home, "opened")) as f:
            self.assertEqual(f.read(), os.path.join(self.jobs, "One"))
        self.assertEqual(self.job("current"), "One")
        self.job("open")
        os.rename(os.path.join(self.jobs, "One"), os.path.join(self.jobs, "Uno"))
        self.assertIn("no longer", self.job("current", code=1))
        self.assertIn("no longer", self.job("note", "x", code=1))
        with open(os.path.join(self.home, "gio"), "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
        os.symlink(os.path.join(self.home, "gio"), os.path.join(self.home, "xdg-open"))
        self.assertIn("could not open", self.job("open", "two", code=1))

    def test_list(self):
        self.assertEqual(json.loads(self.job("list", "--json")), [])
        self.assertIn("No job is open", self.job("current", code=1))
        for age, name in ((300, "Old"), (100, "New")):
            self.job("new", name)
            for path in [os.path.join(self.jobs, name), *(os.path.join(self.jobs, name, n) for n in os.listdir(os.path.join(self.jobs, name)))]:
                os.utime(path, (time.time() - age,) * 2)
        os.mkdir(os.path.join(self.jobs, ".hidden"))
        self.assertEqual([j["name"] for j in json.loads(self.job("list", "--json"))], ["New", "Old"])
        self.job("note", "--job", "old", "back to this one")
        listed = json.loads(self.job("list", "--json"))
        self.assertEqual([(j["name"], j["current"]) for j in listed], [("Old", False), ("New", True)])
        self.assertEqual(sorted(listed[0]), ["changed", "current", "name", "path"])
        self.assertEqual(json.loads(self.job("path", "old", "--json"))["path"], os.path.join(self.jobs, "Old"))

    def test_notes(self):
        self.job("new", "Bridge")
        self.job("note", 'call "Sam" about the 6" lap', "--job", "bridge")
        self.job("note", "پل", "کی", "تصویر")
        self.job("note", "-", text="one\ntwo\n")
        with open(os.path.join(self.jobs, "Bridge", "Notes.md"), "a") as f:
            f.write("typed by hand, no line end")
        self.job("note", "after")
        self.assertRegex(self.read("Bridge", "Notes.md"), re.compile(
            r'^# Bridge\n\nStarted \d{4}-\d\d-\d\d\.\n\n(- \d{4}-\d\d-\d\d \d\d?:\d\d [AP]M: )call "Sam" about the 6" lap\n- .*: پل کی تصویر\n- .*: one\n  two\ntyped by hand, no line end\n- .*: after\n$'))
        self.job("note", "  ", code=2)
        self.job("note", "x", "--job", code=2)

    def test_add_files_where_they_belong(self):
        path = self.job("new", "Bridge")
        sheet = self.write("in/S1.1 plan 'A' نقشہ.pdf", b"sheet", 1e9)
        odd = self.write("in/readme.xyz")
        self.assertIn("1 file in Drawings, 1 file in the job folder", re.sub(r"(1 file in the job folder), (1 file in Drawings)", r"\2, \1", self.job("add", sheet, odd)))
        copy = os.path.join(path, "Drawings", "S1.1 plan 'A' نقشہ.pdf")
        self.assertEqual(os.stat(copy).st_mtime, 1e9)
        self.assertTrue(os.path.exists(sheet))
        self.assertIn("already there", self.job("add", sheet))
        self.write("in/S1.1 plan 'A' نقشہ.pdf", b"another sheet")
        self.job("add", sheet)
        self.assertEqual(self.read("Bridge", "Drawings", "S1.1 plan 'A' نقشہ.pdf"), "sheet")
        self.assertEqual(self.read("Bridge", "Drawings", "S1.1 plan 'A' نقشہ (2).pdf"), "another sheet")
        self.assertIn("already there", self.job("add", copy))
        self.job("add", sheet, "--to", "letter")
        self.assertTrue(os.path.exists(os.path.join(path, "Letters", os.path.basename(sheet))))
        for place in ("../..", "/etc", "nowhere", ""):
            if place:
                self.assertIn("Choose one of", self.job("add", sheet, "--to", place, code=2))
        self.assertIn("Nothing was added", self.job("add", odd, "/no/such file", code=1))
        self.job("add", code=2)

    def test_quotes_and_site_checks_go_by_their_names(self):
        path = self.job("new", "Bridge")
        names = {"Oak St quote Q260131-1A2B-DRAFT.xlsx": "Quotes", "QUOTE_12.pdf": "Quotes", "Site check 2026-01-31 1 Main St.pdf": "Calcs",
                 "S-101 quoted loads.pdf": "Drawings", "on site check valve.pdf": "Drawings", "loads.csv": "Calcs"}
        self.job("add", *(self.write("in/" + n, n.encode()) for n in names))
        self.assertEqual({n: f for f in ("Drawings", "Calcs", "Quotes", "Letters") for n in os.listdir(os.path.join(path, f))}, names)

    def test_what_it_says_has_no_commands_in_it(self):
        """Pop-ups show these sentences and Jarvis speaks them."""
        said = [self.job("current", code=1), self.job("note", "x", code=1), self.job("new", "", code=2)]
        self.job("new", "Oak")
        said += [self.job("new", "oak", code=1), self.job("open", "zzz", code=1), self.job("note", "", code=2)]
        os.rename(os.path.join(self.jobs, "Oak"), os.path.join(self.jobs, "Elm"))
        for text in [*said, self.job("current", code=1)]:
            self.assertNotRegex(text, r"\bjob (new|open|list|note|add)\b|NAME|--")
        self.assertIn("The jobs are: Oak.", said[4])

    def test_a_second_download_of_the_same_photo_is_not_added_twice(self):
        path = self.job("new", "Bridge")
        self.write("in/IMG-20250706-1 (1).jpg", b"one"), self.write("in/IMG-20250706-1.jpg", b"one"), self.write("in/IMG-20250706-1 (2).jpg", b"two"), self.write("in/IMG-20250706-9.jpg", b"one")
        self.assertIn("1 file was already there", self.job("add", os.path.join(self.home, "in")))
        self.assertEqual(sorted(os.listdir(os.path.join(path, "Photos", "2025-07-06"))), ["IMG-20250706-1 (1).jpg", "IMG-20250706-1 (2).jpg", "IMG-20250706-9.jpg"])

    def test_a_folder_of_files(self):
        self.job("new", "Bridge")
        self.write("phone/a.pdf"), self.write("phone/more/b.pdf"), self.write("phone/.hidden.pdf")
        self.assertIn("2 files in Drawings", self.job("add", os.path.join(self.home, "phone")))
        before = sum(len(f) for _, _, f in os.walk(self.jobs))
        self.job("add", self.home)          # holds the Jobs folder itself: must not copy that into the job
        self.assertEqual(sum(len(f) for _, _, f in os.walk(self.jobs)) - before, 1)

    def test_photos_by_day_taken(self):
        path = self.job("new", "Bridge")
        when = time.mktime((2024, 2, 3, 12, 0, 0, 0, 0, -1))
        photos = [self.write("p/IMG_1.jpg", b"\xff\xd8\xff\xe1\0\0" + exif("2025:07:04"), when), self.write("p/IMG_2.HEIC", b"\0\0\0\x18ftypheic" + b"\0" * 5000 + exif("2025:07:05", ">"), when),
                  self.write("p/IMG-20250706-WA0001.jpg", b"\xff\xd8", when), self.write("p/plain.png", b"png", when), self.write("p/broken.jpg", b"Exif\0\0II*\0\xff\xff\xff\x7f", when),
                  self.write("p/bad day.jpg", exif("0000:00:00"), when), self.write("p/empty.jpg", b"", when)]
        self.job("add", *photos)
        found = {os.path.relpath(os.path.join(f, n), os.path.join(path, "Photos")) for f, _, names in os.walk(os.path.join(path, "Photos")) for n in names}
        self.assertEqual(found, {"2025-07-04/IMG_1.jpg", "2025-07-05/IMG_2.HEIC", "2025-07-06/IMG-20250706-WA0001.jpg", *(f"2024-02-03/{n}" for n in ("plain.png", "broken.jpg", "bad day.jpg", "empty.jpg"))})

    def test_a_full_disk_is_said_plainly_and_leaves_no_half_job(self):
        full = OSError(errno.ENOSPC, "No space left on device")
        with mock.patch.object(jobs, "root", return_value=self.jobs), mock.patch.object(jobs, "make_current", side_effect=full):
            with self.assertRaises(OSError):
                jobs.new("Bridge")
        self.assertEqual(os.listdir(self.jobs), [])
        self.assertIn("the disk is full", jobs.trouble(full))

    def test_words_it_does_not_know(self):
        self.job("--help")
        for argv in ((), ("frob",), ("list", "x"), ("current", "x")):
            self.job(*argv, code=2)


if __name__ == "__main__":
    unittest.main()
