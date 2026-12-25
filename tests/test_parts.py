"""What can be checked anywhere, also without Omarchy: the parts lists and the merging."""
import json, re, shutil, subprocess, unittest
from support import ROOT, HomeTest
import hydro


class Parts(unittest.TestCase):
    def test_every_parts_list_is_right(self):
        found = hydro.parts(ROOT)
        self.assertIn(ROOT, found)
        dests = {}
        for part in found:
            manifest = json.loads((part / "install.json").read_text())
            with self.subTest(part=part.name):
                self.assertEqual(hydro.manifest_problems(part, manifest), [])
            for row in manifest.get("files", []) + manifest.get("dirs", []) + manifest.get("generate", []):
                self.assertNotIn(row["dest"], [] if row in manifest.get("dirs", []) else dests, f"{part.name} and another part")
                dests[row["dest"]] = part.name

    def test_wrong_lists_are_explained(self):
        for manifest, says in (([], "not valid JSON"), ({"filez": []}, 'unknown entry "filez"'),
                               ({"bins": ["bin/nothing"]}, "bin/nothing is missing"),
                               ({"files": [{"src": "VERSION"}]}, "need exactly: dest, src"),
                               ({"files": [{"src": "VERSION", "dest": "/etc/x"}]}, "must start with ~/"),
                               ({"files": [{"src": "docs", "dest": "~/x"}]}, "belongs in dirs"),
                               ({"after": ["ls -l"]}, "list of words"), ({"bar": {}}, "bar needs")):
            self.assertIn(says, "; ".join(hydro.manifest_problems(ROOT, manifest)))

    def test_apps(self):
        apps = json.loads((ROOT / "apps.json").read_text())["apps"]
        for field in ("id", "name", "class"):
            values = [a[field] for a in apps]
            self.assertEqual(len(values), len(set(values)), field)
        keys = [k for a in apps for k in a["keys"]]
        self.assertEqual(len(keys), len(set(keys)))
        for app in apps:
            re.compile(app["class"])
            self.assertTrue(app["command"] and all(isinstance(w, str) for w in app["command"]), app["id"])

    def test_scripts_parse(self):
        for file in [*ROOT.glob("scripts/*.sh"), ROOT / "bin/hydro", ROOT / "bin/gmail-mailto", ROOT / "root/setup.sh"]:
            self.assertEqual(subprocess.run(["bash", "-n", file]).returncode, 0, file)

    def test_old_scripts_refuse(self):
        for name in ("apply-hyprland-block.sh", "apply-simple-desktop.sh"):
            done = subprocess.run([ROOT / "scripts" / name, "x"], capture_output=True, text=True)
            self.assertEqual(done.returncode, 1)
            self.assertIn("hydro apply", done.stdout + done.stderr)


class Merging(unittest.TestCase):
    def test_ini_keeps_other_lines_and_later_choices(self):
        text = "# mine\n[A]\nx=1\n\n[B]\ny=2\n"
        wanted = {"A": {"x": "9", "z": "3"}, "C": {"q": "4"}}
        new, kept = hydro.set_ini(text, wanted, {})
        self.assertEqual((new, kept), ("# mine\n[A]\nx=9\nz=3\n\n[B]\ny=2\n\n[C]\nq=4\n", []))
        self.assertEqual(hydro.set_ini(new, wanted, wanted), (new, []))
        theirs = new.replace("x=9", "x=7")
        self.assertEqual(hydro.set_ini(theirs, wanted, wanted), (theirs, ["x"]))

    def test_ini_without_sections(self):
        self.assertEqual(hydro.set_ini("[S]\na=1\n", {"": {"K": '"v"'}}, {})[0], 'K="v"\n[S]\na=1\n')
        self.assertEqual(hydro.set_ini(None, {"": {"K": "v"}}, {})[0], "K=v\n")

    def test_bar_swap_touches_nothing_else(self):
        text = '{ "bar": {"layout": {"left": [ {"id": "a", "n": 1.50} ], "right": [{"id":"b"}]}},\n  "x":   1 }\n'
        new, missing = hydro.swap_widgets(text, {"a": "c", "nope": "d"})
        self.assertEqual((new, missing), (text.replace('"a"', '"c"'), ["nope"]))
        self.assertEqual(hydro.swap_widgets(new, {"a": "c"}), (new, []))

    def test_other_lines_inside_our_old_block_survive(self):
        text = "a\n\n-- >>> k >>>\none\nTHEIRS\ntwo\n-- <<< k <<<\n\nb\n"
        self.assertEqual(hydro.without_old_blocks(text, {"k": ["one", "two"]}), "a\n\nTHEIRS\n\nb\n")


@unittest.skipUnless(shutil.which("jq"), "needs jq")
class Open(HomeTest):
    def test_jumps_to_the_last_used_window(self):
        self.windows(("0xa", "chromium", 3), ("0xb", "chromium", 1), ("0xc", "foot", 0))
        self.hydro("open", "chromium")
        self.assertEqual(self.calls(), ['hyprctl dispatch hl.dsp.focus({ window = "address:0xb" })'])

    def test_starts_once_however_often_it_is_pressed(self):
        self.stub("omarchy-launch-webapp")
        self.hydro("open", "WhatsApp"), self.hydro("open", "whatsapp")
        for _ in range(20):
            if self.calls(): break
            subprocess.run(["sleep", "0.05"])
        self.assertEqual(len([c for c in self.calls() if "whatsapp" in c]), 1, self.calls())

    def test_wrong_or_hostile_names(self):
        for name in ("nosuchapp", '"; touch x; "', "واٹس ایپ", "$(touch x)"):
            self.assertIn("There is no app called", self.hydro("open", name, ok=2))
        self.assertFalse((self.home / "x").exists())

    def test_says_when_the_program_is_missing_or_fails(self):
        (self.stubs / "quotes").unlink()
        self.assertIn("is not installed", self.hydro("open", "quotes", ok=1))
        self.stub("quotes", "#!/bin/bash\necho details\necho 'The engine is missing.' >&2; exit 3\n")
        self.assertIn("The engine is missing.", self.hydro("open", "quotes", ok=1))


if __name__ == "__main__":
    unittest.main()
