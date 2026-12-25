# Apps this desktop opens

This repository is the desktop only. The apps have repositories of their own; `apps.json` says which key, screen and
bar place each one gets.

| App | Where its code lives | How it runs |
|---|---|---|
| Rhino CRM | `aska-digital/rhino-crm` | Its own starter script, at login and on Super+R. Listens on this computer only. Read it through its web interface, never through the database file. |
| Quotes and Drawings | the Quote Builder repository (`install.sh` links the commands `quotes`, `drawings` and `qb`) | Starts when a page is opened and leaves after a quiet quarter of an hour. |
| CAD details | `aska-digital/jarvis-cad` (`install.sh` links the command `cad`) | Runs FreeCAD without a window, then exits. |
