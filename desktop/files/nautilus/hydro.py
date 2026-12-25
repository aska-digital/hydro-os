"""Right-click actions in Files: jobs, drawings, quotes, photos and Jarvis.

Runs inside Files itself, so it only looks at names and starts hydro-ui, which
does the work and explains anything that goes wrong.
"""
import os
import shutil

from gi import require_version

require_version("Nautilus", "4.1")

from gi.repository import GLib, GObject, Nautilus

HYDRO_UI = shutil.which("hydro-ui") or os.path.expanduser("~/.local/bin/hydro-ui")
DRAWINGS = (".pdf",)
IPHONE_PHOTOS = (".heic", ".heif")


def actions(paths):
    """(what hydro-ui calls it, label, icon) for the files picked."""
    names = [os.path.basename(p).lower() for p in paths]
    if names and all(n.endswith(DRAWINGS) for n in names):
        yield "drawings", "Open in Drawings", "x-office-drawing"
        yield "quote", "Quote this drawing" if len(names) == 1 else "Quote these drawings", "x-office-spreadsheet"
    if names and all(n.endswith(IPHONE_PHOTOS) for n in names):
        yield "jpg", "Convert to JPG", "image-x-generic"
    if names:
        yield "job", "Add to a job", "folder"
        yield "ask", "Ask Jarvis about this" if len(names) == 1 else "Ask Jarvis about these", "help-about"


class HydroActions(GObject.GObject, Nautilus.MenuProvider):
    def get_file_items(self, *args):
        files = args[-1]
        paths = [f.get_location().get_path() for f in files if f.get_location() and not f.is_directory()]
        if len(paths) != len(files) or not all(paths) or not os.path.exists(HYDRO_UI):
            return []  # a folder, or something that is not on this computer
        items = []
        for action, label, icon in actions(paths):
            item = Nautilus.MenuItem(name=f"Hydro::{action}", label=label, icon=icon)
            item.connect("activate", self.start, [HYDRO_UI, "files", action, *paths])
            items.append(item)
        return items

    def start(self, _item, argv):
        GLib.spawn_async(argv, flags=GLib.SpawnFlags.STDOUT_TO_DEV_NULL | GLib.SpawnFlags.STDERR_TO_DEV_NULL)
