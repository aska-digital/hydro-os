-- One app per screen, always full size, so windows never share the space.
for _, app in ipairs(require("hypr.hydro.apps")) do
  o.window(app.class, { workspace = app.workspace, maximize = true, float = false })
end

-- Documents and Files open full size over whatever is on screen.
-- Closing one (Super + W) brings the app underneath back to full size.
o.window({
  class = "^(libreoffice.*|soffice|org\\.gnome\\.(Evince|Papers|Nautilus)|com\\.github\\.xournalpp\\.xournalpp)$",
  modal = false,
}, { tag = "-floating-window", maximize = true, float = false }) -- Omarchy floats Evince by that tag
hl.config({ misc = { exit_window_retains_fullscreen = true } })
