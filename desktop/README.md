# desktop: Home menu, bar, file actions, file types, templates

Nothing here keeps running: the menu is a file Omarchy's own menu reads, the bar
widgets live in Omarchy's bar, and `hydro-ui` starts, answers and ends.

| What | Where |
|---|---|
| Home menu (Super+Space) | `home.json` holds the rows, `bin/hydro-menu-build` turns them into Omarchy's menu file |
| Bar: Home button, one place per app, microphone | `plugins/hydro.home`, `plugins/hydro.apps` (apps come from `../apps.json`) |
| Questions and answers | `bin/hydro-ui` |
| What opens what | `files/mimeapps.list`, `files/applications/` |
| Right-click in Files | `files/nautilus/hydro.py` |
| Office templates (New Document in Files) | `templates/`, written by `files/make-templates.py` |
| Jobs in the sidebar of Files | `files/jobs-in-files.sh` |

## Commands

- `hydro-ui calc|find|ask|job-open|job-new|note|photos|letter|site|drawing|text|markup|dictate|reminder|health`:
  one per row of the Home menu. Words after it answer the first question: `hydro-ui calc "12' 6\" x 3"`.
- `hydro-ui files job|drawings|quote|ask|jpg FILE...`: what Files offers on a right-click.
- `hydro-mail FILE.eml`: a saved e-mail as a safe page in the browser, attachments beside it.
- `hydro-menu-build`: prints the menu file. `hydro apply` runs it.

## Good to know

- **Menu.** Every row of Omarchy's menu that `home.json` does not name is emptied, so it can
  be neither browsed nor searched. A key that exists in Omarchy's menu starts from that row.
  Every word typed has to fit the row: `words` in `home.json` fit by any part, a `description`
  only whole ("voice" must not find Quotes by "invoice"). Small words (to, the, my) fit every row.
  With `~/.local/state/hydro/advanced` present, Omarchy's rows stay and Home is a menu of its own.
  The file is built from the installed Omarchy, so run `hydro apply` after an Omarchy update
  and after switching advanced mode.
- **Bar.** It takes the room left of the clock and no more: icons move closer, then names go,
  then apps that are closed. The app in use always stays. Screens without an app show their number.
  The line under an icon means the app itself has a window, not that something is on its screen.
- **Finding files.** Names come from the nightly `plocate` index plus the last two days read
  directly, contents from the index Files already keeps. Code folders are left out.
- **Text files** open in Omawrite, already installed and under 1 MB (about 50 MB while open).
  It saves by itself half a second after a change, and Enter leaves a blank line; Shift+Enter does not.
- **Photos** open so that the arrow keys go through the folder, iPhone HEIC included.
- **Templates** hold grey fields: click one and type. Change the wording in
  `files/make-templates.py`, then run it.

## Tests

`tests/run.sh` (about 20 seconds) uses a home folder of its own. It runs the installed Omarchy
menu code over the generated menu, loads the bar in a real Quickshell without a screen, uses
`hydro-ui` through Omarchy's real menu commands with stand-ins behind them, asks GIO what each
kind of file opens with, and has LibreOffice print the templates.

Not covered: how it looks and feels on the real screen, Files itself, and a phone on a cable.
