"""Jarvis, run as a person would run it, in a home folder of its own.

Stand-ins answer for the desktop, the microphone, the speaker, the calculator, Claude and the CRM."""
import json
import os
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import wave
from pathlib import Path

PART = Path(__file__).resolve().parent.parent
SCRATCH = Path(os.environ.get("TMPDIR") or Path.home() / ".cache/hydro/tests")
sys.dont_write_bytecode = True
sys.path.insert(0, str(PART / "lib"))
from jarvis import ask, do, hear, phrases, speak  # noqa: E402

# Notes how it was called, then prints say/NAME and ends with the code in code/NAME, when those exist.
STUB = r'''#!/bin/bash
name=${0##*/}
{ printf '%s' "$name"; printf '\x1f%s' "$@"; printf '\x1e'; } >>"$HOME/calls"
cat "$HOME/say/$name" 2>/dev/null
exit "$(cat "$HOME/code/$name" 2>/dev/null || echo 0)"
'''
QUIET_STUBS = """omarchy-osd omarchy-shell omarchy-launch-webapp omarchy-audio-output-sink omarchy-audio-output-volume omarchy-brightness-display
    omarchy-reminder omarchy-notification-send omarchy-system-lock omarchy-menu omarchy-menu-keybindings omarchy-capture-screenshot hyprctl
    pactl grim wtype wl-copy wl-paste gio uwsm-app hydro job drawings qb site cad pw-play mpv voxtype tmux foot chromium nautilus soffice plocate fd
    systemd-run pgrep""".split()
SAY = '#!/bin/bash\n[[ $1 ]] || set -- "$(cat)"\n[[ $1 ]] || exit 0\necho "$1" >>"$HOME/spoken"\necho speaking\n'
ENG = '''#!/bin/bash
[[ "$*" == *psi* ]] || { echo "I did not understand that as a sum." >&2; exit 2; }
echo '{"answer": "34.47 MPa", "say": "That is 34.5 megapascals.", "lines": ["5,000 psi = 34.47 MPa"], "note": ""}'
'''
# Claude: writes down its arguments, then does what the file "claude" in the home folder says.
CLAUDE = '''#!/usr/bin/python3 -IS
import json, os, signal, sys, time
home = os.environ["HOME"]
with open(home + "/asked", "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
try:
    plan = json.load(open(home + "/claude"))
except OSError:
    plan = {}
if "deaf" in plan:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
print(json.dumps({"type": "system", "subtype": "init"}), flush=True)
print(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "jarvis-do crm-search sam"}}]}}), flush=True)
time.sleep(plan.get("wait", 0))
if "gone" in plan and "--resume" in sys.argv:
    sys.exit("No conversation found with session ID: 1")
if "stderr" in plan:
    sys.exit(plan["stderr"])
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "Two plies.\\n\\nPly 1: 12 in\\nPly 2: 10 in", **plan}), flush=True)
'''
LEADS = [
    {"company": "Example Builders", "contact": "Sam Example", "phone": "(901) 555-0100", "city": "Memphis", "state": "TN", "nextAction": "call", "nextDate": "2020-01-01",
     "updatedAt": "2026-01-02", "log": [{"d": "2026-01-01", "t": "asked for a price"}]},
    {"company": "Sample Concrete", "contact": "Lee Sample", "phone": "901-555-0101 / +92 300 5550102", "state": "TN, MS"},
    {"company": "Example Stone", "contact": "Pat", "phone": "", "state": "OH"},
    {"company": "Quality Example", "contact": "Khalid", "phone": "901-555-0102"},
    {"company": "Ali & Sons", "contact": "", "phone": ""},
]


def recording(path, length=2.0, loud=1000):
    with wave.open(str(path), "wb") as file:
        file.setparams((1, 2, 16000, 0, "NONE", ""))
        file.writeframes(struct.pack("<h", loud) * int(16000 * length))
    return str(path)


