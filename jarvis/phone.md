# Jarvis from the phone

The Claude app on the phone can use this computer through **Remote Control**. A Claude Code
session runs here all the time, with the same instructions and the same limits as the voice.
It shows up in the app's Code tab under the name of the computer, and what is typed or
dictated there happens here.

## Setting it up

1. Remote Control must be allowed for the Claude account (an administrator does this once for a team).
2. `hydro apply` installs and starts `jarvis-remote.service`.
3. Run `jarvis-remote attach` once. Accept the folder if it asks, and type `/login` if it is signed out. Leave with Ctrl+B, then D.

## Looking after it

    systemctl --user status jarvis-remote       is it running
    systemctl --user restart jarvis-remote      after changing prompt.md or the private notes; starts a new conversation
    jarvis-remote attach                        see it, or sign in again

`hydro check` says so when it has stopped or needs signing in.

## What it cannot do

It has no FreeCAD tools, so free modelling is for the desk. The ready-made parts (`cad-make`) work from the phone.
It cannot do anything while the computer sleeps or is off.
