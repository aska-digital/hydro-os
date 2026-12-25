"""apply and undo on whole home folders, with Omarchy's real settings and a stand-in for Hyprland."""
import json, os, re, shutil, subprocess, sys, time, unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest import mock
from support import FOREIGN, ROOT, HomeTest, needs_omarchy
import hydro

# Runs hydro and pulls the plug right after the given number of files changed place.
CUT_SHORT = """
import os, signal, sys
sys.path.insert(0, sys.argv[1])
import hydro
real, left = os.replace, [int(sys.argv[2])]
def replace(*names):
    real(*names)
    left[0] -= 1
    left[0] or os.kill(os.getpid(), signal.SIGKILL)
os.replace = replace
sys.exit(hydro.main(sys.argv[3:]))
"""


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

    def bar(self, change=None):
        """The widgets on the bar, after the change to its file if one is given."""
        path = self.home / ".config/omarchy/shell.json"
        if change:
            path.write_text(change(path.read_text()))
        return re.findall(r'"id": "((?:hydro|omarchy)\.(?:home|apps|menu|workspaces))"', path.read_text())

    def test_undo_takes_our_widgets_off_a_bar_changed_since(self):
        self.stock_home()
        files = self.files()
        self.hydro("apply")
        self.assertEqual(self.bar(lambda text: text.replace("dddd HH:mm", "HH:mm")), ["hydro.home", "hydro.apps"])
        self.assertIn("Everything is back", self.hydro("undo"))
        self.assertEqual(self.bar(), ["omarchy.menu", "omarchy.workspaces"])
        self.bar(lambda text: text.replace('"HH:mm"', '"dddd HH:mm"'))  # his own change was still there
        self.assertUntouched(files)

    def test_undo_keeps_the_old_versions_until_all_are_back(self):
        self.todays_home()
        files, keys = self.files(), set(self.binds())
        self.hydro("apply")
        ours = self.conf("bindings.lua")
        (self.home / ".config/hypr/bindings.lua").write_text(ours + "-- mine\n")
        self.bar(lambda text: "{ broken " + text)
        says = self.hydro("undo")
        for name in ("shell.json", "bindings.lua", "~/.local/state/hydro/undo/"):
            self.assertIn(name, says)
        self.assertTrue((self.home / ".config/omarchy/plugins/hydro.home").is_dir(), "the bar still names it")
        self.assertIn(("Q+SUPER", "press"), self.binds())
        self.assertIn("Nothing was put back", self.hydro("undo", ok=1))
        (self.home / ".config/hypr/bindings.lua").write_text(ours)
        self.bar(lambda text: text.replace("{ broken ", ""))
        self.assertIn("Everything is back", self.hydro("undo"))
        self.assertUntouched(files)
        self.assertEqual(set(self.binds()), keys)

    def cut_short(self, after, *args):
        done = subprocess.run([sys.executable, "-B", "-c", CUT_SHORT, ROOT / "lib", str(after), *args, "--home", self.home],
                              env=self.env, capture_output=True, text=True)
        return done.returncode < 0

    def test_a_power_cut_leaves_working_keys_and_a_way_back_and_on(self):
        self.todays_home()
        files, keys = self.files(), set(self.binds())
        self.hydro("apply")
        done, last = self.files(), 1 + len(json.loads(next((self.home / ".local/state/hydro/undo").glob("*/manifest.json")).read_text())["rows"])
        self.hydro("undo")
        saved = sum(name in files for name in done if done[name] != files.get(name))
        for after in (saved + 30, *range(saved + last - 6, saved + last)):  # the last ones are the keys and the bar
            with self.subTest(after=after):
                self.assertTrue(self.cut_short(after, "apply"))
                self.assertEqual(keys - set(self.binds()), set())
                if after % 2:
                    self.hydro("apply")
                    self.assertUntouched(done)
                self.assertIn("Everything is back", self.hydro("undo"))
                self.assertUntouched(files)
        self.hydro("apply")
        for _ in range(4):
            self.assertTrue(self.cut_short(1, "undo"))
            self.assertEqual(keys - set(self.binds()), set())
        self.assertIn("Everything is back", self.hydro("undo"))
        self.assertUntouched(files)

    def test_closing_the_terminal_puts_everything_back(self):
        self.stock_home()
        files = self.files()
        text = (self.stubs / "hyprctl").read_text()
        self.stub("hyprctl", text.replace("  clients)", '  reload) [[ -e $HOME/calls-hup ]] || { touch "$HOME/calls-hup"; kill -HUP $PPID; } ;;\n  clients)'))
        self.assertIn("put back as it was", self.hydro("apply", live=True, ok=1))
        (self.home / "calls-hup").unlink()
        self.assertUntouched(files)

    def test_the_first_undo_step_always_goes_back_to_before_hydro(self):
        self.todays_home()
        files = self.files()
        self.hydro("apply")
        for switch in ("on", "off", "on", "off", "on", "off"):
            self.hydro("advanced", switch)
            if switch == "on":  # Omarchy's own "refresh" is not somebody's edit
                shutil.copy("/etc/skel/.config/hypr/hyprland.lua", self.home / ".config/hypr")
        for step in range(5):
            self.assertIn("the last one to before hydro" if step < 4 else "Everything is back", self.hydro("undo"))
        self.assertUntouched(files)
        self.assertIn("nothing to undo", self.hydro("undo", ok=1))
        self.assertFalse((self.home / ".local/share/hydro").exists())

    def test_the_last_steps_are_tried_again(self):
        self.stock_home()
        self.stub("omarchy-shell", "#!/bin/bash\necho 'the shell is not running' >&2; exit 1\n")
        self.assertIn("One last step did not work", self.hydro("apply", live=True))
        self.assertTrue((self.home / ".cache/tmp").is_dir())
        self.stub("omarchy-shell")
        self.assertIn("Finishing the last apply", self.hydro("apply", live=True))
        self.assertIn("omarchy-shell shell rescanPlugins", self.calls())
        self.assertIn("Nothing to do", self.hydro("apply", live=True))
        self.assertIn("Everything is back", self.hydro("undo", live=True))

    def test_a_bar_he_changed_back_stays_his(self):
        self.stock_home()
        self.hydro("apply")
        self.bar(lambda text: text.replace("hydro.apps", "omarchy.workspaces"))
        for _ in range(2):
            self.assertIn("Kept your own bar, without hydro.apps", self.hydro("apply"))
            self.assertEqual(self.bar(), ["hydro.home", "omarchy.workspaces"])
        shutil.copy("/etc/skel/.config/omarchy/shell.json", self.home / ".config/omarchy")  # a reset is not his choice
        self.hydro("apply")
        self.assertEqual(self.bar(), ["hydro.home", "hydro.apps"])

    def test_choices_that_make_way_are_named(self):
        self.stock_home()
        (self.home / ".config/mimeapps.list").write_text("[Default Applications]\napplication/pdf=com.github.xournalpp.xournalpp.desktop\n")
        self.assertIn("application/pdf was com.github.xournalpp.xournalpp.desktop, now org.gnome.Evince.desktop", self.hydro("apply"))
        self.assertNotIn("application/pdf", self.hydro("plan"))

    def test_dialogs_stay_small(self):
        """Hyprland floats dialogs by itself; every rule of ours that enlarges must pass those by."""
        self.stock_home()
        self.hydro("apply")
        done = subprocess.run(["lua", ROOT / "lib/load-config.lua", self.home / ".config/hypr/hyprland.lua"], env=self.env, capture_output=True, text=True)
        rules = [line.split("\t")[1] for line in done.stdout.splitlines() if line.startswith("rule\t") and "/hypr/hydro/" in line]
        large = [rule for rule in rules if "maximize=true" in rule]
        self.assertGreater(len(large), 10)
        for rule in large:
            self.assertRegex(rule, r"match=\{class=.*,float=false\}")

    def test_full_menu_needs_the_menu_file_hydro_made(self):
        self.stock_home()
        self.hydro("apply")
        menu = self.home / ".config/omarchy/extensions/omarchy-menu.jsonc"
        menu.write_text(menu.read_text().replace('"label": "Quotes"', '"label": "My quotes"'))
        files = self.files()
        self.assertIn("is not the one hydro made", self.hydro("advanced", "on", ok=1))
        self.assertUntouched(files)
        self.assertFalse((self.home / ".local/state/hydro/advanced").exists())

    # ---- in this process, so that things can go wrong at the right moment

    def here(self, *args, ok=0):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(out), mock.patch.dict(os.environ, self.env), mock.patch.object(sys.stdout, "reconfigure", create=True):
            self.assertEqual(hydro.main([*args, "--home", str(self.home)]), ok, out.getvalue())
        return out.getvalue()

    def test_no_room_or_no_right_to_write_is_found_out_first(self):
        self.stock_home()
        files = self.files()
        with mock.patch.object(hydro.shutil, "disk_usage", return_value=mock.Mock(free=9 << 20)):
            self.assertIn("only 9 MB of disk space", self.here("apply", ok=1))
        folder = self.home / ".config/omarchy"
        folder.chmod(0o555)
        self.addCleanup(folder.chmod, 0o755)
        self.assertIn("may not write in ~/.config/omarchy.", self.hydro("apply", ok=1))
        self.assertUntouched(files)

    def test_one_file_that_cannot_be_put_back_does_not_stop_the_rest(self):
        self.stock_home()
        files, put = self.files(), hydro.put

        def full(path, thing):
            if path in (self.home / ".config/environment.d/50-hydro.conf", self.home / ".config/omarchy/shell.json"):
                raise OSError(28, "No space left on device")
            put(path, thing)
        with mock.patch.object(hydro, "put", full):
            self.assertIn("Everything was put back", self.here("apply", ok=1))
        self.assertUntouched(files)
        self.here("apply")
        with mock.patch.object(hydro, "put", full):
            says = self.here("undo")
        self.assertIn("~/.config/environment.d/50-hydro.conf: No space left on device", says)
        self.assertNotIn("Traceback", says)
        self.assertFalse((self.home / ".config/hypr/hydro").exists())
        self.assertTrue((self.home / ".config/omarchy/plugins/hydro.home").is_dir())
        self.assertIn("Everything is back", self.here("undo"))
        self.assertUntouched(files)

    def test_what_another_program_writes_meanwhile_is_not_lost(self):
        self.stock_home()
        copy, times = hydro.copy_release, []
        theirs = self.home / ".config/mimeapps.list"

        def busy(home, plan):
            copy(home, plan)
            times.append(1)
            if len(times) <= often:
                theirs.write_text(f"[Default Applications]\ntext/html=their{len(times)}.desktop\n")
        with mock.patch.object(hydro, "copy_release", busy):
            often = 9
            files = self.files()
            self.assertIn("another program keeps writing ~/.config/mimeapps.list", self.here("apply", ok=1))
            files[".config/mimeapps.list"] = theirs.read_bytes()
            self.assertUntouched(files)
            times, often = [], 1
            self.here("apply")
        self.assertIn("text/html=their1.desktop\n", theirs.read_text())
        self.assertIn("application/pdf=org.gnome.Evince.desktop\n", theirs.read_text())

    def test_a_damaged_undo_step_is_passed_over(self):
        self.stock_home()
        self.hydro("apply")
        next((self.home / ".local/state/hydro/undo").glob("*/manifest.json")).write_text("")
        self.assertIn("nothing to undo", self.hydro("undo", ok=1))
        self.hydro("advanced", "on")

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
