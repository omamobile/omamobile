<!-- SPDX-License-Identifier: MIT -->
# linux-auto

Android Auto phone companion and Car Viewport Shell for Omamobile: a
`linux-auto` daemon, `linux-auto-ui` (GTK4/libadwaita), and
`linux-auto-car-shell` (landscape car viewport). The full tree lives in
[waynenilsen/linux-auto](https://github.com/waynenilsen/linux-auto);
this package builds a pinned release from there.

Opt-in: `tools/build-packages` builds it only when named (`NAMED_ONLY`),
so it is not in the nightly image. Build and install it on the phone:

```sh
tools/phone-install-package packages/linux-auto
```

Installing it starts nothing: no unit is enabled, the udev rule only gives
the logged-in user access to `/dev/usb_accessory`, and nothing listens. It
runs when you open **Linux Auto** or run `linux-auto`.

## Licence

GPL-3.0-or-later as a whole (`COPYING`), with an MIT user interface. The
protocol code is derived from [AARE](https://github.com/prototux/AARE)
(compared at commit `9a82bb0`) and its
[aasdk](https://github.com/opencardev/aasdk) message definitions, Copyright
(C) 2018 f1x.studio (Michal Szwaj) and the OpenCarDev community, both
GPL-3.0-or-later. `docs/provenance.md` in linux-auto, installed in
`/usr/share/doc/linux-auto/`, lists it file by file.

## USB and the phone's SSH

The phone has one USB device controller, and `initramfs/init` gives it to the
gadget `g1`: the network link with SSH on 172.16.42.1 and the serial console,
which is also how a phone is recovered. linux-auto leaves it alone:

- `linux-auto usb` and `linux-auto.service` use only `/dev/usb_accessory`. On
  a kernel without that device systemd skips the service, and the command
  exits with status 69, so wired Android Auto doesn't work there.
- `linux-auto usb --mode gadget` would need the controller for itself. It
  refuses while any other gadget exists, so it always refuses on Omamobile.
  Don't remove `g1` to make room for it: that cuts SSH.

`linux-auto.service` is installed but not enabled.

## Hyprland

The package changes no Hyprland config. The car screen is a compositor of its
own (labwc or sway), but an omaphone or omamessages that can't open a window
there yet opens its car window on the phone. To keep those windows on a
workspace of their own, add this to the end of
`~/.config/hypr/looknfeel.lua`, after the line that loads Omamobile's
`phone.lua` (which maximizes every window):

```lua
dofile("/usr/share/linux-auto/hyprland-linux-auto.lua")
```

Take the line out before you remove the package, or Hyprland reports an error
for the missing file.

## Building

- Every input is pinned in `PKGBUILD`: the release and the Blood compiler for
  each architecture by sha256, and Blood's repository (the `proto` package) by
  the commit in linux-auto's `package.lock`. The build runs
  offline once makepkg has fetched them. The compiler is about 130 MB and the
  repository about 250 MB.
- **A new release:** tag `vX.Y.Z` on linux-auto, set `pkgver` and reset
  `pkgrel` here, put the tarball's sha256 in `sha256sums`
  (`curl -sL https://github.com/waynenilsen/linux-auto/archive/refs/tags/vX.Y.Z.tar.gz | sha256sum`),
  and run `tools/build-packages packages/linux-auto`.
- **A new Blood:** set `_bloodver`, `_bloodcommit` (from `package.lock`) and
  both compiler checksums (from the Blood release's `SHA256SUMS.txt`).
  `prepare()` stops if the commit and the lock disagree.
- The UI is Python + PyGObject. `check()` runs the GTK-free controller tests.
- Pixel 7 Pro (`cheetah`, `aarch64`) is the intended device. Neither Android
  Auto with a car nor this package has a recorded test on a phone yet.
