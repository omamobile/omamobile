#!/bin/bash
# SPDX-License-Identifier: MIT
# The image installs linux-firmware-other only, so a USB Ethernet adapter on
# r8152 (RTL8153 and family) logged "Direct firmware load for
# rtl_nic/rtl8153a-4.fw failed with error -2". The package depends on
# linux-firmware-realtek, which carries rtl_nic/, so a fresh image and an
# updated phone both get it, on every device.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
fail() { printf 'not ok - %s\n' "$1" >&2; exit 1; }
pass() { printf 'ok - %s\n' "$1"; }
grep -Eq "^depends=\(.*[ \'\"(]linux-firmware-realtek[ \'\")]" PKGBUILD ||
  fail "omamobile-omarchy depends on linux-firmware-realtek (rtl_nic for USB Ethernet)"
pass "the package brings rtl_nic firmware for USB Ethernet adapters"
