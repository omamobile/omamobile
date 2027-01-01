-- SPDX-License-Identifier: MIT
-- oulu device hook for Hyprland: installed as /usr/share/omamobile/hypr/device.lua,
-- loaded last by omamobile-shell's hypr/phone.lua (pcall: an error here leaves
-- the shared phone rules in force).
--
-- Desktop readiness settings for the portrait NT37706 panel (1220x2712) and
-- the Goodix Berlin touchscreen (event1, DT touchscreen-size-x/y 1220x2712).

-- Portrait touch mapping: the single DSI output is native portrait, so the
-- touchscreen's identity axes match the panel (transform 0). No extra udev
-- calibration rule is installed; when omamobile-oulu-autorotate is enabled
-- it updates monitor transform and input.touchdevice.transform/output
-- together through hyprctl.
hl.config({ input = { touchdevice = { transform = 0 } } })

-- Scale check: 1220x2712 has gcd 4, so its only exact Hyprland logical
-- scales are 2 (610x1356), 4/3 (915x2034), 4 (305x678) and 1 (1220x2712);
-- scale 3 (406.67x904, the phone-shell layout) is rejected with "Invalid
-- scale passed to monitor ..., failed to find a clean divisor" and Hyprland
-- silently falls back to scale 2. Keep the intended scale 3 by disabling
-- Hyprland's clean-divisor check (debug:disable_scale_checks).
hl.config({ debug = { disable_scale_checks = true } })

-- Phone scale fallback: omamobile-setup-user writes scale 3 (its default for
-- non-tegu/gta7 devices) into ~/.config/hypr/monitors.lua on first login; no
-- /etc/skel file is shipped. If an older user profile still carries the stock
-- "auto" line, or has no monitors.lua yet, apply scale 3 here
-- (1220x2712 -> 406x904 logical) without overriding a numeric user choice.
local function oulu_monitor_scale_is_auto()
  local home = os.getenv("HOME") or ""
  local file = io.open(home .. "/.config/hypr/monitors.lua", "r")
  if not file then
    return true
  end
  local text = file:read("*a") or ""
  file:close()
  return text:find('local omarchy_monitor_scale%s*=%s*"auto"') ~= nil
end

if oulu_monitor_scale_is_auto() then
  hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 3 })
  hl.env("GDK_SCALE", "3")
end

-- Software rendering (no Panthor render node: the full-feature DTB leaves the
-- GPU node disabled, or oulu-renderer/OMAMOBILE_OULU_RENDERER says software):
-- keep the compositor and shell cheap on llvmpipe, as on gta7litewifi.
local oulu_renderer = os.getenv("OMAMOBILE_OULU_RENDERER") or ""
if oulu_renderer == "software" or os.getenv("LIBGL_ALWAYS_SOFTWARE") == "1" then
  hl.config({
    decoration = {
      blur = { enabled = false },
      shadow = { enabled = false },
    },
    animations = { enabled = false },
    render = {
      direct_scanout = 1,
      cm_enabled = false,
    },
    misc = {
      animate_manual_resizes = false,
      animate_mouse_windowdragging = false,
    },
  })
end

-- Screen blank/DPMS defaults stay in the shared phone rules/profile:
-- omamobile-shell's hypr/phone.lua disables key_press/mouse_move DPMS wake,
-- its profile shell.json sets idle {screensaver: 0, lock: 60}, and the lock
-- blanks through omarchy-brightness-display off/on (DPMS + bl_power).
