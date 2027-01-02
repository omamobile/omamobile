-- SPDX-License-Identifier: MIT
-- Xiaomi POCO F5 (marble): Visionox 36_0d_0b 1080x2400 @ 120 Hz AMOLED
-- running natively on Qualcomm Adreno 725 (Freedreno / Turnip).
-- Loaded last by omamobile-shell's /usr/share/omamobile/shell/hypr/phone.lua.

-- 1080 / 2.5 = 432x960 logical: crisp phone density matching Omamobile's layout.
hl.monitor({
  output = "DSI-1",
  mode = "1080x2400@120",
  position = "0x0",
  scale = 2.5,
})

hl.env("GDK_SCALE", "2")

-- Bind Goodix GT9916 touchscreen explicitly to DSI-1.
hl.device({
  name = "goodix-berlin-capacitive-touchscreen",
  output = "DSI-1",
  transform = 0,
  enabled = true,
})

hl.config({
  render = {
    cm_enabled = false,
  },
  misc = {
    vrr = 0,
    disable_hyprland_logo = true,
    disable_splash_rendering = true,
  },
})
