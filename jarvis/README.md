# Jarvis

A voice and typed assistant for the desktop. Hold **Caps Lock** (or F9), speak, let go. A short line shows
what Jarvis is doing; the answer appears as a message and is spoken. **Super+J** opens the same assistant as a
typed chat, **Super+Shift+J** stops everything, **Super+Caps Lock** dictates into any window (Omarchy's own dictation).

## Commands

| Command | What it does |
|---|---|
| `jarvis-ptt start\|stop\|toggle\|cancel` | the talk key, the bar button (toggle) and Stop (cancel) |
| `jarvis-ask --text "..."` | a typed question; `--file PATH` asks about a document or picture, `--quiet` does not speak |
| `jarvis-do help` | everything Jarvis may do here: jobs, drawings, quotes, sums, parts, CRM (read only), messages, the computer |
| `jarvis-say "..."` | speaks; `--out FILE` writes a sound file |
| `jarvis-chat`, `jarvis-remote` | the typed chat; the conversation for the phone (`phone.md`) |
| `jarvis-test` | checks sentences, hearing and voice without a microphone or speaker, and prints how long each took |

## How a question is answered

1. `voxtype` turns speech into text on this computer, in the language of the keyboard (`lib/jarvis/hear.py`).
2. Everyday commands match a whole sentence and run at once (`phrases.py`); sums go to `eng`.
3. The rest goes to Claude (`brain.py`) with `prompt.md` and the action list. One conversation a day, so follow-ups work.
4. The reply's first line is spoken, all of it is shown. `~/.local/state/jarvis/log.jsonl` keeps what was asked, the
   answer, the reason of a failure, and the seconds each step took.

When Jarvis gets a sentence wrong, add it to `phrases.txt`, run `jarvis-test`, then correct `phrases.py` or the
corrections in `hear.py`.

## Setting it up

`hydro apply` installs the commands. `jarvis/install.sh` downloads the voices and the speech model once;
`install.sh --urdu` adds an Urdu voice. Without it, Urdu answers are shown and a sentence in English says so.
Who the owner is stays private in `~/.local/share/jarvis/session/CLAUDE.md`, made from `session-CLAUDE.example.md`.

## Limits

- Claude may run one plain `jarvis-do` command at a time, read files Jarvis made or copied for it, and use the web.
  `lib/jarvis/gate.py` checks every command before it runs; without the check, nothing runs.
- `jarvis-do` sends, buys, deletes and shuts down nothing, never types into a terminal and only reads the CRM.
- To make a part, and for 15 minutes after, Claude also gets the FreeCAD tools if FreeCAD is open, but then not the web or
  the files he asked about. The typed chat has them when FreeCAD was open before it. The phone never does. `execute_code`
  there runs any Python as the user, and words on a drawing, on the screen or from earlier that day still reach it. So that
  is a matter of trust, not a wall.
- Questions, and the files asked about, go to Claude. The online voice, when its service works, gets the spoken sentence.

## Tests

`python3 -m unittest discover -s jarvis/tests` uses a home of its own and stand-ins for the desktop, Claude and the
CRM. It opens no window, makes no sound and needs no internet.
