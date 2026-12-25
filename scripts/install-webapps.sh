#!/bin/bash
# Add the web apps that are missing from the app list, with their icons. Needs the internet.
# Runs after "hydro apply"; run it again by hand if the internet was down.
apps=${XDG_DATA_HOME:-$HOME/.local/share}/applications
missing=()
add() { # name, address, icon
  [[ -f $apps/$1.desktop ]] || omarchy webapp install "$1" "$2" "$3" >/dev/null 2>&1 || missing+=("$1")
}
google=https://www.gstatic.com/images/branding/product/1x
add "WhatsApp" https://web.whatsapp.com/ https://web.whatsapp.com/apple-touch-icon.png
add "Gmail" https://mail.google.com $google/gmail_2020q4_512dp.png
add "Google Drive" https://drive.google.com $google/drive_2020q4_512dp.png
add "Google Meet" https://meet.google.com $google/meet_2020q4_512dp.png
add "Microsoft Teams" https://teams.microsoft.com/ https://cdn.jsdelivr.net/gh/homarr-labs/dashboard-icons/png/microsoft-teams.png
((${#missing[@]} == 0)) || { (IFS=,; list="${missing[*]}"; echo "could not add ${list//,/, } to the app list. Is the internet on?") >&2; exit 1; }
