#!/usr/bin/python3
"""Load the bar widgets in a real Quickshell that has no screen.

Quickshell draws to memory (Qt's offscreen platform) and talks to a stand-in
for Hyprland that this script runs, so nothing reaches the live desktop.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.realpath(__file__))
DESKTOP = os.path.dirname(os.path.dirname(HERE))
SHELL = os.path.join(os.environ.get("OMARCHY_PATH", "/usr/share/omarchy"), "shell")


def answers(windows, current):
    """windows: the window classes on each screen."""
    screens = sorted({*windows, current})
    workspace = lambda n: {"id": n, "name": str(n), "monitor": "eDP-1", "monitorID": 0, "windows": len(windows.get(n, ())),
                           "hasfullscreen": False, "lastwindow": "0x0", "lastwindowtitle": "", "ispersistent": False}
    clients, address = [], 0x1000
    for n, classes in windows.items():
        for name in classes:
            address += 1
            clients.append({"address": hex(address), "mapped": True, "hidden": False, "workspace": {"id": n, "name": str(n)},
                            "class": name, "title": "x", "monitor": 0, "pid": 1, "fullscreen": 0, "focusHistoryID": 0})
    monitor = {"id": 0, "name": "eDP-1", "description": "", "width": 1920, "height": 1080, "x": 0, "y": 0, "scale": 1.5, "focused": True,
               "activeWorkspace": {"id": current, "name": str(current)}, "specialWorkspace": {"id": 0, "name": ""}}
    return {"monitors": [monitor], "workspaces": [workspace(n) for n in screens], "clients": clients,
            "activeworkspace": workspace(current), "activewindow": {}, "version": {}}


def listen(path):
    server = socket.socket(socket.AF_UNIX)
    server.bind(path)
    server.listen(8)
    return server


def bar(windows, current, apps=None, width=1280, shot="", vertical=False):
    base = tempfile.mkdtemp(prefix="bar-", dir=os.environ.get("TMPDIR"))
    try:
        root, run, home = (os.path.join(base, n) for n in ("shell", "run", "home"))
        os.makedirs(os.path.join(run, "hypr/fake")), os.makedirs(root), os.makedirs(home, exist_ok=True)
        os.chmod(run, 0o700)
        for name in ("Commons", "Ui"):
            os.symlink(os.path.join(SHELL, name), os.path.join(root, name))
        shutil.copytree(os.path.join(DESKTOP, "plugins"), os.path.join(root, "plugins"))
        shutil.copy(os.path.join(HERE, "shell.qml"), root)
        if apps is not None:
            os.makedirs(os.path.join(home, ".local/share/hydro/current"))
            with open(os.path.join(home, ".local/share/hydro/current/apps.json"), "w") as f:
                f.write(apps)
        theme = os.path.expanduser("~/.local/state/omarchy/current/theme")
        if os.path.isdir(theme):  # draw it as it looks today
            shutil.copytree(theme, os.path.join(home, ".local/state/omarchy/current/theme"), ignore=shutil.ignore_patterns("backgrounds"))
        os.makedirs(os.path.join(home, ".config/omarchy"), exist_ok=True)
        with open(os.path.join(home, ".config/omarchy/shell.toml"), "w") as f:
            f.write("[font]\nbase-size = 16\n")

        state = answers(windows, current)
        requests = listen(os.path.join(run, "hypr/fake/.socket.sock"))
        events = listen(os.path.join(run, "hypr/fake/.socket2.sock"))

        def serve():
            while True:
                try:
                    peer, _ = requests.accept()
                    asked = peer.recv(4096).decode()
                    peer.sendall(json.dumps(state.get(asked.partition("/")[2].split()[0], "ok")).encode())
                    peer.close()
                except (OSError, IndexError):
                    return
        threading.Thread(target=serve, daemon=True).start()

        env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "WAYLAND", "DISPLAY", "HYPRLAND", "QT_", "QS_"))}
        env.update(HOME=home, XDG_RUNTIME_DIR=run, HYPRLAND_INSTANCE_SIGNATURE="fake", QT_QPA_PLATFORM="offscreen",
                   QT_QUICK_BACKEND="software", BAR_WIDTH=str(width), BAR_SHOT=shot, BAR_VERTICAL="1" if vertical else "")
        done = subprocess.run(["quickshell", "-p", root, "--no-color"], env=env, capture_output=True, text=True, timeout=30)
        requests.close(), events.close()
        log = done.stdout + done.stderr
        line = next((l for l in log.splitlines() if "REPORT " in l), None)
        problems = [l for l in log.splitlines() if ("WARN" in l or "ERROR" in l) and "@" in l]
        if not line or problems:
            sys.exit("the bar widgets did not load cleanly:\n" + log[-3000:])
        return json.loads(line.partition("REPORT ")[2])
    finally:
        shutil.rmtree(base, ignore_errors=True)


def clear(r):
    assert r["end"] + r["lamp"] <= r["clock"], f"no room left for a lit indicator beside the clock: {r}"


def main():
    shots = sys.argv[1] if len(sys.argv) > 1 else ""
    shot = lambda name: os.path.join(shots, name + ".png") if shots else ""
    with open(os.path.join(DESKTOP, "../apps.json"), encoding="utf-8") as f:
        apps = f.read()
    always = [a["id"] for a in json.loads(apps)["apps"] if a["bar"]]

    gmail, crm = ["chrome-mail.google.com__mail-Default"], ["chrome-127.0.0.1__-Default"]
    r = bar({1: ["soffice"], 2: gmail, 7: ["foot"], 9: crm}, 9, apps, shot=shot("day"))
    keys = {p["key"]: p for p in r["places"]}
    clear(r)
    assert [f"app:{a}" for a in always] == [k for k in keys if k.startswith("app:")]
    assert keys["app:crm"]["current"] and keys["app:crm"]["name"] and keys["app:gmail"]["open"] and not keys["app:cad"]["open"]
    assert not keys["app:whatsapp"]["open"], "a letter on that screen is not WhatsApp"
    assert keys["screen:7"]["open"] and r["suppressed"]
    assert r["ran"][0] == "omarchy-menu toggle home" and "hydro open 'whatsapp'" in r["ran"] and r["ran"][-1] == "jarvis-ptt toggle"
    assert any("workspace = \"7\"" in c for c in r["ran"])

    r = bar({n: ["foot"] for n in range(1, 15)}, 8, apps, shot=shot("everything-open"))
    clear(r)
    assert any(p["key"] == "screen:8" and p["current"] for p in r["places"])

    r = bar({}, 1, None, shot=shot("no-apps-file"))
    assert [p["key"] for p in r["places"]] == ["screen:1"]
    r = bar({3: ["foot"]}, 1, "{ not json")
    assert [p["key"] for p in r["places"]] == ["screen:1", "screen:3"]
    r = bar({1: ["foot"]}, 1, apps, vertical=True)
    assert len(r["places"]) == len(always)
    print("bar: loads, fits and answers clicks without a screen")


if __name__ == "__main__":
    main()
