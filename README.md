# hydro

An [Omarchy](https://omarchy.org) laptop set up for a civil engineer who works with AI: one
key per app, one Home menu, drawings, quotes and calculations a step away, and a voice
assistant on Caps Lock. Nothing new runs in the background. The version of Omarchy it was
last tested with is in `VERSION`.

## Install or update

```
git clone https://github.com/aska-digital/hydro-os && cd hydro-os
bin/hydro plan          # what would change; changes nothing
bin/hydro apply         # test in a copy, save the old files, switch over, check
sudo root/setup.sh      # once: protect the desktop when memory runs out, read Arabic and Urdu scans
```

Three things are set up apart from this, each with an `install.sh` of its own: Jarvis's voice and speech
model (`jarvis/install.sh`), Quotes and Drawings (repository `quote-builder`), and CAD details (repository
`jarvis-cad`). Until then their rows and keys say that they are not installed. `hydro undo` leaves them alone.

`hydro apply` adds to your settings and keeps what you or other tools wrote there. If the
desktop does not accept the result, it puts everything back by itself. Your own key
bindings go in `~/.config/hypr/bindings.lua` as always and win over ours.

## Everyday commands

| Command | What it does |
|---|---|
| `hydro check` | Is everything all right? Also runs by itself after an Omarchy update. |
| `hydro keys` | The keys, read from the settings themselves. Printed card: `docs/key-card.md`. |
| `hydro open quotes` | Jump to an app, or start it. |
| `hydro undo` | Back to before the last apply. Again: further back, the last time to before hydro. Files you changed since are left alone and named. |
| `hydro advanced on` | Omarchy's full menu on Super + Shift + Space. |

## What is where

| Folder | What |
|---|---|
| `apps.json` | The apps, their keys and screens. Everything else is made from this. |
| `install.json`, `*/install.json` | What each part installs, and where. |
| `bin/`, `lib/` | The `hydro` command. |
| `hypr/` | Keys, window rules and keyboard; installed to `~/.config/hypr/hydro/`. |
| `config/`, `systemd/`, `launchers/`, `scripts/` | Settings, the memory ceiling for terminals, the app list, web apps. |
| `root/` | The few things that need an administrator. |
| `desktop/`, `engineer/`, `jarvis/` | Menu, bar and files; calculator, jobs and site data; the assistant. |
| `hyprland/` | The blocks older versions installed. Apply uses them to take those out cleanly. |
| `docs/` | `design.md` (rules between parts), `key-card.md`, `operating-guide.md`, `trust-boundaries.md`. |

## Tests

`python3 -m unittest discover -s tests` takes about 35 seconds. Each test uses a home folder
of its own and stand-ins for the running desktop. Tests that need Omarchy skip themselves elsewhere.
After changing a key, run `tests/key-card.sh`. After an Omarchy update, run the tests and then change `VERSION`.
