"""hydro-ui, used the way a person would, in a home folder of its own.

Omarchy's own menu and message commands run for real; only what they talk to
(the shell, the message bus) and the other parts' tools are stand-ins.
"""
import datetime
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
UI = os.path.join(HERE, "../bin/hydro-ui")
URDU = "نقشہ دیوار.pdf"


class Ui(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="ui-", dir=os.environ.get("TMPDIR"))
        self.addCleanup(shutil.rmtree, self.base, True)
        self.home, self.stub, self.bin, self.rundir = (os.path.join(self.base, n) for n in ("home", "stub", "bin", "run"))
        for folder in (self.home, self.stub, self.bin, self.rundir):
            os.makedirs(folder)
        shutil.copy(os.path.join(HERE, "stubs/omarchy-shell"), self.bin)
        for name in ("busctl", "wl-copy", "eng", "job", "site", "drawings", "hydro", "gio", "jarvis-ask", "omarchy-capture-text",
                     "omarchy-capture-screenshot", "omarchy-dictation", "jarvis-do", "omarchy-launch-webapp", "plocate"):
            self.tool(name)
        self.env = {"HOME": self.home, "PATH": f"{self.bin}:/usr/share/omarchy/bin:/usr/bin", "STUB": self.stub, "LANG": "C.UTF-8",
                    "XDG_RUNTIME_DIR": self.rundir, "OMARCHY_PATH": "/usr/share/omarchy"}

    def tool(self, name, **plan):
        target = os.path.join(self.bin, name)
        if not os.path.exists(target):
            shutil.copy(os.path.join(HERE, "stubs/note-call"), target)
        with open(os.path.join(self.stub, name + ".json"), "w") as f:
            json.dump(plan, f)

    def file(self, path, text="x", age_days=0):
        path = os.path.join(self.home, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        when = datetime.datetime.now().timestamp() - age_days * 86400
        os.utime(path, (when, when))
        return path

    def ui(self, *argv, answers=(), code=0):
        with open(os.path.join(self.stub, "answers"), "w") as f:
            f.write("\n".join(json.dumps(a) for a in answers))
        open(os.path.join(self.stub, "log"), "w").close()
        done = subprocess.run([UI, *argv], env=self.env, capture_output=True, text=True, timeout=20)
        self.assertNotIn("Traceback", done.stderr)
        self.assertEqual(done.returncode, code, done.stderr)
        with open(os.path.join(self.stub, "log")) as f:
            log = [json.loads(line) for line in f]
        self.asked = [e for e in log if "asked" in e]
        ran = [e["ran"] for e in log if "ran" in e]
        # Messages as the bus gets them: ... app, id, icon, headline, detail, 0, hints...
        self.said = [{"headline": r[12], "detail": r[13], "replaces": r[10],
                      "buttons": json.loads(r[r.index("omarchy-actions") + 2]) if "omarchy-actions" in r else []} for r in ran if r[0] == "busctl"]
        self.ran = [r for r in ran if r[0] != "busctl"]
        return done

    def test_help_and_nonsense(self):
        self.assertIn("hydro-ui calc", self.ui("--help").stdout)
        self.ui(code=2)
        self.ui("fly", code=2)
        self.ui("files", "job", code=2)

    def test_sum(self):
        self.tool("eng", out=json.dumps({"answer": "37 ft 6 in", "say": "", "lines": ["37 ft 6 in", "= 11.43 m"], "note": ""}))
        self.ui("calc", answers=["12' 6\" x 3"])
        self.assertIn(["eng", "--json", "12' 6\" x 3"], self.ran)
        self.assertIn(["wl-copy", "--", "37 ft 6 in"], self.ran)
        self.assertEqual(self.said[0]["headline"], "37 ft 6 in")
        self.assertIn("11.43 m", self.said[0]["detail"])
        self.assertEqual(self.said[0]["buttons"][1]["argv"], ["wl-copy", "--", "37 ft 6 in"])
        self.ui("calc", "-5 ft + 3 ft")
        self.assertEqual(self.ran[0][2].strip(), "-5 ft + 3 ft")
        self.assertEqual(self.asked, [])

    def test_sum_that_is_a_question(self):
        self.tool("eng", exit=2, err="not a calculation")
        self.ui("calc", answers=["what is grout?", "Ask Jarvis"])
        self.assertIn(["jarvis-ask", "--text", "what is grout?"], self.ran)
        self.ui("calc", answers=["what is grout?", None])
        self.assertNotIn("jarvis-ask", [r[0] for r in self.ran])
        self.tool("eng", exit=1, err="Traceback junk\nI do not know the unit “flarn”.")
        self.ui("calc", "3 flarn", code=1)
        self.assertIn("flarn", self.said[0]["detail"])

    def test_closing_a_question_is_quiet(self):
        for command in ("calc", "find", "ask", "site", "drawing", "note"):
            self.tool("job", current={"out": "Smith garage\n"})
            self.ui(command, answers=[None])
            self.assertEqual(self.said, [], command)

    def test_missing_tools_say_so(self):
        for name in ("eng", "job", "site", "drawings", "jarvis-ask", "hydro"):
            os.unlink(os.path.join(self.bin, name))
        # Leave out the real ones too: what a new machine without the other parts sees.
        self.env["PATH"] = self.env["PATH"].replace("/usr/share/omarchy/bin", self.bin)
        for name in ("omarchy-notification-send", "omarchy-menu-input", "omarchy-menu-select"):
            os.symlink(f"/usr/share/omarchy/bin/{name}", os.path.join(self.bin, name))
        self.file("Templates/Letter.odt")
        for command in ("calc", "ask", "job-open", "job-new", "note", "site", "drawing", "health", "letter"):
            self.ui(command, "x", answers=["Letter"], code=1)
            self.assertIn("not installed", self.said[0]["headline"], command)

    def test_find(self):
        wanted = self.file("Documents/Garage 'A' \"final\"/beam schedule.pdf", "one", 3)
        newer = self.file(f"Documents/schedule {URDU}", "two", 1)
        self.file("Work/code/schedule.py", "three")
        os.makedirs(os.path.join(self.home, "Work/code/.git"))
        self.file(".cache/schedule.tmp"), self.file("Projects/a/node_modules/schedule.js")
        self.file("Backup/beam schedule.pdf", "one", 400)
        listed = [os.path.join(d, f) for d, _, files in os.walk(self.home) for f in files]
        self.tool("plocate", out="\0".join(listed) + "\0")
        self.ui("find", answers=["schedule", "beam schedule.pdf"])
        self.assertEqual([o.split("\t")[0] for o in self.asked[1]["options"]], [os.path.basename(newer), "beam schedule.pdf", "Look in Google Drive instead"])
        self.assertIn("Documents › Garage 'A' \"final\"", self.asked[1]["options"][1])
        self.assertIn(["gio", "open", wanted], self.ran)
        self.assertEqual(self.said[0]["buttons"][1]["argv"], ["hydro-ui", "files", "job", wanted])
        self.ui("find", URDU, answers=[URDU])
        self.assertIn(["gio", "open", newer], self.ran)
        self.tool("gio", exit=2)
        self.ui("find", "schedule", answers=["beam"], code=1)
        self.assertIn("beam schedule.pdf", self.said[0]["headline"])

    def test_find_nothing_offers_drive(self):
        self.ui("find", "no such & thing", code=1)
        self.assertEqual(self.said[0]["buttons"][1]["argv"][-1], "https://drive.google.com/drive/search?q=no%20such%20%26%20thing")

    def test_find_todays_file_before_the_nightly_index(self):
        self.file("Downloads/new plan.pdf")
        self.ui("find", "*.pdf", answers=["Drive"])
        self.assertIn("new plan.pdf\tDownloads · today", self.asked[0]["options"])
        self.ui("find", "plan new", answers=["Drive"])
        self.assertIn("new plan.pdf\tDownloads · today", self.asked[0]["options"])

    def jobs(self, *names, current=""):
        self.tool("job", list={"out": json.dumps([{"name": n, "path": "/x"} for n in names])}, path={"out": self.home + "/Jobs/X\n"}, add={"out": "Added to Oak St: 1 file in Drawings.\n"},
                  current={"out": current + "\n"} if current else {"exit": 1, "err": "No job is open."})

    def test_jobs(self):
        self.jobs("Oak St", "Smith's \"garage\"", current="Smith's \"garage\"")
        self.ui("job-open", answers=["Oak"])
        self.assertEqual(self.asked[0]["options"], ["Smith's \"garage\"\tthe job you opened last", "Oak St", "New job"])
        self.assertEqual(self.ran[-1], ["job", "open", "Oak St"])
        self.ui("job-open", answers=["New job", "دیوار"])
        self.assertEqual(self.ran[-2:], [["job", "new", "دیوار"], ["job", "open", "دیوار"]])
        self.ui("note", answers=["- bring the long ladder"])
        self.assertEqual(self.ran[-1], ["job", "note", " - bring the long ladder", "--job", "Smith's \"garage\""])
        self.jobs()
        self.ui("job-open", answers=["First"])
        self.assertEqual(self.ran[-1], ["job", "open", "First"])
        self.assertIn("no jobs yet", self.asked[0]["asked"])
        self.tool("job", new={"exit": 1, "err": "There is already a job called Oak St. Open that one, or choose another name."})
        self.ui("job-new", "Oak St", code=1)
        self.assertIn("already", self.said[0]["detail"])
        self.assertEqual(self.said[0]["buttons"][0]["argv"], ["job", "open", "Oak St"])

    def test_photos(self):
        self.jobs("Oak St", current="Oak St")
        self.ui("photos", code=1)
        self.assertIn("no photos", self.said[0]["headline"])
        self.file("Downloads/PXL_20201224_1.jpg"), self.file("Downloads/notes.pdf"), self.file("Downloads/old.jpg", age_days=90)
        today = datetime.date.today().isoformat()
        self.file("Downloads/IMG 1's.HEIC", "aa"), self.file("Downloads/b.jpg", "bb")
        # The real job command copies: it reads the day from the photo itself, and never replaces a file.
        real = os.path.join(HERE, "../../engineer/bin/job")
        with open(os.path.join(self.bin, "job"), "w") as f:
            f.write(f'#!/bin/sh\nexec "{os.path.realpath(real)}" "$@"\n')
        subprocess.run([real, "new", "Oak St"], env=self.env, check=True, stdout=subprocess.DEVNULL)
        phone = os.path.join(self.rundir, "gvfs/mtp:host=Phone/Internal storage/DCIM/Camera")
        os.makedirs(phone)
        with open(phone + "/b.jpg", "w") as f:
            f.write("another b")
        self.ui("photos", answers=["Today", "Oak"])
        self.assertTrue(any(o.startswith("Today, ") for o in self.asked[0]["options"]))
        folder = os.path.join(self.home, "Jobs/Oak St/Photos", today)
        self.assertEqual(sorted(os.listdir(folder)), ["IMG 1's.HEIC", "b (2).jpg", "b.jpg"])
        self.assertEqual(self.said[-1]["headline"], f"Added to Oak St: 3 files in Photos/{today}.")
        self.assertEqual(self.said[-1]["replaces"], "7")
        self.ui("photos", answers=["Today", "Oak"])
        self.assertEqual((self.said[-1]["headline"], self.said[-1]["detail"]), ("Nothing new to add to Oak St.", "3 files were already there."))
        self.assertEqual(len(os.listdir(folder)), 3)

    def test_letter(self):
        self.jobs("Oak St", current="Oak St")
        self.ui("letter", code=1)
        self.assertIn("no letter", self.said[0]["headline"])
        self.file("Templates/Letter.odt", "Dear"), self.file("Templates/Request (RFI).odt")
        first = os.path.join(self.home, "Jobs/X/Letters", f"Letter {datetime.date.today().isoformat()}")
        self.ui("letter", answers=["Letter", "Oak"])
        self.assertEqual(self.asked[0]["options"], ["Letter", "Request (RFI)"])
        self.assertEqual(self.ran[-1], ["gio", "open", first + ".odt"])
        with open(first + ".odt", "a") as f:
            f.write(" Sir")
        self.ui("letter", answers=["Letter", "Oak"])
        self.assertEqual(self.ran[-1], ["gio", "open", first + "-2.odt"])
        with open(first + ".odt") as f:
            self.assertEqual(f.read(), "Dear Sir")

    def test_health_always_answers(self):
        good = {"ok": True, "attention": [], "good_to_know": [{"text": "No printer is set up.", "fix": "x"}], "fine": ["76 keys work"]}
        self.tool("hydro", out=json.dumps(good))
        self.ui("health")
        self.assertEqual(self.said[0]["headline"], "Everything is fine")
        self.assertIn("76 keys work\nGood to know: No printer", self.said[0]["detail"])
        bad = {"ok": False, "attention": [{"text": "The disk is full.", "fix": "Empty the bin."}], "good_to_know": [], "fine": []}
        self.tool("hydro", out=json.dumps(bad))
        self.ui("health")
        self.assertEqual((self.said[0]["headline"], self.said[0]["detail"]), ("1 thing needs attention", "The disk is full. Empty the bin."))
        self.assertEqual(self.said[0]["buttons"][0]["argv"][:2], ["hydro-ui", "ask"])
        self.assertIn("Empty the bin.", self.said[0]["buttons"][0]["argv"][2])
        self.tool("hydro", exit=1, err="It broke.")
        self.ui("health", code=1)
        self.assertIn("It broke.", self.said[0]["detail"])

    def test_text_in_another_language(self):
        with open(os.path.join(self.bin, "omarchy-capture-text"), "w") as f:
            f.write('#!/bin/bash\necho "$OMARCHY_OCR_LANGS" >> "$HOME/langs"; exit 1\n')
        self.ui("text", code=1)
        self.ui("text", "ara+urd+eng", code=1)
        self.assertEqual(self.said[0]["buttons"][0]["argv"], ["hydro-ui", "text", "ara+urd+eng"])
        with open(self.home + "/langs") as f:
            self.assertEqual(f.read().split(), ["eng", "ara+urd+eng"])

    def test_site(self):
        page = self.file("Jobs/X/site check.html")
        self.tool("site", out=page + "\n")
        self.ui("site", answers=["1 Main St, Anytown"])
        self.assertEqual(self.said[-1]["buttons"][0]["argv"], ["gio", "open", page])
        self.tool("site", out=page + "\n", err="Asking FEMA.\nSoil: not available, the service did not answer.\n")
        self.ui("site", answers=["1 Main St, Anytown"])
        self.assertEqual(self.said[-1]["detail"], "1 Main St, Anytown\nSoil: not available, the service did not answer.")
        self.tool("site", exit=1, err="There is no internet connection.")
        self.ui("site", "1 Main St", code=1)
        self.assertIn("no internet", self.said[-1]["detail"])
        self.assertEqual(self.said[-1]["replaces"], "7")        # not next to a "please wait" that never ends

    def test_reminder(self):
        self.tool("jarvis-do", out="I will remind you at 4:30 PM: call Sam: 2 pm\n")
        self.ui("reminder", answers=["- call Sam: 2 pm", "4:30 pm"])
        self.assertEqual(self.ran[-1], ["jarvis-do", "reminder", "4:30 pm", " - call Sam: 2 pm"])
        self.assertEqual((self.said[0]["headline"], self.said[0]["detail"]), ("I will remind you at 4:30 PM", "call Sam: 2 pm"))
        self.tool("jarvis-do", exit=2, err="Say the time like 4:30pm.")
        self.ui("reminder", answers=["call Sam", "soon"], code=1)
        self.assertEqual(self.said[0]["buttons"][0]["argv"], ["hydro-ui", "reminder", "call Sam"])

    def test_drawing(self):
        self.tool("drawings", find={"out": json.dumps([{"sheet": "S-201", "title": "Framing plan", "snippet": "handrail at stair"}])})
        self.ui("drawing", answers=["handrail", "S-201"])
        self.assertEqual(self.ran[-1], ["drawings", "open", "S-201"])
        self.tool("drawings", find={"out": "[]"})
        self.ui("drawing", "xyz", code=1)
        self.assertIn("xyz", self.said[0]["headline"])

    def test_files(self):
        self.jobs("Oak St")
        odd = self.file(f"Downloads/--with it's {URDU}")
        self.ui("files", "job", odd, answers=["Oak"])
        self.assertEqual(self.ran[-1], ["job", "add", odd, "--job", "Oak St"])
        self.assertEqual(self.said[0]["headline"], "Added to Oak St: 1 file in Drawings.")
        self.ui("files", "drawings", odd)
        self.assertEqual(self.ran[-2:], [["drawings", "add", odd], ["hydro", "open", "drawings"]])
        self.jobs("Oak St", current="Oak St")
        self.tool("drawings", out="2 sheets ready to quote.\n")
        self.ui("files", "quote", odd)
        self.assertEqual(self.ran[-1], ["drawings", "quote", odd, "--job", "Oak St"])
        self.assertEqual(self.said[-1]["headline"], "2 sheets ready to quote.")
        inside = self.file("Jobs/Elm/Drawings/a.pdf")
        self.ui("files", "drawings", inside)
        self.assertIn(["drawings", "add", inside], self.ran)      # it is Elm's, whichever job was opened last
        self.ui("files", "ask", odd, answers=["Is this signed?"])
        self.assertIn(odd, self.ran[-1][2])
        self.ui("files", "job", "/gone.pdf", code=1)
        self.assertIn("gone.pdf is not there", self.said[0]["headline"])

    def test_iphone_photos_become_jpg(self):
        photo = self.file(f"Downloads/IMG 1's {URDU}.HEIC")
        subprocess.run(["magick", "-size", "64x48", "xc:red", "heic:" + photo], check=True)
        self.ui("files", "jpg", photo)
        with open(photo[:-5] + ".jpg", "rb") as f:
            self.assertEqual(f.read(3), b"\xff\xd8\xff")
        self.assertEqual(self.said[0]["buttons"][0]["argv"], ["nautilus", "--select", photo[:-5] + ".jpg"])
        broken = self.file("Downloads/broken.heic", "not a photo")
        self.ui("files", "jpg", broken, code=1)
        self.assertFalse(os.path.exists(broken[:-5] + ".jpg"))

    def test_a_window_left_open_does_not_hold_us_up(self):
        with open(os.path.join(self.bin, "job"), "w") as f:
            f.write("#!/bin/bash\nsleep 8 &\n")
        started = time.monotonic()
        self.ui("job-open", "Oak St")
        self.assertLess(time.monotonic() - started, 4)

    def test_one_step_commands(self):
        for command, expected in {"markup": "omarchy-capture-screenshot",
                                  "dictate": "omarchy-dictation", "text": "omarchy-capture-text"}.items():
            self.ui(command)
            self.assertEqual(self.ran[-1][0], expected)
        self.tool("omarchy-capture-text", exit=1)
        self.ui("text", code=1)
        self.assertIn("words", self.said[0]["headline"])

    def test_a_fault_of_ours_is_said_plainly(self):
        self.tool("eng", out="not json")
        done = self.ui("calc", "1+1", code=1)
        self.assertNotIn("json", done.stderr.lower())
        self.assertTrue(os.path.exists(self.home + "/.cache/hydro/ui.log"))


if __name__ == "__main__":
    unittest.main()
