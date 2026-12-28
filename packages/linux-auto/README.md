<!-- SPDX-License-Identifier: MIT -->
# linux-auto

Android Auto phone companion and Car Viewport Shell for Omamobile: a
`linux-auto` daemon, `linux-auto-ui` (GTK4/libadwaita), and
`linux-auto-car-shell` (landscape car viewport). The full tree lives in
[waynenilsen/linux-auto](https://github.com/waynenilsen/linux-auto)
(MIT); this package builds a pinned release from there.

Opt-in: `tools/build-packages` builds it only when named (`NAMED_ONLY`),
so it is not in the nightly image. Build and install it on the phone:

```sh
tools/phone-install-package packages/linux-auto
```

Installing it starts nothing: no unit is enabled, there is no udev rule, and
nothing listens. It runs when you open **Linux Auto** or run `linux-auto`.

## USB and the phone's SSH

The phone has one USB device controller, and `initramfs/init` gives it to the
gadget `g1`: the network link with SSH on 172.16.42.1 and the serial console,
which is also how a phone is recovered. Wired Android Auto needs the same
controller. `linux-auto usb` makes a second gadget (`linuxauto`) and asks for
the first controller it finds; `g1` already holds it, and configfs is root's,
so wired mode is not expected to work on an Omamobile phone yet. Don't unbind
`g1` to make room for it: that cuts SSH.

So the package leaves out two files of the release:

- `99-linux-auto-aoa.rules` and its helper, which start `linux-auto.service`
  on USB events even if you never enabled it;
- `hyprland-linux-auto.conf`, with the guide that says to `source` it (below).

`linux-auto.service` is installed but not enabled. It runs the wired mode and
restarts 2 s after each failure, so leave it off for now.

## Hyprland

Omamobile's Hyprland (0.57) reads Lua, and a `source = ...` line in it is a
syntax error. The package changes no Hyprland config. To let the companion
float at handset size instead of filling the screen, add this to the end of
`~/.config/hypr/looknfeel.lua`, after the line that loads Omamobile's
`phone.lua` (which maximizes every window):

```lua
hl.window_rule({
  match = { class = "^linux-auto$" },
  maximize = false, float = true, size = { 412, 915 }, center = true,
})
```

## Building

- Every input is pinned in `PKGBUILD`: the release and the Blood compiler for
  each architecture by sha256, and Blood's repository (the `proto`, `uint` and
  `zip` packages) by the commit in linux-auto's `package.lock`. The build runs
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
