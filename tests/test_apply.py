"""apply and undo on whole home folders, with Omarchy's real settings and a stand-in for Hyprland."""
import re, shutil, subprocess, time, unittest
from support import FOREIGN, ROOT, HomeTest, needs_omarchy


@needs_omarchy
class Apply(HomeTest):
    def conf(self, name):
        return (self.home / ".config/hypr" / name).read_text()

    def test_todays_laptop_keeps_every_key_and_every_foreign_line(self):
        self.todays_home()
        before, files = self.binds(), self.files()
        self.assertGreater(len(before), 55)
        self.assertIn("Done. The desktop answers to", self.hydro("apply", live=True))
        after = self.binds()
        self.assertEqual(set(before) - set(after), set())
        for keys in (("F10", "press"), ("F10+SUPER", "press"), ("7+SUPER", "press"), ("8+SUPER", "press")):
            self.assertEqual(after[keys], before[keys])
        for name, lines in FOREIGN.items():
            for line in lines.splitlines():
                if line and "simple-keys" not in line:
                    self.assertIn(line + "\n", self.conf(name))
        everything = "".join(self.conf(n) for n in ("hyprland.lua", "bindings.lua", "input.lua", "autostart.lua"))
        self.assertNotRegex(everything, r">>> (simple-\w+|rhino-crm)|<<< (simple-\w+|rhino-crm)")
        self.assertEqual(everything.count(">>> hydro >>>"), 1)
        self.assertIn("Nothing to do", self.hydro("apply", live=True))
        self.assertIn("Everything is back", self.hydro("undo", live=True))
        self.assertUntouched(files)
        self.assertIn("nothing to undo", self.hydro("undo", live=True, ok=1))

    def test_new_omarchy_account(self):
        self.stock_home()
        files = self.files()
        self.assertIn("hydro apply would make", self.hydro("plan", live=True))
        self.assertUntouched(files)  # plan only looks
        self.assertNotIn("Kept", self.hydro("apply", live=True))
        self.assertIn(("SPACE+SUPER", "press"), self.binds())
        self.assertIn("Nothing to do", self.hydro("apply", live=True))
        self.hydro("undo", live=True)
        self.assertUntouched(files)

    def test_undo_leaves_and_names_what_was_edited_since(self):
        self.stock_home()
        self.hydro("apply")
        edited = self.home / ".config/environment.d/50-hydro.conf"
        edited.write_text("MINE=1\n")
        self.assertIn("50-hydro.conf", self.hydro("undo"))
        self.assertEqual(edited.read_text(), "MINE=1\n")
        self.assertFalse((self.home / ".local/bin/hydro").is_symlink())

    def test_edited_file_survives_the_next_apply(self):
        self.stock_home()
        self.hydro("apply")
        edited = self.home / ".config/environment.d/50-hydro.conf"
        edited.write_text("MINE=1\n")
        self.assertIn("you changed it", self.hydro("apply"))
        self.assertEqual(edited.read_text(), "MINE=1\n")

    def test_files_that_are_not_ours_are_kept(self):
        self.stock_home()
        theirs = self.home / ".local/bin/gmail-mailto"
        theirs.write_text("#!/bin/sh\n# theirs\n")
        self.assertIn("is not ours", self.hydro("apply"))
        self.assertIn("theirs", theirs.read_text())

    def changed_copy(self, file, extra):
        copy = self.home.parent / f"repo {time.monotonic_ns()}"
        shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(".git", "tests", "__pycache__"))
        with open(copy / file, "a") as f:
            f.write(extra)
        return copy

    def test_a_mistake_never_goes_live(self):
        self.stock_home()
        files = self.files()
        for extra, says in (("this is not lua", "mistake in the desktop settings"),
                            ('hl.config({ input = { kb_layoutt = "us" } })', "no option input.kb_layoutt"),
                            ('o.bind("SUPER + W", "Twice", "omacalc")', "Super + W is set 2 times"),
                            ('o.bind("SUPER + F12", "X", "no-such-program")', "which is not installed")):
            with self.subTest(says):
                copy = self.changed_copy("hypr/keys.lua", extra + "\n")
                self.assertIn(says, self.hydro("apply", root=copy, ok=1))
                self.assertUntouched(files)

    def test_what_only_the_desktop_refuses_is_rolled_back(self):
        self.stock_home()
        files = self.files()
        # The stand-in starts to complain when the desktop is reloaded, as Hyprland does.
        text = (self.stubs / "hyprctl").read_text()
        self.stub("hyprctl", text.replace("  clients)", '  reload) echo "keys.lua:3: refused" > "$HOME/refuses" ;;\n  clients)'))
        says = self.hydro("apply", live=True, ok=1)
        self.assertIn("did not accept", says)
        self.assertIn("put back as it was", says)
        (self.home / "refuses").unlink()
        self.assertUntouched(files)

    def test_broken_keys_file_leaves_omarchys_own_keys(self):
        self.stock_home()
        self.hydro("apply", live=True)
        folder = self.home / ".config/hypr/hydro"
        (folder / "windows.lua").write_text('error("oops")\n')
        self.assertIn("windows.lua line 1: oops", self.hydro("check", live=True))
        with open(folder / "keys.lua", "a") as f:
            f.write("this is not lua\n")
        done = subprocess.run(["lua", ROOT / "lib/load-config.lua", self.home / ".config/hypr/hyprland.lua"],
                              env=self.env, capture_output=True, text=True)
        self.assertNotIn("hydro open whatsapp\tWhatsApp", done.stdout)
        self.assertTrue(re.search(r"^bind\tSUPER ?\+ ?RETURN\tpress", done.stdout, re.M), "Omarchy's terminal key")
        self.assertTrue("The desktop keys did not load" in done.stdout, "the person is told")
        self.assertIn("Run: hydro apply", self.hydro("check", live=True))
        self.assertIn("Replaced ~/.config/hypr/hydro/keys.lua", self.hydro("apply", live=True))  # the way out
        self.assertNotIn("this is not lua", self.conf("hydro/keys.lua"))

    def test_settings_that_cannot_be_read(self):
        self.assertIn("omarchy refresh hyprland", self.hydro("apply", ok=1))
        self.stock_home()
        (self.home / ".config/omarchy/shell.json").write_text("{ broken")
        self.assertIn("The bar was left alone", self.hydro("apply"))

    def test_advanced_mode(self):
        self.stock_home()
        self.hydro("apply")
        self.hydro("advanced", "on")
        self.assertIn("All of Omarchy's menu", self.hydro("keys"))
        self.hydro("advanced", "off")
        self.assertNotIn("All of Omarchy's menu", self.hydro("keys"))
        self.hydro("advanced", "on")
        self.hydro("undo")
        self.assertNotIn("All of Omarchy's menu", self.hydro("keys"))

    def test_the_installed_copy_does_not_need_the_checkout(self):
        self.stock_home()
        copy = self.changed_copy("VERSION", "")
        self.hydro("apply", root=copy)
        shutil.rmtree(copy)
        installed = self.home / ".local/share/hydro/current"
        self.assertIn("Super + W", self.hydro("keys", root=installed))
        self.assertIn("Nothing to do", self.hydro("apply", "--installed", root=installed))
        self.assertIn("Everything is back", self.hydro("undo", root=installed))

    def test_wrong_input(self):
        for args in (["nonsense"], ["apply", "extra"], ["advanced"], ["advanced", "maybe"], ["plan", "--home", "/nowhere"]):
            self.assertIn("hydro does not understand", self.hydro(*args, ok=2))
        self.assertIn("hydro apply", self.hydro())

    def test_key_card_is_up_to_date(self):
        self.stock_home()
        self.hydro("apply")
        self.assertEqual(self.hydro("keys", "--markdown"), (ROOT / "docs/key-card.md").read_text(),
                         "run: tests/key-card.sh")


@needs_omarchy
@unittest.skipUnless(shutil.which("xkbcli"), "needs xkbcli")
class Keyboard(HomeTest):
    def test_both_shifts_and_both_alts(self):
        text = (ROOT / "hypr/input.lua").read_text()
        layout, options = (re.search(rf'{k} = "([^"]+)"', text)[1] for k in ("kb_layout", "kb_options"))
        keymap = subprocess.run(["xkbcli", "compile-keymap", "--layout", layout, "--options", options],
                                capture_output=True, text=True, check=True).stdout
        def symbols(key):
            return re.search(rf"key <{key}>\s*\{{(.*?)\}};", keymap, re.S)[1]
        for key, holds in (("LFSH", "Shift_L"), ("RTSH", "Shift_R")):
            self.assertIn(holds, symbols(key))
            self.assertIn("Caps_Lock", symbols(key))
        self.assertIn("Menu", symbols("CAPS"))
        self.assertIn("ISO_Prev_Group", symbols("LALT"))
        self.assertIn("ISO_Next_Group", symbols("RALT"))


if __name__ == "__main__":
    unittest.main()
