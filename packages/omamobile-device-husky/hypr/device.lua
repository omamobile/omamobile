-- SPDX-License-Identifier: MIT
-- husky's session hook, loaded by the shell's hypr/phone.lua under pcall.
-- Stage 5 of USB host mode: a monitor rule for a second DRM card (a USB
-- display adapter: GUD, UDL or evdi). Not yet run with a real adapter.
--
-- Add: Hyprland applies a monitor rule whenever an output with that name
-- connects, so one rule here covers the hotplug. With no name configured
-- this file sets nothing and Hyprland keeps its own default for a new output.
-- Remove: Hyprland drops the output on unplug; the rule stays and matches
-- nothing until the adapter comes back. Nothing to undo.
-- Screen off: bin/omamobile-external-display (dpms with a read-back).
--
-- The output names are not known yet (they depend on the adapter's driver),
-- so they come from /etc/omamobile/external-display, one key=value a line:
--   output=<name hyprctl monitors shows for the adapter>
--   panel=<the phone panel's name>     (required, both modes)
--   mode=mirror|extend                 (default mirror)
local M = {}

function M.read_conf(path)
  local conf = {}
  local f = io.open(path, "r")
  if not f then return conf end
  for line in f:lines() do
    local k, v = line:match("^%s*([%w_]+)%s*=%s*(.-)%s*$")
    if k and v ~= "" then conf[k] = v end
  end
  f:close()
  return conf
end

-- A plain connector name (DSI-1, DVI-I-1, Unknown-1). Anything else (desc:,
-- quotes, a trailing comment) is refused, so the panel guard below compares
-- like with like.
local function plain(name) return name ~= nil and name:match("^[%w%-_]+$") ~= nil end

-- The rule for one configuration, or nil and why not.
function M.rule(conf)
  local output, panel = conf.output, conf.panel
  local mode = conf.mode or "mirror"
  if not output then return nil, "no output set" end
  if mode ~= "mirror" and mode ~= "extend" then return nil, "unknown mode " .. tostring(mode) end
  -- panel is required in both modes: without it the guard cannot tell the
  -- panel from the adapter, and a rule could land on the panel itself
  if not panel then return nil, mode .. " needs panel" end
  if not plain(output) then return nil, "output is not a plain connector name: " .. output end
  if not plain(panel) then return nil, "panel is not a plain connector name: " .. panel end
  -- a rule naming the panel would rescale it, or ask it to mirror itself
  if output == panel then return nil, "output is the panel" end
  if mode == "extend" then
    return { output = output, mode = "preferred", position = "auto-right", scale = 1 }
  end
  return { output = output, mode = "preferred", position = "auto", scale = 1, mirror = panel }
end

function M.apply(path)
  local r, why = M.rule(M.read_conf(path))
  if r then
    hl.monitor(r)
  elseif why ~= "no output set" then
    print("omamobile: external display: " .. why)
  end
  return r, why
end

M.apply(os.getenv("OMAMOBILE_EXTERNAL_DISPLAY_CONF") or "/etc/omamobile/external-display")
return M