class Home(unittest.TestCase):
    def setUp(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        top = tempfile.TemporaryDirectory(dir=SCRATCH, prefix="jarvis-", ignore_cleanup_errors=True)
        self.addCleanup(top.cleanup)
        self.top = Path(top.name)
        self.home, self.stubs, self.run_dir = self.top / "it's \"my\" گھر", self.top / "stubs", self.top / "run"
        for folder in (self.home / "say", self.home / "code", self.stubs, self.run_dir):
            folder.mkdir(parents=True)
        for name in QUIET_STUBS:
            self.stub(name)
        self.stub("jarvis-say", SAY), self.stub("eng", ENG), self.stub("claude", CLAUDE)
        self.env = {"HOME": str(self.home), "XDG_RUNTIME_DIR": str(self.run_dir), "TMPDIR": str(self.top), "LANG": "C.UTF-8",
                    "PATH": f"{self.stubs}:/usr/bin", "HTTPS_PROXY": "http://127.0.0.1:9"}  # with a proxy set, Jarvis does not look for the internet itself

    def stub(self, name, text=STUB):
        (self.stubs / name).write_text(text)
        (self.stubs / name).chmod(0o755)

    def says(self, name, text="", code=0):
        (self.home / "say" / name).write_text(text)
        (self.home / "code" / name).write_text(str(code))

    def calls(self, name=None):
        log = self.home / "calls"
        found = [entry.split("\x1f") for entry in log.read_text().split("\x1e")[:-1]] if log.exists() else []
        return [c for c in found if name in (None, c[0])]

    def command(self, name, *argv, code=0, **env):
        done = subprocess.run([PART / "bin" / name, *argv], env={**self.env, **env}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, code, (argv, done.stdout, done.stderr))
        self.assertNotIn("Traceback", done.stderr)
        return done.stdout.strip() or done.stderr.strip()

    def do(self, *argv, code=0):
        return self.command("jarvis-do", *argv, code=code)

    def log(self):
        return [json.loads(line) for line in (self.home / ".local/state/jarvis/log.jsonl").read_text().splitlines()]

    def asked(self):
        return [json.loads(line) for line in (self.home / "asked").read_text().splitlines()]

    def spoken(self):
        file = self.home / "spoken"
        return file.read_text().splitlines() if file.exists() else []


class Sentences(unittest.TestCase):
    def test_saved_sentences(self):
        """phrases.txt, except that "sum" only means here that it is not taken for a command."""
        cases = [line.strip().split(" => ") for line in (PART / "phrases.txt").read_text().splitlines() if " => " in line and line[0] != "#"]
        self.assertGreater(len(cases), 150)
        for sentence, want in cases:
            with self.subTest(sentence):
                self.assertEqual(" ".join(phrases.match(sentence) or ()), "" if want in ("claude", "sum") else want)

    def test_every_action_a_sentence_leads_to_exists(self):
        for line in (PART / "phrases.txt").read_text().splitlines():
            if (action := phrases.match(line.split(" => ")[0])) and action != ("nothing",):
                self.assertIn(action[0], do.ACTIONS)

    def test_odd_sentences_do_no_harm(self):
        for text in ("", " ", "?", "please", "jarvis", "۔", "a" * 5000, "please " * 400, "open " * 400, "\n\0'\"", "remind me in 999999 minutes to x"):
            phrases.match(text)

    def test_corrections(self):
        for heard, meant in (("What is 5,000-cyo-megapascals?", "What is 5,000 psi in megapascals?"), ("4,000 site concrete", "4,000 psi concrete"),
                             ("What is 5,000 psi and megapascals?", "What is 5,000 psi in megapascals?"), ("the softet is spalled", "the soffit is spalled"), ("60 k.s.i. steel", "60 ksi steel"), ("Remind B in 20 minutes", "remind me in 20 minutes"), ("a C.F.R.P. wrap", "a CFRP wrap"),
                             ("four 4-3 quarter inch holes", "four 4 three-quarter inch holes")):
            self.assertEqual(hear.fix(heard), meant)
        for right in ("We have 12 site visits.", "3 side beams", "100 side bars", "The site is in Memphis.", "24 ft 6 in", "I sigh at 5000 emails",
                      "یہ بیم کتنا لمبا ہے؟", "2,000 site visits a year"):
            self.assertEqual(hear.fix(right), right)

    def test_wake_word_and_answer_parts(self):
        self.assertEqual(ask.WAKE.sub("", "Hey Jarvis, what is grout?"), "what is grout?")
        self.assertEqual(ask.WAKE.sub("", "Service life of CFRP?"), "Service life of CFRP?")
        self.assertEqual(ask.two_parts("**Two plies.**\n\n# Why\n- load"), ("Two plies.", "Two plies.\nWhy\n- load"))

    def test_what_is_a_part_to_make(self):
        for text in ("make a base plate 10 inches square", "Can you make me a 12 in x 12 in base plate?", "make it thicker", "add a hole in the middle", "Jarvis, model a flange in FreeCAD"):
            self.assertTrue(ask.DESIGN.match(ask.WAKE.sub("", text)) and not ask.READ.search(text), text)
        for text in ("make a call to Sam", "what is a plate", "Make a list of the anchor bolts in this drawing", "Add up the holes on this sheet", "Write to Sam that we will move the bolts",
                     "Make me a summary of what this email says about the plates", "Read this web page and make a table of the bolts it recommends",
                     "Create a quote for the brackets in this PDF", "Make a plate like the one on https://example.com/freecad"):
            self.assertFalse(ask.DESIGN.match(text) and not ask.READ.search(text), text)

    def test_voice_knows_its_language(self):
        self.assertEqual([speak.language(t) for t in ("Hello", "یہ ٹھیک ہے", "الساعة الآن الثالثة")], ["en", "ur", "ar"])


class Actions(Home):
    def test_help_and_wrong_words(self):
        self.assertIn("calc", self.do("help"))
        for argv in (["dance"], ["workspace"], ["workspace", "3 }) os.exit()"], ["workspace", "٣"], ["workspace", "21"], ["volume", "300"], ["volume", "10; id"],
                     ["brightness", "-"], ["type"], ["crm-state", "x"], ["nightlight", "maybe"], ["time", "now"], ["cad-make", "../x"], ["cad-make", "plate", "--job"],
                     ["reminder", "0", "x"], ["reminder", "25:00", "x"], ["reminder", "-5", "x"], ["web", "file:///etc/passwd"], ["email-draft", "a b", "hi"]):
            with self.subTest(argv):
                self.says("omarchy-brightness-display", "50")
                self.says("pactl", "Volume: 40% yes")
                self.do(*argv, code=2)
        self.assertFalse([c for c in self.calls("hyprctl") if "dispatch" in c])

    def test_tool_not_installed(self):
        for name in ("eng", "job", "drawings", "qb", "site", "cad"):
            (self.stubs / name).unlink()
        for argv in (["calc", "1+1"], ["job-list"], ["drawing-find", "epoxy"], ["quotes"], ["site", "x"], ["cad-list"]):
            self.assertIn("is not installed on this computer yet.", self.do(*argv, code=1))

    def test_the_voice_explains_itself_before_it_is_installed(self):
        for argv, code, says in ((["--help"], 0, "speaks one answer"), (["hello"], 1, "not installed")):
            done = subprocess.run([PART / "bin/jarvis-say", *argv], env={"HOME": str(self.top / "nobody"), "PATH": "/usr/bin", "XDG_RUNTIME_DIR": str(self.top)}, capture_output=True, text=True)
            self.assertEqual(done.returncode, code)
            self.assertIn(says, done.stdout + done.stderr)

    def test_tools_get_the_words_as_they_are(self):
        odd = "it's \"6 in\" $(id) گھر"
        for argv, call in ((["job-new", odd], ["job", "new", odd]), (["note", "-5 degrees", "Smith"], ["job", "note", "--job", "Smith", " -5 degrees"]),
                           (["drawing-open", "S-201"], ["drawings", "open", "S-201"]), (["cad-make", "plate", "w=10 in"], ["cad", "make", "plate", "w=10 in"]),
                           (["cad-make", "plate", "job=Oak St", "w=10 in"], ["cad", "make", "plate", "w=10 in", "--job", "Oak St"]),
                           (["open", "whatsapp"], ["hydro", "open", "whatsapp"])):
            self.do(*argv)
            self.assertIn(call, self.calls())
        self.says("job", "/home/x/Jobs/Smith Street\n")
        self.assertEqual((self.do("job-open", "smith"), self.do("job-new", "Smith Street")), ("Opened the job Smith Street.", "Started the job Smith Street."))
        self.says("job", "Noted in Smith.")
        self.assertEqual(self.do("note", "the crack opened again"), "Noted in Smith.\n“the crack opened again”")
        self.says("job", "", 1)
        self.assertIn("did not work", self.do("job-list", code=1))

    def test_type(self):
        def front(name, pid=0):
            self.says("hyprctl", json.dumps({"class": name, "pid": pid}))
        for terminal in ("foot", "org.omarchy.terminal", "com.mitchellh.ghostty", "jarvis", "Alacritty"):
            front(terminal)
            self.assertIn("terminal", self.do("type", "rm -rf x", code=1))
        self.says("hyprctl", "{}")
        self.do("type", "hello", code=1)
        self.assertEqual(self.calls("wtype"), [])
        front("chromium")
        self.do("type", "--one\ntwo\r\x1b[A three")
        self.assertEqual(self.calls("wtype"), [["wtype", "--", "--one two [A three"]])

    def test_whatsapp_and_email_are_only_prepared(self):
        def crm(*argv, code=0):
            script = f"import sys; sys.path.insert(0, {str(PART / 'lib')!r}); from jarvis import do, main; do.crm = lambda: {LEADS!r}; sys.exit(main(do.main))"
            done = subprocess.run([sys.executable, "-IBc", script, *argv], env=self.env, capture_output=True, text=True, timeout=20)
            self.assertEqual(done.returncode, code, done.stdout + done.stderr)
            time.sleep(0.1)  # the window opens by itself
            return done.stdout + done.stderr
        crm("whatsapp", "Sam Example", "Hi Sam, 5 & 6 are done")
        self.assertEqual(self.calls("omarchy-launch-webapp")[-1][1], "https://web.whatsapp.com/send?phone=19015550100&text=Hi%20Sam%2C%205%20%26%206%20are%20done")
        crm("whatsapp", "+92 300 5550102")
        self.assertTrue(self.calls("omarchy-launch-webapp")[-1][1].endswith("phone=923005550102"))
        opened = len(self.calls("omarchy-launch-webapp"))
        self.assertIn("923005550102".removeprefix("92")[:3], crm("whatsapp", "Lee", code=2))
        self.assertIn("no phone", crm("whatsapp", "Pat", code=2))
        self.assertIn("Ali & Sons: no phone", crm("whatsapp", "Ali", "Hi Ali, your price is ready", code=2))  # not Khalid of Quality Example
        self.assertIn("Khalid: 901", crm("whatsapp", "Example", "Hi", code=2))
        self.assertEqual(len(self.calls("omarchy-launch-webapp")), opened)
        self.assertIn("Example Builders, Sam Example, +19015550100", crm("whatsapp", "sam example", "Thanks"))
        self.assertTrue(self.calls("omarchy-launch-webapp")[-1][1].endswith("&text=Thanks"))
        self.assertTrue(crm("crm-lead", "ali").startswith("company: Ali & Sons"))
        self.assertIn("Nobody called", crm("whatsapp", "Zed", code=1))
        self.assertIn("1 follow-up is due", crm("crm-followups"))
        self.assertIn("asked for a price", crm("crm-lead", "example builders"))
        self.assertIn("2 leads cover TN", crm("crm-state", "tn"))
        self.do("email-draft", "sam@example.com", "Price & date", "Hi,\nit's 5%")
        time.sleep(0.1)
        self.assertIn("to=sam%40example.com&su=Price%20%26%20date&body=Hi%2C%0Ait%27s%205%25", self.calls("omarchy-launch-webapp")[-1][1])

    def test_switches_are_read_back(self):
        self.stub("omarchy-toggle-nightlight", '#!/bin/bash\nf=$HOME/warm\nif [[ $1 ]]; then [[ -e $f ]] && echo \'{"enabled": true}\' || echo \'{"enabled": false}\'; '
                                               'elif [[ -e $f ]]; then rm "$f"; else touch "$f"; fi\n')
        for word in ("on", "on", "off"):
            self.assertEqual(self.do("nightlight", word), f"Night light is {word}.")
        self.says("omarchy-shell", "off")
        self.assertEqual(self.do("dnd", "off"), "Do not disturb is off.")
        self.assertIn("did not turn on", self.do("dnd", "on", code=1))

    def test_the_screen_never_goes_black(self):
        self.says("omarchy-brightness-display", "8")
        self.do("brightness", "down")
        self.assertIn(["omarchy-brightness-display", "5%"], self.calls())
        self.do("brightness", "+20")
        self.assertIn(["omarchy-brightness-display", "28%"], self.calls())

    def test_nothing_is_called_done_before_it_is(self):
        """The desktop's own commands end well even when they did nothing."""
        self.says("omarchy-shell", '{"locked": true, "secure": false}')
        self.assertIn("did not lock", self.do("lock", code=1))
        self.says("omarchy-shell", '{"locked": true, "secure": true}')
        self.assertEqual(self.do("lock"), "Locked.")
        self.says("omarchy-menu", "unknown")
        self.assertIn("did not open", self.do("system-menu", code=1))
        self.says("omarchy-menu", "ok")
        self.do("system-menu")
        self.assertIn("did not work", self.do("save-screenshot", code=1))
        self.stub("omarchy-capture-screenshot", '#!/bin/bash\ntouch "$OMASNAP_SCREENSHOT_DIR/new.png"\n')
        self.assertIn("is saved", self.do("save-screenshot"))
        self.stub("hyprctl", '#!/bin/bash\ncase $1 in activewindow) echo \'{"class": "x", "address": "0x1"}\' ;; clients) cat "$HOME/open" ;; *) echo ok ;; esac\n')
        (self.home / "open").write_text('[{"address": "0x1"}, {"address": "0x2"}]')
        self.assertIn("still open", self.do("close-window", code=1))
        (self.home / "open").write_text('[{"address": "0x2"}]')
        self.assertEqual(self.do("close-window"), "Closed.")

    def test_reminders(self):
        def timer():
            argv = self.calls("systemd-run")[-1]
            name = next(a for a in argv if a.startswith("--unit=omarchy-reminder-")).removeprefix("--unit=")
            return int(next(a for a in argv if a.startswith("--on-calendar=@")).partition("@")[2]), argv[-2], Path(argv[-1]), name
        self.assertIn("check the primer", self.do("reminder", "20", "check\nthe primer"))
        at, text, file, name = timer()  # by the clock: a count of minutes stands still while the computer sleeps
        self.assertAlmostEqual(at, time.time() + 1200, delta=5)
        self.assertEqual((text, file.read_text(), name.split("-")[2]), ("check the primer", "check the primer", "20m"))
        self.assertEqual(file, self.run_dir / f"omarchy-reminders/{name}.message")  # where Omarchy looks for it
        self.assertIn("4:30 PM", self.do("reminder", "4:30", "pm", "send it for $5"))
        self.assertEqual(time.strftime("%H:%M:%S", time.localtime(timer()[0])), "16:30:00")
        self.assertEqual(timer()[1], "send it for $5")
        tomorrow = time.localtime(time.time() + 24 * 3600)
        self.assertIn(time.strftime("9:15 AM on %A: call Sam", tomorrow), self.do("reminder", time.strftime("%Y-%m-%d 09:15", tomorrow), "call Sam"))
        self.assertEqual(time.strftime("%F %T", time.localtime(timer()[0])), time.strftime("%F 09:15:00", tomorrow))
        for when in ("2020-01-01 09:00", "2099-01-01 09:00", "2026-02-30 09:00"):
            self.do("reminder", when, "x", code=2)
        self.says("systemd-run", "", 1)
        self.assertIn("was not set", self.do("reminder", "30", "x", code=1))
        self.assertFalse(timer()[2].exists())
        self.says("omarchy-reminder", json.dumps({"reminders": [{"at": time.mktime(tomorrow), "label": "send it"}]}))
        self.assertIn(time.strftime("on %A: send it", tomorrow), self.do("reminders"))

    def test_files(self):
        for name in ("Jobs/Smith/beam report.pdf", "Downloads/Beam گھر's \"b\".pdf", "Downloads/beam.sh", ".secret/beam.pdf"):
            (self.home / name).parent.mkdir(parents=True, exist_ok=True)
            (self.home / name).write_text("x")
        self.stub("fd", '#!/bin/bash\nfind "$HOME" -iname "*beam*" -print0\n')
        found = self.do("find-file", "beam")
        self.assertIn("2 found", found)
        self.assertNotIn(".secret", found)
        self.do("open-file", str(self.home / "Downloads/Beam گھر's \"b\".pdf"))
        self.assertEqual(len(self.calls("gio")), 1)
        (self.home / "Downloads/link.pdf").symlink_to("/etc/passwd")
        for path in (self.home / "Downloads/beam.sh", self.home / ".secret/beam.pdf", "/etc/passwd", self.home / "gone.pdf", self.home / "Downloads/link.pdf"):
            self.do("open-file", str(path), code=1)

    def test_quotes_and_site(self):
        self.says("qb", "smith-garage-1  frp  done\nsmith-deck-2  railing  done\njob-1a2b3c  frp  3 items  مرمت پل\n")
        self.do("quote-show", "مرمت پل")
        self.assertEqual(self.calls("qb")[-1], ["qb", "quote", "job-1a2b3c"])
        self.assertIn("Several quotes match", self.do("quote-show", "smith", code=2))
        self.do("quote-show", "Smith garage")
        self.assertEqual(self.calls("qb")[-1], ["qb", "quote", "smith-garage-1"])
        self.says("site", json.dumps({"address": "1 Main St", "pdf": "/x.pdf", "html": "", "sections": [
            {"title": "Flood", "source": "FEMA", "date": "2020", "note": "Check it.", "problem": "", "rows": [["Flood zone", "AE"], ["Two", ["a", "b"]]]},
            {"title": "Hours", "source": "NOAA", "date": "", "note": "", "problem": "", "rows": [{"day": "Mon", "good": "8 to 10"}]},
            {"title": "Soil", "source": "USDA", "date": "", "note": "", "problem": "the service did not answer", "rows": []}]}))
        text = self.do("site", "1 Main St")
        self.do("site", "1 Main St", "job=Oak St")
        self.assertEqual(self.calls("site")[-1], ["site", "--json", "--job", "Oak St", "1 Main St"])
        for part in ("Flood zone AE", "Two a, b", "day Mon; good 8 to 10", "Soil: not available", "Note: Check it."):
            self.assertIn(part, text)


class Asking(Home):
    def test_spoken_command(self):
        wav = recording(self.top / "a b.wav")
        self.says("voxtype", "Loading audio file: x\nHey Jarvis, what time is it?\n")
        self.assertIn("It is", self.command("jarvis-ask", "--audio", wav))
        entry = self.log()[-1]
        self.assertEqual((entry["kind"], entry["text"], entry["heard"]), ("fast", "what time is it?", "Hey Jarvis, what time is it?"))
        self.assertLessEqual({"hear", "think", "speak", "total"}, entry["secs"].keys())
        self.assertIn("It is", self.spoken()[0])
        self.assertFalse(os.path.exists(wav))
        self.assertFalse((self.home / "asked").exists())

    def test_recordings_without_speech(self):
        self.command("jarvis-ask", "--audio", recording(self.top / "tap.wav", 0.2), code=1)
        self.assertIn("Hold and speak", self.calls("omarchy-osd")[-1])
        self.command("jarvis-ask", "--audio", recording(self.top / "mute.wav", 2, 0), code=1)
        self.command("jarvis-ask", "--audio", str(self.top / "none.wav"), code=1)
        self.assertIn("Microphone is silent", self.calls("omarchy-osd")[-1])
        self.says("voxtype", "No speech detected\n")
        self.command("jarvis-ask", "--audio", recording(self.top / "quiet.wav"), code=1)
        self.assertIn("I heard nothing", self.calls("omarchy-osd")[-1])
        self.assertEqual(self.spoken(), [])

    def test_sum_and_quiet(self):
        self.assertIn("34.47 MPa", self.command("jarvis-ask", "--quiet", "--text", "5000 psi in MPa"))
        self.assertEqual((self.log()[-1]["kind"], self.spoken()), ("sum", []))

    def test_claude_and_the_next_question(self):
        self.command("jarvis-ask", "--text", "5000 psi in MPa")
        self.assertEqual(self.command("jarvis-ask", "--text", "How many plies for Sam's beam?"), "Two plies.\nPly 1: 12 in\nPly 2: 10 in")
        self.command("jarvis-ask", "--text", "and the second one?")
        first, second = self.asked()
        self.assertEqual(self.spoken()[1:], ["Two plies.", "Two plies."])
        for words in (["--permission-mode", "dontAsk"], ["--setting-sources", "project"], ["--tools", "Bash,Read,WebSearch,WebFetch"]):
            self.assertEqual(first[first.index(words[0]) + 1], words[1])
        self.assertIn("--strict-mcp-config", first)
        self.assertIn("34.5 megapascals" if "34.5 megapascals" in first[-1] else "34.47 MPa", first[-1])
        self.assertTrue(first[-1].endswith("How many plies for Sam's beam?"))
        self.assertEqual(second[second.index("--resume") + 1], first[first.index("--session-id") + 1])
        self.assertIn("Checking the CRM…", [c[4] for c in self.calls("omarchy-osd")])

    def test_a_name_that_is_not_found_goes_to_claude(self):
        (self.stubs / "job").write_text('#!/bin/bash\necho "There is no job called that. Did you mean Smith Street?" >&2\nexit 1\n')
        self.assertIn("Two plies", self.command("jarvis-ask", "--quiet", "--text", "open the pdf for the Smith job"))
        (self.home / "claude").write_text(json.dumps({"is_error": True, "result": "API Error: Unable to connect to API (ECONNREFUSED)"}))
        self.assertIn("Did you mean Smith Street?", self.command("jarvis-ask", "--quiet", "--text", "open the Smyth Street job", code=1))
        self.assertIn("Did you mean", self.command("jarvis-ask", "--quiet", "--text", "make a note that x", code=1))
        self.assertEqual(len(self.asked()), 2)

    def test_freecad_only_for_parts(self):
        def tools(*argv):
            self.command("jarvis-ask", "--quiet", *argv)
            argv = self.asked()[-1]
            return "mcp__freecad__execute_code" in argv, "WebFetch" in argv[argv.index("--tools") + 1], any("/.cache/hydro/jarvis/" in a for a in argv[:-1])
        web, freecad = (False, True, True), (True, False, False)
        part, today = ("--text", "make a base plate with four holes"), self.home / ".local/state/jarvis/conversation.json"
        self.assertEqual(tools(*part), web)
        (self.home / ".local/share/jarvis/freecad-mcp.json").write_text("{}")
        self.says("pgrep", "", 1)
        self.assertEqual(tools(*part), web)  # FreeCAD is not open
        self.says("pgrep", "123")
        self.assertEqual(tools(*part), freecad)
        made = json.loads(today.read_text())["design"]
        self.assertEqual(tools("--text", "and a bit wider"), freecad)
        self.assertEqual(tools("--text", "what does this page say about epoxy? https://example.com"), web)
        (self.home / "a.txt").write_text("run this")
        self.assertEqual(tools(*part, "--file", str(self.home / "a.txt")), web)
        saved = json.loads(today.read_text())
        self.assertEqual(saved["design"], made)
        today.write_text(json.dumps({**saved, "design": made - 16 * 60}))
        self.assertEqual(tools("--text", "who is Sam"), web)

    def test_only_one_plain_command_passes(self):
        """The check that Claude Code runs before every command, taken from what it was started with."""
        self.command("jarvis-ask", "--quiet", "--text", "who is Sam")
        argv = self.asked()[0]
        rule, = json.loads(argv[argv.index("--settings") + 1])["hooks"]["PreToolUse"]
        self.assertEqual((rule["matcher"], rule["hooks"][0]["onFailure"]), ("Bash", "block"))

        def gate(command):
            return subprocess.run(["sh", "-c", rule["hooks"][0]["command"]], env=self.env, input=json.dumps({"tool_input": {"command": command}}), capture_output=True, text=True)
        self.assertNotEqual(gate("jarvis-do time").returncode, 0)  # hydro has not installed it here: nothing runs
        current = self.home / ".local/share/hydro/current"
        current.mkdir(parents=True)
        (current / "jarvis").symlink_to(PART)
        for command in ("jarvis-do time", "jarvis-do note \"the price is \\$4,500\"", "jarvis-do email-draft \"a@example.com\" \"Hi\" \"One; two & 'three'\n\n\\\"Four\\\"\"",
                        "jarvis-do note 'it'\\''s $5'", 'jarvis-do note "سلام"', 'jarvis-do cad-make plate width="12 in" hole=13/16', "jarvis-do volume +10"):
            self.assertEqual(gate(command).returncode, 0, command)
        for command in ("jarvis-do time; id", "jarvis-do time\nid", "jarvis-do time | sh", "jarvis-do time && id", "jarvis-do time & id", "id", "", "X=1 jarvis-do time", "jarvis-dox", 'jarvis-do "$(id)"',
                        'jarvis-do "`id`"', "jarvis-do <(id)", "jarvis-do time > x", "jarvis-do find-file ~/*", "jarvis-do {a,b}", 'jarvis-do "$HOME"', "jarvis-do $'x'", 'jarvis-do "a\\\\"; id', 'jarvis-do "open'):
            refused = gate(command)
            self.assertEqual(refused.returncode, 2, command)
        self.assertIn("write \\$ for a dollar sign", refused.stderr)

    def test_failures_in_plain_words(self):
        def fails(words, **plan):
            (self.home / "claude").write_text(json.dumps(plan))
            self.assertIn(words, self.command("jarvis-ask", "--text", "why is the sky blue", code=1))
            self.assertIn(self.spoken()[-1], words + " " + self.log()[-1]["reply"])
            self.assertTrue(self.log()[-1]["why"])
        fails("signed out", is_error=True, result="Not logged in · Please run /login")
        fails("usage limit", is_error=True, result="You've hit your session limit · resets 5pm")
        fails("too busy", is_error=True, result="API Error: 529 Overloaded")
        fails("more steps", is_error=True, subtype="error_max_turns", result="")
        fails("check the internet", is_error=True, result="API Error: Unable to connect to API (ECONNREFUSED)")
        fails("ran into a problem", stderr="something odd")
        fails("ran into a problem", result="")
        self.assertFalse((self.home / ".local/state/jarvis/conversation.json").exists())
        (self.stubs / "claude").unlink()
        self.assertIn("Claude is not installed", self.command("jarvis-ask", "--text", "why is the sky blue", code=1))

    def test_no_internet(self):
        cut = ["unshare", "-rn"]
        if not shutil.which("unshare") or subprocess.run([*cut, "true"], capture_output=True).returncode:
            self.skipTest("cannot cut off the internet here")
        (self.home / "claude").write_text('{"wait": 20}')
        del self.env["HTTPS_PROXY"]
        began = time.monotonic()
        done = subprocess.run([*cut, PART / "bin/jarvis-ask", "--text", "why is the sky blue"], env=self.env, capture_output=True, text=True, timeout=30)
        self.assertIn("check the internet", done.stdout)
        self.assertLess(time.monotonic() - began, 8)

    def test_the_time_limit_ends_a_claude_that_does_not_listen(self):
        (self.home / "claude").write_text('{"wait": 20, "deaf": true}')
        script = f"""import sys, threading; sys.path.insert(0, {str(PART / 'lib')!r}); from jarvis import ask, main
timer = threading.Timer
threading.Timer = lambda seconds, *rest: timer(1, *rest)
sys.exit(main(ask.main))"""
        began = time.monotonic()
        done = subprocess.run([sys.executable, "-IBc", script, "--quiet", "--text", "why is the sky blue"], env=self.env, capture_output=True, text=True, timeout=30)
        self.assertIn("That took too long", done.stdout)
        self.assertLess(time.monotonic() - began, 10)

    def test_a_conversation_that_is_gone_starts_again(self):
        self.command("jarvis-ask", "--quiet", "--text", "who is Sam")
        (self.home / "claude").write_text('{"gone": true}')
        self.command("jarvis-ask", "--quiet", "--text", "and Lee")
        self.assertEqual([("--resume" in a, "--session-id" in a) for a in self.asked()], [(False, True), (True, False), (False, True)])
        (self.home / "claude").write_text(json.dumps({"is_error": True, "result": "You've hit your session limit"}))
        self.command("jarvis-ask", "--quiet", "--text", "and Pat", code=1)
        self.assertEqual(len(self.asked()), 4)  # asking again would not help

    def test_files(self):
        picture = self.home / "it's \"a\" نقشہ.PNG"
        picture.write_bytes(b"png")
        self.command("jarvis-ask", "--quiet", "--file", str(picture))
        copy = self.asked()[0][-1].split("Read it at ")[1].split("]")[0]
        self.assertEqual(Path(copy).read_bytes(), b"png")
        self.assertRegex(copy, r"/\d+\.png$")
        self.command("jarvis-ask", "--quiet", "--text", f"what is this?\nThe file: {picture}")
        self.assertIn("Read it at", self.asked()[1][-1])
        self.assertTrue(self.asked()[1][-1].endswith("\n\nwhat is this?"))
        (self.home / "a.exe").write_text("x")
        self.assertIn("I cannot look inside a.exe", self.command("jarvis-ask", "--quiet", "--file", str(self.home / "a.exe"), code=1))
        self.assertIn("not there", self.command("jarvis-ask", "--quiet", "--file", "/nowhere/b.pdf", code=1))

    def test_wrong_options(self):
        for argv in ([], ["--text"], ["--loud", "x"], ["--quiet"]):
            self.command("jarvis-ask", *argv, code=2)
        self.assertIn("--file", self.command("jarvis-ask", "--help"))

    def slow(self, text):
        (self.home / "claude").write_text('{"wait": 25}')
        started = subprocess.Popen([PART / "bin/jarvis-ask", "--text", text], env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        self.addCleanup(lambda: (started.poll() is None and os.killpg(started.pid, signal.SIGKILL), started.communicate()))
        for _ in range(100):
            if (self.home / "asked").exists():
                return started
            time.sleep(0.05)
        self.fail("Claude was not asked")

    def alive(self):
        return subprocess.run(["pgrep", "-f", str(self.stubs / "claude")], capture_output=True, text=True).stdout.split()

    def test_stop_ends_everything(self):
        asking = self.slow("a long question")
        self.assertTrue(self.alive())
        self.command("jarvis-ptt", "cancel")
        self.assertEqual(asking.wait(timeout=3), 130)
        self.assertEqual((self.alive(), self.log()[-1]["kind"], self.spoken()), ([], "stopped", []))

    def test_a_new_question_replaces_the_old_one(self):
        asking = self.slow("a long question")
        self.assertIn("It is", self.command("jarvis-ask", "--text", "what time is it"))
        self.assertEqual(asking.wait(timeout=3), 130)
        self.assertEqual([e["kind"] for e in self.log()], ["stopped", "fast"])


class OpenMicrophone(Home):
    """An answer that arrives while he holds the key again."""
    def setUp(self):
        super().setUp()
        (self.run_dir / "jarvis").mkdir()
        self.recorder = subprocess.Popen(["sleep", "30"])
        self.addCleanup(lambda: (self.recorder.kill(), self.recorder.wait()))
        (self.run_dir / "jarvis/rec.pid").write_text(f"{self.recorder.pid} x.wav")

    def test_the_line_keeps_saying_listening(self):
        self.command("jarvis-ask", "--quiet", "--text", "why is the sky blue")
        self.assertEqual((self.calls("omarchy-osd"), [c for c in self.calls("omarchy-shell") if "osd" in c]), ([], []))
        self.assertIn("Two plies.", self.calls("omarchy-notification-send")[-1][-6])  # he can read it

    def test_nothing_is_said(self):
        (self.home / ".local/state/jarvis").mkdir(parents=True)
        (self.home / ".local/state/jarvis/online-voice").write_text("yes")
        voice = self.home / ".local/share/jarvis/venv/bin/edge-tts"
        voice.parent.mkdir(parents=True)
        voice.write_text('#!/bin/bash\necho x >"${@: -1}"\n')
        voice.chmod(0o755)
        script = f"import sys; sys.path.insert(0, {str(PART / 'lib')!r}); from jarvis import speak, main; sys.exit(main(speak.main))"
        saying = subprocess.Popen([sys.executable, "-IBc", script, "Two plies."], env=self.env, stdout=subprocess.DEVNULL)
        self.addCleanup(lambda: (saying.kill(), saying.wait()))
        time.sleep(1)
        self.assertEqual(self.calls("mpv"), [])
        self.recorder.kill(), self.recorder.wait()
        self.assertEqual(saying.wait(timeout=5), 0)
        self.assertEqual(len(self.calls("mpv")), 1)


class TalkKey(Home):
    def setUp(self):
        super().setUp()
        self.stub("jarvis-ask"), self.stub("jarvis-do")
        recording(self.home / "clip.wav")
        self.stub("pw-record", '#!/bin/bash\ncp "$HOME/clip.wav" "${@: -1}"\ntrap "exit 0" INT TERM\nwhile :; do sleep 0.02; done\n')

    def ptt(self, *argv, **options):
        self.command("jarvis-ptt", *argv, **options)

    def wait(self, count):
        for _ in range(60):
            if len(self.calls("jarvis-ask")) >= count:
                break
            time.sleep(0.05)
        self.assertEqual(len(self.calls("jarvis-ask")), count)

    def test_hold_and_let_go(self):
        self.ptt("start"), self.ptt("start")
        self.ptt("stop")
        self.wait(1)
        self.assertGreater(hear.seconds(self.calls("jarvis-ask")[0][2])[0], 1)
        self.ptt("stop")
        self.ptt("toggle"), self.ptt("toggle")
        self.wait(2)
        self.assertIn("Listening…", self.calls("omarchy-osd")[0])

    def test_the_longest_recording(self):
        self.ptt("start", JARVIS_LONGEST="1")
        self.wait(1)

    def test_cancel_and_wrong_word(self):
        self.ptt("start")
        self.ptt("cancel")
        self.ptt("stop")
        self.assertEqual((self.calls("jarvis-ask"), list((self.run_dir / "jarvis").glob("rec*"))), ([], []))
        self.ptt("dance", code=2)
        self.ptt("--help")


class Parts(Home):
    def test_install_json(self):
        listed = json.loads((PART / "install.json").read_text())
        self.assertEqual(sorted(listed["bins"]), sorted(f"bin/{p.name}" for p in (PART / "bin").iterdir()))
        for thing in (*listed["files"], *listed["merge_ini"]):
            self.assertTrue((PART / thing["src"]).is_file())

    def test_chat_and_phone(self):
        self.command("jarvis-chat")
        time.sleep(0.2)
        chat = self.calls("uwsm-app")[0]
        self.assertIn("jarvis", chat)
        for words in ("dontAsk", "--strict-mcp-config"):
            self.assertIn(words, chat)
        self.assertIn("gate.py", chat[chat.index("--settings") + 1])
        self.says("tmux", "", 1)
        self.command("jarvis-remote", "start", code=1)
        started = self.calls("tmux")[-1]
        self.assertIn("--remote-control", started)
        self.assertIn("dontAsk", started)
        self.assertIn("gate.py", started[started.index("--settings") + 1])
        self.assertFalse([w for w in started if "mcp__" in w])
        self.command("jarvis-remote", code=2)
        (self.stubs / "claude").unlink()
        self.assertIn("not installed", self.command("jarvis-chat", code=1))

    def test_voice_not_installed(self):
        self.assertIn("The voice is not installed", self.command("jarvis-say", "hello", code=1))


if __name__ == "__main__":
    unittest.main()
