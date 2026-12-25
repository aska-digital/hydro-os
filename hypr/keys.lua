-- Every key this desktop answers to. Omarchy's own set is switched off in hyprland.lua.
-- App keys come from apps.lua, which "hydro apply" makes from apps.json.
-- "hydro keys" prints this list; docs/key-card.md is made from it.
local home = os.getenv("HOME")

-- Bind only after the whole file has run: a mistake below then leaves no half-set keys.
local todo = {}
local function key(...) todo[#todo + 1] = { o.bind, ... } end
local function hold(...) todo[#todo + 1] = { o.bind_hold, ... } end

local function exists(path)
  local file = io.open(path)
  if file then file:close() end
  return file ~= nil
end

-- Jump to the app's window, or start it. Done inside Hyprland, so an app that is
-- already open appears without starting a single process.
local function open(app)
  local start, window = "hydro open " .. app.id, "class:" .. app.class
  local function go()
    if not app.finds_itself and hl.get_window(window) then
      hl.dispatch(hl.dsp.focus({ window = window }))
    else
      hl.exec_cmd(start)
    end
  end
  o.bind_commands[go] = start -- what the on-screen key list (Super + K) shows and runs
  return go
end

for _, app in ipairs(require("hypr.hydro.apps")) do
  for _, keys in ipairs(app.keys) do key(keys, app.name, open(app)) end
end

-- The window used just before this one, whichever screen it is on.
local function previous_window()
  local here, best = hl.get_active_window(), nil
  for _, w in ipairs(hl.get_windows()) do
    local reachable = w.mapped and not w.hidden and not w.pinned and w.workspace and not w.workspace.special
    if reachable and not (here and w.address == here.address)
      and (not best or w.focus_history_id < best.focus_history_id) then best = w end
  end
  if best then hl.dispatch(hl.dsp.focus({ window = "address:" .. best.address })) end
end

-- Tools
key("SUPER + F", "Find a file", "hydro-ui find")
key("SUPER + O", "Open a job", "hydro-ui job-open")
key("SUPER + EQUAL", "Calculator (type a sum)", "hydro-ui calc")
key("SUPER + T", "Copy text from the screen", "hydro-ui text")
key("XF86Calculator", "Calculator", "hydro-ui calc")
key("PRINT", "Screenshot", "omarchy-capture-screenshot")
key("SUPER + SHIFT + F", "Files", { omarchy = "nautilus" })
key("SUPER + RETURN", "Terminal", { omarchy = "terminal" })

-- Voice. Hold, speak, let go.
hold("MENU", "Talk to Jarvis (hold Caps Lock)", "jarvis-ptt start", nil, "jarvis-ptt stop")
hold("F9", "Talk to Jarvis (hold F9)", "jarvis-ptt start", nil, "jarvis-ptt stop")
key("SUPER + MENU", "Dictate into any window (Super + Caps Lock)", "hydro-ui dictate")
key("SUPER + SHIFT + J", "Stop Jarvis", "jarvis-ptt cancel")

-- Menus and windows
-- Home is the shell's own first menu, opened without starting a process. In advanced
-- mode Omarchy's menu takes that place and Home becomes a menu beside it.
local file = io.open(home .. "/.config/omarchy/extensions/omarchy-menu.jsonc")
local beside = file and file:read("a"):find('"home": {', 1, true)
key("SUPER + SPACE", "Home menu", { menu = beside and "home" or "root" })
if exists(home .. "/.local/state/hydro/advanced") then
  key("SUPER + SHIFT + SPACE", "All of Omarchy's menu", { menu = "root" })
end
key("SUPER + ESCAPE", "Lock or shut down", { menu = "system" })
key("XF86PowerOff", "Lock or shut down", { menu = "system" }, { locked = true })
key("SUPER + CTRL + L", "Lock screen", "omarchy-system-lock")
key("SUPER + K", "Show these keys", "omarchy-menu-keybindings")
key("SUPER + W", "Close window", hl.dsp.window.close())
key("ALT + TAB", "Previous window", previous_window)
key("SUPER + comma", "Dismiss notification", { ipc = "notifications.dismissOne" })

-- Lid: lock on close, set up the screens again on open.
key("switch:on:Lid Switch", nil, "omarchy-system-lid-close", { locked = true })
key("switch:off:Lid Switch", nil, "omarchy-hyprland-monitor-clamshell", { locked = true })

require("default.hypr.bindings.media")     -- volume, brightness, play, touchpad
require("default.hypr.bindings.clipboard") -- Super + C, V, X in every app
for _, bind in ipairs(todo) do bind[1](table.unpack(bind, 2, 6)) end
hydro_keys_ready = true -- hyprland.lua falls back to Omarchy's keys without this
