-- One app per screen, always full size, so windows never share the space.
-- "float = false" in the match: only windows Hyprland gives a place of their own. What it floats
-- by itself (dialogs and splash screens) stays small, over the window it belongs to.
for _, app in ipairs(require("hypr.hydro.apps")) do
  o.window(app.class, { workspace = app.workspace })
  o.window({ class = app.class, float = false }, { maximize = true, float = false })
end

-- Documents and Files open full size over whatever is on screen.
-- Closing one (Super + W) brings the app underneath back to full size.
o.window({
  class = "^(libreoffice.*|soffice|org\\.gnome\\.(Evince|Papers|Nautilus)|com\\.github\\.xournalpp\\.xournalpp)$",
  float = false,
}, { tag = "-floating-window", maximize = true, float = false }) -- Omarchy floats Evince by that tag
hl.config({ misc = { exit_window_retains_fullscreen = true } })
