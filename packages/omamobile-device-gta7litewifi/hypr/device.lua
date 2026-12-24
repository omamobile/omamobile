-- SPDX-License-Identifier: MIT
-- gta7litewifi renders with llvmpipe (no PowerVR userspace driver): keep the
-- compositor cheap. Installed as /usr/share/omamobile/hypr/device.lua, which
-- omamobile-shell's hypr/phone.lua loads last.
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
