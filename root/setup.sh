#!/bin/bash
# The few settings that need an administrator. Run once: sudo root/setup.sh
#   --dry-run  only say what would be done (needs no password)
#   --undo     take it all out again
set -u
drop=/etc/systemd/system/earlyoom.service.d/hydro.conf
ours=/var/lib/hydro/packages   # the packages this script added, so undo removes only those
want=(tesseract-data-ara tesseract-data-urd)

dry='' undo='' failed=0
for arg; do
  case $arg in
    --dry-run) dry=1 ;;
    --undo) undo=1 ;;
    *) sed -n '2,4s/^# \?//p' "$0"; [[ $arg == -h || $arg == --help ]]; exit $(($? * 2)) ;;
  esac
done
if [[ -z $dry && $EUID != 0 ]]; then
  echo "This needs an administrator: sudo $0 $*" >&2
  exit 1
fi
say() { echo "- $*"; }
run() { if [[ $dry ]]; then echo "    would run: $*"; else "$@"; fi || { failed=1; false; }; }

restart_earlyoom() { run systemctl daemon-reload && run systemctl restart earlyoom.service; }

if [[ $undo ]]; then
  if [[ -e $drop ]]; then
    say "Memory guard: back to the way it was"
    run rm "$drop" && restart_earlyoom
  fi
  if [[ -s $ours ]]; then
    mapfile -t added < "$ours"
    say "Removing: ${added[*]}"
    run pacman -R --noconfirm "${added[@]}" && run rm "$ours"
  fi
  [[ $failed = 0 ]] && echo "Done."
  exit "$failed"
fi

# When memory runs out, earlyoom ends the program with the highest score. This takes 300
# points off the desktop and the big work programs, so the biggest AI, Python or Node job goes
# first. In the browser it takes the points off every part alike: a tab still goes before the window.
# There is no --prefer list on purpose. It adds 300 points whatever the size, and in a dry run
# here an idle AI helper then came out ahead of the runaway job.
guard=$(cat <<'CONF'
# Made by hydro's root/setup.sh. The last --avoid counts; the rest still comes from /etc/default/earlyoom.
[Service]
ExecStart=
ExecStart=/usr/bin/earlyoom $EARLYOOM_ARGS --avoid '(^|/)(init|systemd|Xorg|sshd|Hyprland|quickshell|Xwayland|chromium|FreeCAD|soffice\\.bin)$$'
CONF
)
if ! command -v earlyoom > /dev/null; then
  say "Memory guard: earlyoom is not installed, so there is nothing to set"
elif [[ $(cat "$drop" 2> /dev/null) == "$guard" ]]; then
  say "Memory guard: already protects the desktop"
else
  say "Memory guard: protect the desktop, the browser, FreeCAD and LibreOffice"
  run mkdir -p "${drop%/*}"
  if [[ $dry ]]; then echo "    would write: $drop"; else echo "$guard" > "$drop" || failed=1; fi
  restart_earlyoom
fi

# Only from the package list already on this computer (no -y): fetching a newer list and then
# installing two packages is a partial upgrade, which can break an Arch system.
mapfile -t missing < <(pacman -T "${want[@]}")
if ((${#missing[@]} == 0)); then
  say "Reading Arabic and Urdu scans: already installed"
elif ! plan=$(pacman -Sp --needed --print-format %n "${missing[@]}" 2> /dev/null) || [[ $(sort <<< "$plan") != $(printf '%s\n' "${missing[@]}" | sort) ]]; then
  say "Reading Arabic and Urdu scans: skipped, because it would pull in other packages or the package list is missing."
  echo "    Run: omarchy update. Then run this again."
else
  say "Reading Arabic and Urdu scans: install ${missing[*]}"
  if run pacman -S --needed --noconfirm "${missing[@]}"; then
    [[ $dry ]] || { mkdir -p "${ours%/*}" && printf '%s\n' "${missing[@]}" >> "$ours"; }
  else
    echo "    That did not work. Without internet, try later. If a file was not found (404), run: omarchy update, then this again."
  fi
fi
[[ $failed = 0 ]] && echo "Done."
exit "$failed"
