"""hydro check: says what a person needs to know, in both forms, and never changes anything."""
import contextlib, io, json, shutil, unittest
from unittest import mock
from support import HomeTest, needs_omarchy
import check, hydro


@needs_omarchy
class Check(HomeTest):
    def found(self):
        rows = json.loads(self.hydro("check", "--json", live=True))
        self.assertEqual(set(rows), {"ok", "say", "attention", "good_to_know", "fine"})
        self.assertEqual(rows["ok"], not rows["attention"])
        for row in rows["attention"] + rows["good_to_know"]:
            self.assertNotIn("Could not look", row["text"])
            self.assertTrue(row["fix"], row)
        return rows, {row["id"]: row["text"] for row in rows["attention"] + rows["good_to_know"]}

    def test_a_healthy_desktop(self):
        self.stock_home()
        self.assertIn("not been set up", self.found()[1]["setup"])
        self.hydro("apply")
        files = self.files()
        rows, by_id = self.found()
        self.assertFalse({"setup", "keys", "settings", "reload", "phone", "services", "links", "launchers"} & set(by_id), by_id)
        self.assertRegex(" ".join(rows["fine"]), r"\d+ keys work")
        self.assertUntouched(files)

    def test_what_is_wrong_is_named(self):
        self.stock_home()
        self.hydro("apply")
        (self.home / ".local/bin/old tool").symlink_to("/nowhere")
        (self.home / ".local/share/applications/gone.desktop").write_text("[Desktop Entry]\nType=Application\nName=گم شدہ\nExec=no-such-program %f\n")
        self.stub("systemctl", '#!/bin/bash\n[[ $* == *is-active* ]] && echo active\n[[ $* == "--user --failed"* ]] && echo "sync.service loaded failed failed Sync"\ntrue\n')
        self.stub("tmux", "#!/bin/bash\necho ' Remote Control disconnected '\n")
        rows, by_id = self.found()
        self.assertIn("old tool", by_id["links"])
        self.assertIn("گم شدہ", by_id["launchers"])
        self.assertIn("sync.service", by_id["services"])
        self.assertIn("signed out", by_id["phone"])
        self.assertIn("need attention", rows["say"])

    def test_a_reset_is_named_with_what_to_do(self):
        self.todays_home()
        self.hydro("apply")
        bar = self.home / ".config/omarchy/shell.json"
        shutil.copy("/etc/skel/.config/hypr/hyprland.lua", self.home / ".config/hypr")
        shutil.copy("/etc/skel/.config/omarchy/shell.json", bar)
        rows, by_id = self.found()
        self.assertEqual([(r["id"], r["fix"]) for r in rows["attention"] if r["id"] in ("reset", "keys", "reload", "bar")],
                         [("reset", "Run: hydro apply"), ("bar", "Run: hydro apply")])
        self.assertIn("Omarchy's own keys", by_id["reset"])
        self.hydro("apply")
        self.assertFalse({"reset", "bar", "keys"} & set(self.found()[1]))
        bar.write_text(bar.read_text().replace("hydro.home", "omarchy.menu").replace("hydro.apps", "omarchy.workspaces").replace("dddd HH:mm", "HH:mm"))
        self.assertNotIn("bar", self.found()[1], "his own bar is not a fault")

    def test_two_apps_on_one_screen_are_reported(self):
        self.stock_home()
        with open(self.home / ".config/hypr/hyprland.lua", "a") as f:
            f.write('o.window("^chrome-helm\\\\.localhost__-Default$", { workspace = "4 silent" })\n')
        self.hydro("apply")
        self.assertRegex(self.found()[1]["screens"], "Meet.*screen 4|screen 4.*Meet")

    def test_notify_is_silent_when_all_is_well(self):
        for bad, sent in (([], 0), ([{"id": "x", "text": "The disk is full.", "fix": "f"}], 1)):
            answer = {"ok": not bad, "say": "", "attention": bad, "good_to_know": [{"text": "n", "fix": "f"}], "fine": []}
            with mock.patch.object(check, "report", return_value=answer), mock.patch.object(check, "run") as run:
                self.assertEqual(check.main(hydro.Home(self.home), False, True), 0)
                self.assertEqual(run.call_count, sent)

    def test_the_first_line_says_how_many_things_are_wrong(self):
        """Jarvis reads out only that line."""
        row = {"id": "x", "text": "The disk is full.", "fix": "f"}
        for bad, first in (([], "Everything is fine: 76 keys work."), ([row], "One thing needs attention"), ([row, row], "2 things need attention")):
            answer = {"ok": not bad, "say": "", "attention": bad, "good_to_know": [], "fine": ["76 keys work"]}
            with mock.patch.object(check, "report", return_value=answer), contextlib.redirect_stdout(io.StringIO()) as out:
                check.main(hydro.Home(self.home), False, False)
            self.assertEqual(out.getvalue().splitlines()[0], first)


if __name__ == "__main__":
    unittest.main()
