-- The engineer's desktop. hyprland.lua loads this file through one guarded block.
-- Installed by "hydro apply"; put your own changes in ~/.config/hypr/bindings.lua
-- and its neighbours, which load after this and win.
require("hypr.hydro.input")
require("hypr.hydro.windows")
require("hypr.hydro.keys")

-- Start the day on WhatsApp, with the CRM ready on its own screen.
local crm = "/home/muse/crm-os/crm.sh"
if o.cmd_present(crm) then o.exec_on_start(crm) end
o.exec_on_start("sleep 8 && hydro open whatsapp")
