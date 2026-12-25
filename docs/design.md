# hydro: how the engineer's desktop fits together

The aim: an Omarchy laptop that a civil engineer can use without memorising
anything, that stays quick on 2 cores and 5.7 GB of memory, and that puts AI
tools one step away. When two goals conflict, the order is: easy to use, then
light, then feature-rich, then good-looking.

## Rules every part follows

1. **Nothing new stays resident.** Tools start on demand and exit. UI lives in
   the shell that is already running (a plugin costs about 1 MB, a separate
   window process 20 MB or more).
2. **Merge, never overwrite.** Other people and tools edit the same config
   files. We change only what we own, keep everything else, and can undo.
3. **Say what happened.** A command that did not work exits non-zero and says
   why in one plain sentence. Never report success without checking.
4. **Plain words.** Rows, buttons and messages use words a person would say.
   No tool names, no jargon, no stack traces.
5. **Engineering results are a first look.** Show the inputs, the units and
   the method. US units first, SI beside them. No code-compliance verdicts.
   Never copy code text, tables or figures.
6. **Private stays private.** This repository is public. No customer names,
   prices, profile details, keys or machine addresses in it.
7. **Temporary files never go in /tmp** (it is small and lives in memory). Use
   `$XDG_RUNTIME_DIR/hydro` for small ones and `~/.cache/hydro` for the rest.

## One idea to learn: the job

A job is a folder: `~/Jobs/<Job name>/` with `Drawings`, `Photos`, `Quotes`,
`Calcs`, `Letters` and `Notes.md`. Everything the tools produce can be filed
into a job. `~/Jobs/.current` holds the name of the job last opened.

## Ways in

- **Home menu**: Super+Space, or the button at the top left.
- **Bar**: one named place per app. Click opens it, or jumps to it.
- **Files**: double-click opens the right thing; right-click offers the next step.
- **Voice**: hold Caps Lock and speak.

## Parts and who owns which folder

| Folder | Commands | What |
|---|---|---|
| `bin/`, `lib/`, `hypr/`, `config/`, `systemd/`, `root/`, `tests/`, `scripts/`, `apps.json` | `hydro` | apply, check, plan, undo; keys, window rules, limits |
| `desktop/` | `hydro-ui` | Home menu, bar, file actions, file types, templates |
| `engineer/` | `eng`, `job`, `site` | calculator, jobs, site check |
| `jarvis/` | `jarvis-*` | voice and typed assistant |
| repo `quote-builder` | `quotes`, `drawings`, `qb` | quotes and drawing sets |
| repo `jarvis-cad` | `cad` | parametric details without the CAD window |

## Contracts

Every command: `--help` works offline; exit 0 = done, 1 = failed (one plain
sentence on stderr), 2 = did not understand the request. `--json` where listed.

### apps.json (single source for keys, screens, window rules, bar, key card, Jarvis)
`{"apps":[{"id","name","icon","command":[argv...],"class","workspace","keys":[..],"bar":true|false,"keywords":[..]}]}`
- `class` is a regular expression for Hyprland's window class.
- `icon` is one Nerd Font glyph already in JetBrainsMono Nerd Font.
- ids and screens: whatsapp 1, gmail 2, drive 3, meet 4, browser 5, jarvis 6,
  crm 9, quotes 11, drawings 12, cad 13, teams 14. Screens 7, 8 and 10 belong to
  the owner's own `workshop` tool. No two apps share a screen.
- `hydro open <id>` focuses the app's window by class, or starts it. Everything
  that opens an app (key, bar, menu, Jarvis) goes through this.

### Keys (all existing keys keep working)
Super+1..5, 9, R, J, W, K, Space, Escape, Return as today. New: Super+Q quotes,
Super+D drawings, Super+F find a file, Super+O open a job, Super+= calculator,
Super+T copy text from the screen, Super+Caps Lock (Super+MENU) dictate into any
window, Alt+Tab the previous window on any screen, three-finger swipe between
screens, both Shift keys together = Caps Lock. Super+Shift+Space opens the full
Omarchy menu when advanced mode is on.

