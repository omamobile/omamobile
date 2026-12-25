# SPDX-License-Identifier: MIT
# The one rule for "a real keyboard is connected", shared by backends/lock.sh and omamobile-keyboards-state
# (whose state file the shell's bar reads). A keyboard is an input device udev marks ID_INPUT_KEYBOARD=1 on
# the Bluetooth bus (0005, uhid included) or on USB (0003) outside /devices/virtual/input (uinput devices
# can claim USB), that also has the letter keys and space, and a name that is not empty and not a known
# security token or barcode scanner. The built-in keys, the on-screen keyboard and virtual devices are left
# out. sysfs and udev stand in for /sys and /run/udev/data in tests.
import os, re, struct

LONG_BITS = struct.calcsize("l") * 8
NEEDED = list(range(16, 26)) + list(range(30, 39)) + list(range(44, 51)) + [57]  # Q..P, A..L, Z..M, space
NOT_KEYBOARDS = re.compile(r"yubikey|yubico|nitrokey|solokey|onlykey|token|barcode|scanner", re.I)

def _read(p):
    try:
        with open(p, errors="replace") as f: return f.read().strip()
    except OSError: return None

def keyboards(sysfs="/sys", udev="/run/udev/data"):
    """Names of the real keyboards connected now, one per event node, in event-node order."""
    base = os.path.join(sysfs, "class/input")
    try: names = sorted(os.listdir(base), key=lambda n: (len(n), n))
    except OSError: return []
    found = []
    for ev in names:
        if not ev.startswith("event"): continue
        d = os.path.join(base, ev)
        dev, bus = _read(d + "/dev"), _read(d + "/device/id/bustype")
        if not dev or not bus: continue
        data = _read(os.path.join(udev, "c" + dev)) or ""
        if "E:ID_INPUT_KEYBOARD=1" not in data.splitlines(): continue
        path = os.path.realpath(d + "/device")
        if bus == "0005": pass
        elif bus == "0003" and "/devices/virtual/input/" not in path + "/": pass
        else: continue
        name = _read(d + "/device/name")
        if not name or NOT_KEYBOARDS.search(name): continue
        caps = (_read(d + "/device/capabilities/key") or "").split()
        try: bits = sum(int(w, 16) << (i * LONG_BITS) for i, w in enumerate(reversed(caps)))
        except ValueError: continue
        if all(bits >> k & 1 for k in NEEDED): found.append(name)
    return found
