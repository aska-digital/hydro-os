# Settings that need an administrator

`sudo root/setup.sh` runs once. `--dry-run` only says what it would do and needs no password;
`--undo` takes everything out again. It can be run twice without harm.

1. **When memory runs out**, the small guard program earlyoom ends the biggest program. This
   setting takes the desktop, the browser, FreeCAD and LibreOffice off the front of that list, so a
   large AI, Python or Node job goes first. There is no list of programs to prefer, on purpose:
   that adds the same 300 points to small and large ones, and a dry run here then picked an
   idle AI helper instead of the biggest job.
2. **Reading Arabic and Urdu scans**: two small language files for tesseract. With them, Home has
   a second row for copying text from the screen: Copy Urdu or Arabic. They are installed
   only if nothing else would have to change with them. Otherwise it says so: run
   `omarchy update` first.

It does not touch starting up, disk encryption, other accounts or the CRM.

## Optional: let the file index read less

Files keeps an index of everything in the home folder, code and caches included. To keep it to
where the work is (Home > Find a file then finds text inside files only there; names are found
everywhere). No administrator is needed:

    gsettings set org.freedesktop.Tracker3.Miner.Files index-recursive-directories "['&DOCUMENTS', '&DOWNLOAD', '&PICTURES', '$HOME/Jobs']"

Back to normal: `gsettings reset org.freedesktop.Tracker3.Miner.Files index-recursive-directories`.
Not switched on by itself, because it changes what a search finds.
