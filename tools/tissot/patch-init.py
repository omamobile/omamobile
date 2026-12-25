#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
from pathlib import Path
import argparse

parser = argparse.ArgumentParser()
parser.add_argument("--check", action="store_true")
parser.add_argument("init", type=Path)
args = parser.parse_args()
s = args.init.read_text()
# Both the enforcement pass and the check for writable devices must
# include eMMC. Keep the actual guard entirely in the shared init.
for function in ("ufs_ro_pass", "ufs_unguarded"):
    body = s.partition(f"\n{function}() {{\n")[2].partition("\n}")[0]
    if ("/sys/block/mmcblk* /sys/block/mmcblk*/mmcblk*p*" not in body
            or "/dev/mmcblk*rpmb" not in body):
        raise SystemExit("tissot needs the shared eMMC guard (#1072)")
if "ram-rescue)" not in s:
    raise SystemExit("shared init lacks RAM rescue mode")
patches = (
    ("hostname omamobile\n",
     """# Keep watchdog handling active if qcom_wdt is present.
modprobe qcom_wdt 2>/dev/null || true
if [ -c /dev/watchdog0 ]; then
  watchdog -t 5 -T 30 /dev/watchdog0
fi
hostname omamobile
""", "hostname anchor"),
    ('dropbear -R -E -p 22 2>/dev/null && say "ssh: root@172.16.42.1"\n',
     """usb_addr=$(ip -o -4 addr show dev usb0 scope global | awk '{ sub(/\\/.*/, "", $4); print $4; exit }')
if [ -n "$usb_addr" ]; then
  dropbear -E -s -p "$usb_addr:22" -r /etc/dropbear/dropbear_ed25519_host_key 2>/dev/null && say "ssh: root@$usb_addr"
fi
""", "dropbear anchor"),
    ("no USB host, crashing in 20 s so ABL falls back to slot A",
     "no USB host; RAM-only probe will reboot in 20 s",
     "no-USB recovery message"),
)
for old, new, name in patches:
    if s.count(old) != 1:
        raise SystemExit(f"shared init changed: {name}")
    s = s.replace(old, new)
if not args.check:
    args.init.write_text(s)
