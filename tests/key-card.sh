#!/bin/bash
# Make docs/key-card.md again after changing a key. It uses a new Omarchy account's
# settings, so nobody's own keys end up in it.
set -e
root=$(dirname "$(dirname "$(readlink -f "$0")")")
mkdir -p "${TMPDIR:=$HOME/.cache/hydro/tests}"; home=$(mktemp -d "$TMPDIR/card-XXXX"); trap 'rm -r "$home"' EXIT
mkdir "$home/.config"; cp -r /etc/skel/.config/{hypr,omarchy} "$home/.config/"
"$root/bin/hydro" apply --home "$home" > /dev/null
"$root/bin/hydro" keys --markdown --home "$home" > "$root/docs/key-card.md"
