<!-- SPDX-License-Identifier: MIT -->
# Native Settings foundation

A native Qt Quick application with mobile navigation, search, a live Omarchy
palette and a read-only About page. It shows the model, operating system, kernel,
architecture, memory, root-filesystem capacity and installed package versions.
Unknown values remain unavailable. It opens from the desktop launcher.

This package contains the read-only foundation and one settings page, Display
(brightness and, where the monitor lists more than one, the refresh rate; the
refresh rate changes the running session only: turning the phone makes
auto-rotate apply the monitor's preferred mode again, and a session restart or a
reload of Hyprland's config does too). The page runs
`backends/display.sh` through a fixed-argument runner, with no shell string.
A second page, Battery, sets the charge limit: a "Limit charging" switch turns
it on or off (off is 100 %), and a slider picks where charging stops, from 50
to 100 % in steps of 5, applied when it is let go (dragging it to 100 turns the
limit off; turning it back on starts from 80 %). It does this only
on a phone whose device package declares one in
`/usr/share/omamobile/charge-limit.conf` (a line `supply=NAME`;
omamobile-device-husky ships it for `max77759-charger`) and only while that
supply has `charge_control_end_threshold`. Everywhere else the Battery row is
hidden (the catalog row's `"requires": "charge"`: Settings runs
`backends/charge.sh get` at start and shows the row only on
`{"available":true}`), and the backend and the helper write nothing. The row
appears only if the charger was there when Settings started: a charger that
shows up later needs Settings to be started again. The page
runs `backends/charge.sh`, which starts `omamobile-charge-limit@N.service`; the
polkit rule `50-omamobile-charge-limit.rules` lets the active local user start
those eleven instances only (50 to 100 in steps of 5). The service runs `libexec/charge-limit` as root,
which checks the declaration, writes the charger (start threshold 0, then the
end threshold) and only then saves the value to `/etc/omamobile/charge-limit`.
The device package that declares the limit also ships the udev rule and
`omamobile-charge-limit-apply.service`, which run the same helper without an
argument when the charger appears, to apply the saved value at boot. The
Pixel 9a's limit (`omamobile-device-tegu`, from `/etc/omamobile/charge-limit`
by its own script) is not declared, so Settings leaves it alone. On husky the
row stays hidden today: omamobile-device-husky blacklists `max77759_charger`
(`omamobile-max77759.conf`), so there is no `max77759-charger` power supply
until that blacklist is lifted on a kernel with
omamobile/linux-omamobile#266. omamobile-device-cheetah declares
`max77759-charger` too (0.1.63): the Pixel 7 Pro loads the charger at boot,
so its row appears on the first kernel release with #266.

A third page, Accessibility, sets the text size (12, 14, 16 or 18 px) and turns animations on or off, each through
Omarchy's own command: `omarchy-display-text-size` (the shell's font base-size, GTK's text-scaling-factor and the
terminals' font size) and `omarchy-hyprland-toggle no-animations` (also blur and shadows; Hyprland reloads). The page
runs `backends/accessibility.sh`, which reads the size back from `~/.config/omarchy/shell.toml` and the animations from
the running Hyprland, and puts the flag back when Hyprland didn't take it (with no running Hyprland it keeps the flag for the next start and says so). A control whose command is missing isn't shown.