### `<part>/install.json` (read by `hydro apply`)
```
{"bins": ["bin/eng"],                       linked into ~/.local/bin
 "files": [{"src","dest"}],                 whole files we own; ~ allowed in dest;
                                            a file the person edited is kept and reported
 "dirs":  [{"src","dest"}],                 whole folders we own (plugins)
 "generate": [{"run":[argv],"dest"}],       stdout becomes the file; argv[0] relative to the part
 "merge_ini": [{"src","dest"}],             add or set keys, keep the rest (mimeapps.list)
 "bar": {"replace": {"old.widget":"new.widget"}},   in shell.json, in place, by widget id
 "units": [{"name","enable":true}],         user units shipped through "files"
 "after": [[argv]]}                         run after a live apply only
```
Paths are relative to the part's folder. `hydro apply` copies the repository
into `~/.local/share/hydro/releases/<id>/`, points `current` at it, and links
commands through `current`. Nothing runs from the git checkout.

### hydro
`hydro plan | apply | check [--json|--notify] | undo | open <id> | keys | advanced on|off`
`--home DIR` runs against another home folder and touches nothing live.

### eng (Python standard library only, under 0.15 s)
`eng "<words or expression>"` answers sums with feet-inch-fractions and units,
conversions (`5000 psi in MPa`), and lookups. Also `eng bar 5`, `eng shape W8x31`,
`eng concrete 20ft x 30ft x 6in`, `eng wrap column 11.5in x 11.5in h=24ft plies=2`,
`eng dewpoint 75F 60%`. Output: line 1 is the answer, later lines show the working.
`--json` = `{"answer","say","lines":[...],"note"}`; `say` is one sentence for speech.
Exit 2 when it is not a calculation, so callers can pass the words to Jarvis.

### job
`job list|new NAME|open [NAME]|path [NAME]|current|note TEXT [--job NAME]|add FILE... [--job NAME] [--to Drawings]`
`--json` on list, path, current. Names match loosely; an ambiguous name exits 2
and lists the matches. `add` files by the name first ("quote" to Quotes, "Site check" to Calcs), then by the kind of file.
What it says is shown in pop-ups and spoken, so it never names a command.

### site
`site "<address>" | <lat>,<lon> [--job NAME] [--json] [--open]` writes one page
(HTML and PDF) of public site data and prints its path. Every value shows its
source and date. A source that is down is shown as "not available", not hidden.

### quotes and drawings (quote-builder)
`quotes open|start|stop|status` starts the local server on demand at
`http://quotes.localhost:8750` and stops it when idle and no job is running.
`drawings app | add FILE... [--job NAME] | quote FILE... [--job NAME] | list | find WORDS | open SHEET | text SHEET | image SHEET -o FILE | extract SHEETS -o FILE`
`--json` on list and find. The page is `http://drawings.localhost:8750/drawings`.

### cad (jarvis-cad)
`cad list | make TEMPLATE key=value... [--job NAME] | check FILE | open [FILE]`
Runs FreeCAD without its window; the window opens only for `cad open`.

### hydro-ui (questions asked through the shell's own menu)
`hydro-ui calc|find|ask|job-open|job-new|note|letter|site|drawing|text|markup|photos|dictate|reminder|health`
Each is one Home menu row. `hydro-ui files job|drawings|quote|ask|jpg FILE...` is what Files offers on a right-click.
Missing tools give a plain message, never silence.

### The open job, and where things go
The job last opened (`~/Jobs/.current`) is used without asking for notes and for drawings added from Files, and the
message names it. A drawing that is inside a job already stays with that job. Photos, letters and Add to a job ask, with the open job first.
Save in the job files a quote in the job with its name, else it asks once and remembers. Site checks and `cad make` go to
`~/Documents/Site checks` and `~/Designs` unless a job is named; Add to a job files them, and anything in Downloads.
