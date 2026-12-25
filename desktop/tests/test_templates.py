"""The office templates are up to date and LibreOffice turns each into a one-page PDF, without a window."""
import filecmp
import glob
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
TEMPLATES = os.path.join(HERE, "../templates")


class Templates(unittest.TestCase):
    def test_pdf(self):
        folder = tempfile.mkdtemp(prefix="templates-", dir=os.environ.get("TMPDIR"))
        self.addCleanup(shutil.rmtree, folder, True)
        subprocess.run([TEMPLATES + "/../files/make-templates.py", folder], check=True)
        made = sorted(glob.glob(folder + "/*.odt"))
        self.assertEqual([os.path.basename(f) for f in made], sorted(os.path.basename(f) for f in glob.glob(TEMPLATES + "/*.odt")))
        for file in made:
            self.assertTrue(filecmp.cmp(file, os.path.join(TEMPLATES, os.path.basename(file)), False), f"run files/make-templates.py: {file} differs")
        env = {"HOME": folder, "PATH": "/usr/bin", "TMPDIR": folder}
        subprocess.run(["soffice", f"-env:UserInstallation=file://{folder}/profile", "--headless", "--convert-to", "pdf", "--outdir", folder, *made],
                       env=env, check=True, capture_output=True, timeout=60)
        for file in made:
            pdf = file[:-3] + "pdf"
            self.assertRegex(subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout, r"Pages:\s+1\n")
            text = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True).stdout
            for word in ("Job:", "Sincerely", "page 1 of 1") if file.endswith("Letter.odt") else ("Job", "number", "Date", "page 1 of 1"):
                self.assertIn(word, text, file)


if __name__ == "__main__":
    unittest.main()
