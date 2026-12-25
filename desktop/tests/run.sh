#!/bin/bash
# All checks of the desktop part, two at a time. Nothing reaches the live desktop.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
mkdir -p "${TMPDIR:=$HOME/.cache/hydro/tests}"; export TMPDIR
unset WAYLAND_DISPLAY DISPLAY HYPRLAND_INSTANCE_SIGNATURE
printf '%s\0' "node menu.test.js" "python3 -B test_ui.py" "node bar.test.js" "python3 -B shell/run.py" \
  "python3 -B test_files.py" "python3 -B test_templates.py" |
  xargs -0 -P 2 -I {} bash -c 'if out=$({} 2>&1); then echo "ok    {}"; else echo "FAIL  {}"; tail -n 40 <<< "$out"; exit 1; fi'
