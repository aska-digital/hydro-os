#!/bin/bash
# Put the Jobs folder in the sidebar of Files, once. If the person takes it out later, it stays out.
marks=${XDG_CONFIG_HOME:-$HOME/.config}/gtk-3.0/bookmarks
once=${XDG_STATE_HOME:-$HOME/.local/state}/hydro/jobs-bookmark
[[ -e $once ]] && exit 0
mkdir -p "$HOME/Jobs" "${marks%/*}" "${once%/*}" || exit 1
if ! grep -qE "^file://$HOME/Jobs/?( |$)" "$marks" 2>/dev/null; then
  [[ -s $marks && -n $(tail -c 1 "$marks") ]] && echo >> "$marks"  # the last line had no end
  echo "file://$HOME/Jobs Jobs" >> "$marks" || exit 1
fi
touch "$once"
