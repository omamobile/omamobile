-- SPDX-License-Identifier: MIT
-- Nothing Phone (3a) (asteroids / A059) Hyprland settings, loaded last by
-- omamobile-shell's hypr/phone.lua.
-- Visionox RM69220 6.77" AMOLED: 1080x2392 @ 120 Hz (~388 ppi); scale 2.5
-- yields 432x956 logical pixels.
hl.monitor({
  output = "DSI-1",
  mode = "preferred",
  position = "0x0",
  scale = 2.5,
})
hl.config({
  misc = {
    vrr = 0,
  },
})