An Ethernet page is for a USB Ethernet adapter (an RTL8153 through
r8152 on the Pixel 8 Pro, for one). Its row is always on the top level: dimmed
and closed with "No cable / no adapter" while NetworkManager has no wired
device, dimmed but open with an adapter and no cable, and otherwise showing
"Connected, 1000 Mb/s" or "Disconnected". Settings reads it at start, on each
return to the top level and every 5 s while the top level is on screen; the
page reads it every 3 s while open, so plugging an adapter or a cable in or out
shows. The page shows the link speed, the IPv4 and IPv6 addresses, gateways and
DNS servers (the hardware address only after a tap), connects and disconnects
the adapter, and sets IPv4 (Automatic or Manual: address/prefix, gateway, DNS
servers), IPv6 (Automatic, Manual or Disabled), the MTU and whether the
connection is metered. It runs `backends/ethernet.sh`, which calls `nmcli` and
changes the profile the adapter is using, else a saved wired profile for it,
else a new one named "Ethernet", and brings an active profile up again so the
change applies. The backend checks every value first (Python's `ipaddress`:
an address with its prefix, not the network or broadcast address, a gateway in
the same subnet or, for IPv6, link-local, one to four DNS servers, an MTU of 0
for automatic or 576 to 9000), and it never picks the USB gadget link to the
computer (`usb*`, `rndis*`, a `g_*` driver). The runner lets only this tool
pass addresses (`[a-zA-Z0-9.:/,-]`, "-" for an empty field) and the others
keep their word-only arguments. The changes go through NetworkManager's own
polkit rules for the session's user; Settings adds none. Without `nmcli` the
row stays dimmed.

Omarchy's existing tools continue to provide the other settings changes. Wi-Fi, wallpaper, app management and
recording controls are separate future contributions with their own runtime
contracts and tests; this catalog does not offer those routes.

Back (Escape, which the phone shell's edge swipe sends, and the Back button)
leaves a search, then goes up one page. At the top level Escape shows the home
screen through the shell's `omamobile-home` and Settings stays open; it used to
close the app. Without that command nothing happens.

The About page shows the device facts in two columns (the kernel version on a
line of its own), a Credits row, a Disclaimer row and a one-line note. The
Disclaimer page (`app/DisclaimerPage.qml`) states the project's status, that
support differs per phone (docs/DEVICES.md), what installing erases, and the MIT
licence's no-warranty line; each part restates LICENSE, README.md,
docs/INSTALL.md or docs/DEVICES.md, so change it there first. Credits opens a
page listing the people who work on Omamobile by GitHub login only (no names,
no emails), read from `app/credits.json`, which `tools/gen-credits.py` writes
from GitHub's contributor lists of omamobile/omamobile and the family's other
repositories (`FAMILY_REPOS` in the script) and the authors of merged pull
requests to omamobile/linux-omamobile. To refresh it, run `tools/gen-credits.py`
(needs an authenticated `gh`) and commit the file;
`test/credits.py` checks its format. Credits and Disclaimer are also found by search.

Build with `bin/build`, test with `test/all`, and stage with `install DESTDIR`.
Checked-in application sources live in `app/`; `src/` remains makepkg’s
extracted-source directory.
The build and test directories can be selected using
`OMAMOBILE_SETTINGS_BUILD_DIR` and `OMAMOBILE_SETTINGS_TEST_BUILD_DIR`.
`omamobile-settings --check` validates the catalog without opening a window.
`--version` prints the version from the package build.
`--preview` displays neutral fictional device information; `--page about` opens
the implemented detail page directly.

The application reads the current theme's colors.toml and observes atomic theme
replacements. Rounded corners follow Hyprland's read-only decoration:rounding
option. Apart from the Display page's live refresh rate and the Accessibility page's animations switch (Omarchy's own toggle, which reloads Hyprland) it does not change compositor settings. A session D-Bus service handles
repeat launches.

Copyright 2026 Marsel Nenaj, MIT; see LICENSE. Extracted from my own native
Settings worktree, with Codex assistance; the application code is my MIT-licensed
work. Omarchy's theme and desktop APIs
remain the work of their upstream authors, including David Heinemeier Hansson;
this package does not claim authorship of those interfaces.

Tests run the D-Bus entrypoint in a separately compiled fixture which supplies
neutral data through DeviceInfoController's preview constructor. The D-Bus
registration and repeat-launch paths stay unchanged. Tests do not read real
hardware/model paths or run the host's package query.
