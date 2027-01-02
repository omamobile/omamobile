-- SPDX-License-Identifier: MIT
-- ASUS Zenfone 5 (X00QD, Adreno 509 / SDM636): keep Hyprland responsive on
-- mobile hardware by disabling blur, shadows, animations, and color management.
-- Installed as /usr/share/omamobile/hypr/device.lua, which omamobile-shell's
-- hypr/phone.lua loads last under pcall.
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
