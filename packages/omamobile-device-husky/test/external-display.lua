-- SPDX-License-Identifier: MIT
-- hypr/device.lua under a stub hl.monitor. Run from the package directory.
local calls = {}
hl = { monitor = function(t) calls[#calls + 1] = t end }
local tmp = os.tmpname()
local function conf(text)
  local f = assert(io.open(tmp, "w")); f:write(text); f:close()
end
local function fail(msg) io.stderr:write("not ok - " .. msg .. "\n"); os.remove(tmp); os.exit(1) end
local function ok(msg) print("ok - " .. msg) end

-- the file runs once on load with its default path; point it at an empty conf
conf("")
local real_getenv = os.getenv
os.getenv = function(k) -- luacheck: ignore 122
  -- (one env name redirected to the test conf)
  if k == "OMAMOBILE_EXTERNAL_DISPLAY_CONF" then return tmp end return real_getenv(k) end
local M = dofile("hypr/device.lua")
if #calls ~= 0 then fail("no conf sets no rule") end
ok("no conf sets no rule")

conf("output=DVI-I-1\npanel=DSI-1\n")
calls = {}; M.apply(tmp)
local r = calls[1]
if not (r and r.output == "DVI-I-1" and r.mirror == "DSI-1" and #calls == 1) then fail("mirror is the default") end
ok("mirror is the default")

conf(" mode = extend \n output = DVI-I-1 \n panel = DSI-1 \n")
calls = {}; M.apply(tmp)
r = calls[1]
if not (r and r.position == "auto-right" and r.mirror == nil) then fail("extend rule") end
ok("extend sits right of the panel and does not mirror")

for _, c in ipairs({ "output=DSI-1\npanel=DSI-1\n", "output=DSI-1\npanel=DSI-1\nmode=extend\n",
                     "output=DVI-I-1\n", "output=DSI-1\nmode=extend\n", "output=X\npanel=Y\nmode=sideways\n",
                     "panel=DSI-1\n", "output=desc:Some Panel\npanel=DSI-1\n", 'output="DVI-I-1"\npanel=DSI-1\n',
                     "output=DVI-I-1 # usb\npanel=DSI-1\n" }) do
  conf(c); calls = {}; M.apply(tmp)
  if #calls ~= 0 then fail("no rule for: " .. c:gsub("\n", " ")) end
end
ok("no rule for the panel itself, no panel in either mode, a desc:/quoted/commented name, an unknown mode or no output")

local _, why = M.rule({ output = "DSI-1", panel = "DSI-1" })
if why ~= "output is the panel" then fail("self-mirror reason") end
ok("a self-mirror is refused with a reason")
os.remove(tmp)
calls = {}; M.apply(tmp)
if #calls ~= 0 then fail("a missing conf file sets no rule") end
ok("a missing conf file sets no rule")
