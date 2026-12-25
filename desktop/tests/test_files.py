"""File types, saved mail, the actions in Files and the sidebar, in a home folder of their own."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
DESKTOP = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(DESKTOP, "../lib"))
URDU = "نقشہ it's \"final\""

OPENS = """
import sys
from gi.repository import Gio
for path in sys.argv[1:]:
    kind = Gio.File.new_for_path(path).query_info("standard::content-type", 0, None).get_content_type()
    app = Gio.AppInfo.get_default_for_type(kind, False)
    print(app.get_id() if app else "nothing", kind)
"""
SAMPLES = {
    "hydro-text.desktop": {"notes.txt": "hello\n", "read me.md": "# hi\n", "a.json": '{"a": 1}', "site.geojson": '{"type": "FeatureCollection", "features": []}',
                           "site.kml": '<?xml version="1.0"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"></kml>', "a.xml": '<?xml version="1.0"?>\n<a/>',
                           "a.yaml": "a: 1\n", "a.log": "x\n", "a.sh": "#!/bin/bash\n", "a.py": "print(1)\n"},
    "libreoffice-calc.desktop": {"a.csv": "a,b\n1,2\n", "a.tsv": "a\tb\n"},
    "hydro-photos.desktop": {"IMG 1.HEIC": b"\0\0\0\x18ftypheic\0\0\0\0mif1heic", "a.jpg": b"\xff\xd8\xff\xe0\0\x10JFIF", "a.png": b"\x89PNG\r\n\x1a\n"},
    "hydro-mail.desktop": {"letter.eml": "From: a@example.com\nTo: b@example.com\nSubject: x\n\nhello\n"},
    "org.gnome.Evince.desktop": {"a.pdf": "%PDF-1.4\n"},
}


class Files(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="files-", dir=os.environ.get("TMPDIR"))
        self.addCleanup(shutil.rmtree, self.home, True)
        self.env = {"HOME": self.home, "PATH": f"{self.home}/bin:/usr/bin", "LANG": "C.UTF-8", "STUB": self.home}
        os.makedirs(self.home + "/bin")
        for name in ("gio", "omarchy-notification-send"):
            shutil.copy(os.path.join(HERE, "stubs/note-call"), f"{self.home}/bin/{name}")

    def write(self, name, content):
        path = os.path.join(self.home, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(content if isinstance(content, bytes) else content.encode())
        return path

    def test_everything_opens_in_something_that_works(self):
        import hydro
        apps = self.home + "/.local/share/applications"
        shutil.copytree(DESKTOP + "/files/applications", apps)
        # What this kind of computer has today: launchers that open nothing, and a few choices of its own.
        for name in ("nvim", "omawrite", "imv-dir"):
            self.write(f".local/share/applications/{name}.desktop", f"[Desktop Entry]\nType=Application\nName={name}\nHidden=true\nNoDisplay=true\n")
        mine = "[Default Applications]\ntext/html=chromium.desktop\n"
        with open(DESKTOP + "/files/mimeapps.list") as f:
            text, _ = hydro.set_ini(mine, hydro.read_ini(f.read()), {})
        self.write(".config/mimeapps.list", text)
        os.symlink(DESKTOP + "/bin/hydro-mail", self.home + "/bin/hydro-mail")  # a launcher counts only if its program is there
        self.assertIn("text/html=chromium.desktop", text)
        files = [(self.write("d/" + name, content), app) for app, group in SAMPLES.items() for name, content in group.items()]
        done = subprocess.run(["/usr/bin/python3", "-c", OPENS, *[f for f, _ in files]], env=self.env, capture_output=True, text=True, timeout=20)
        for (path, app), line in zip(files, done.stdout.splitlines(), strict=True):
            self.assertEqual(line.split()[0], app, f"{path}: {line}")

    def test_launchers_are_valid(self):
        folder = DESKTOP + "/files/applications"
        for name in os.listdir(folder):
            self.assertEqual(subprocess.run(["desktop-file-validate", os.path.join(folder, name)], capture_output=True, text=True).stdout, "", name)

    def mail(self, path):
        done = subprocess.run([DESKTOP + "/bin/hydro-mail", path], env=self.env, capture_output=True, text=True, timeout=20)
        self.assertNotIn("Traceback", done.stderr)
        return done

    def test_mail(self):
        from email.message import EmailMessage
        letter = EmailMessage()
        letter["Subject"], letter["From"], letter["To"] = "Beam <b>sizes</b> " + URDU, "A <a@example.com>", "b@example.com"
        letter.set_content("See attached.")
        letter.add_alternative('<p>See <img src="https://tracker.example.com/x.png"><script>alert(1)</script></p>', subtype="html")
        letter.add_attachment(b"%PDF-1.4", maintype="application", subtype="pdf", filename="../../plan one.pdf")
        letter.add_attachment("a,b\n", subtype="csv", filename="list.csv")
        inner = EmailMessage()
        inner["Subject"] = "earlier"
        inner.set_content(URDU)
        letter.add_attachment(inner)
        self.assertEqual(self.mail(self.write(f"{URDU}.eml", bytes(letter))).returncode, 0)
        with open(self.home + "/log") as f:
            page = json.loads(f.readline())["ran"][-1]
        with open(page, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("default-src 'none'", text)
        self.assertNotIn("<script", text)
        self.assertNotIn("<b>sizes", text)
        folder = os.path.dirname(page)
        self.assertEqual(sorted(os.listdir(folder)), [".message.html", "_.._plan one.pdf", "list.csv", "message 3.eml"])
        self.assertIn('href="./_.._plan%20one.pdf"', text)

    def test_mail_that_is_not_mail(self):
        self.assertEqual(self.mail(self.write("a.eml", b"\x89PNG\r\n\x1a\n\0\0")).returncode, 1)
        self.assertEqual(self.mail(self.home + "/none.eml").returncode, 1)
        self.assertEqual(self.mail(self.write("b.eml", b"Subject: =?bad?q?\xff\nContent-Type: text/plain; charset=nonsense\n\nhi \xff\n")).returncode, 0)

    def test_actions_in_files(self):
        spec = importlib.util.spec_from_file_location("hydro_files", DESKTOP + "/files/nautilus/hydro.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        from gi.repository import Gio

        class Item:  # what Files hands over
            def __init__(self, path, folder=False):
                self.path, self.folder = path, folder

            def get_location(self):
                return Gio.File.new_for_path(self.path) if self.path.startswith("/") else Gio.File.new_for_uri(self.path)

            def is_directory(self):
                return self.folder
        module.HYDRO_UI = self.write("bin/hydro-ui", "")
        offered = lambda *files: [i.get_property("label") for i in module.HydroActions().get_file_items(list(files))]
        always = ["Add to a job", "Ask Jarvis about this"]
        self.assertEqual(offered(Item(f"/a/{URDU}.PDF")), ["Open in Drawings", "Quote this drawing", *always])
        self.assertEqual(offered(Item("/a/IMG 1.HEIC")), ["Convert to JPG", *always])
        self.assertEqual(offered(Item("/a/b.jpg")), always)
        self.assertEqual(offered(Item("/a/b.pdf"), Item("/a/b.heic")), ["Add to a job", "Ask Jarvis about these"])
        self.assertEqual(offered(Item("/a", True)), [])
        self.assertEqual(offered(Item("trash:///b.pdf")), [])
        self.assertEqual(offered(), [])
        started = []
        module.GLib = type("G", (), {"SpawnFlags": module.GLib.SpawnFlags, "spawn_async": lambda argv, flags: started.append(argv)})
        module.HydroActions().get_file_items([Item(f"/a/{URDU}.pdf")])[0].emit("activate")
        self.assertEqual(started, [[module.HYDRO_UI, "files", "drawings", f"/a/{URDU}.pdf"]])
        module.HYDRO_UI = "/nowhere/hydro-ui"
        self.assertEqual(offered(Item("/a/b.pdf")), [])

    def test_jobs_in_the_sidebar(self):
        marks = self.write(".config/gtk-3.0/bookmarks", f"file://{self.home}/Downloads Downloads")
        run = lambda: subprocess.run([DESKTOP + "/files/jobs-in-files.sh"], env=self.env, check=True)

        def lines():
            with open(marks) as f:
                return f.read().splitlines()
        run(), run()
        self.assertEqual(lines(), [f"file://{self.home}/Downloads Downloads", f"file://{self.home}/Jobs Jobs"])
        self.assertTrue(os.path.isdir(self.home + "/Jobs"))
        self.write(".config/gtk-3.0/bookmarks", "")  # he takes it out
        run()
        self.assertEqual(lines(), [])


if __name__ == "__main__":
    unittest.main()
