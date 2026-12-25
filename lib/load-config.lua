-- Load a Hyprland Lua config with no compositor and print what it asks for:
--   bind <tab> keys <tab> press|release <tab> what it runs <tab> description <tab> file:line
--   rule <tab> the window rule <tab> file:line
--   start <tab> command run at login
--   error <tab> a mistake in one of the files
-- usage: lua load-config.lua ~/.config/hypr/hyprland.lua     (HOME chooses whose)
-- It finds mistakes in the Lua and in what the config asks for. Only Hyprland itself
-- can judge option names and values, so apply asks Hyprland too, after the reload.
local binds, rules, starts = {}, {}, {}

local function text(value, depth)
  depth = depth or 0
  if type(value) ~= "table" then return tostring(value) end
  if value.__name then return value.__name end
  if depth > 3 then return "{...}" end
  local keys, out = {}, {}
  for key in pairs(value) do keys[#keys + 1] = key end
  table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
  for _, key in ipairs(keys) do out[#out + 1] = tostring(key) .. "=" .. text(value[key], depth + 1) end
  return "{" .. table.concat(out, ",") .. "}"
end

-- Stands for any part of Hyprland: hl.dsp.window.close() becomes the text of that call.
local function stub(name, done)
  return setmetatable({ __name = name }, {
    __index = function(_, key) if type(key) == "string" and not done then return stub(name .. "." .. key) end end,
    __call = function(_, ...)
      local args = {}
      for i = 1, select("#", ...) do args[i] = text((select(i, ...))) end
      if name == "hl.dsp.exec_cmd" then return stub(args[1], true) end -- a plain command
      return stub(name .. "(" .. table.concat(args, ", ") .. ")", true)
    end,
  })
end

-- The first line outside this file and Omarchy's helpers that led here.
local function where()
  for level = 3, 9 do
    local info = debug.getinfo(level, "Sl")
    if info and info.currentline > 0 and not info.source:find("helpers.lua", 1, true)
      and not info.source:find("load-config", 1, true) then return info.source:sub(2) .. ":" .. info.currentline end
  end
  return "?"
end

local function mistake(message) print("error\t" .. (tostring(message):gsub("%s+", " "))) end

-- The option names Hyprland itself knows, so a misspelt one is caught here too.
local options, list = {}, io.open("/usr/share/hypr/stubs/hl.meta.lua")
for option in (list and list:read("a") or ""):gmatch("\n%-%-%-| \"([%w_.]+)\"") do options[option] = true end

local function check_options(settings, prefix, from)
  for name, value in pairs(settings) do
    local option = prefix .. tostring(name)
    if not options[option] then
      if type(value) == "table" then check_options(value, option .. ".", from)
      else mistake(from .. ": there is no option " .. option) end
    end
  end
end

hl = setmetatable({
  config = function(settings) if next(options) then check_options(settings, "", where()) end end,
  bind = function(keys, action, options)
    binds[#binds + 1] = { keys = keys, action = action, options = options or {}, from = where() }
    return stub("bind")
  end,
  unbind = function(keys)
    for i = #binds, 1, -1 do if binds[i].keys == keys then table.remove(binds, i) end end
  end,
  window_rule = function(rule) rules[#rules + 1] = { text(rule), where() }; return stub("rule") end,
  on = function(event, run) if event == "hyprland.start" then starts[#starts + 1] = { run, where() } end end,
}, { __index = function(_, key)
  -- A config being tested has no windows, screens or plugins.
  if key:match("^get_.*s$") then return function() return {} end end
  if key:match("^get_") then return function() end end
  return stub("hl." .. key)
end })

-- Like Hyprland, note a mistake in a required file and carry on with the rest.
local plain_require = require
function require(name)
  if package.loaded[name] or not package.searchpath(name, package.path) then return plain_require(name) end
  local ok, result = pcall(plain_require, name)
  if ok then return result end
  mistake(result)
  package.loaded[name] = {}
  return {}
end

local ok, problem = pcall(dofile, arg[1])
if not ok then
  io.stderr:write(tostring(problem), "\n")
  os.exit(1)
end

local function line(...) print((table.concat({ ... }, "\t"):gsub("\n", " "))) end
for _, bind in ipairs(binds) do
  local command = o and o.bind_commands and o.bind_commands[bind.action]
  line("bind", bind.keys, bind.options.release and "release" or "press", command or text(bind.action),
    bind.options.description or "", bind.from)
end
for _, rule in ipairs(rules) do line("rule", rule[1], rule[2]) end
hl.exec_cmd = function(command) line("start", command) end
for _, start in ipairs(starts) do
  if start[2]:find("/.config/hypr/", 1, true) then pcall(start[1]) end
end
