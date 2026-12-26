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

- **A new release:** tag `vX.Y.Z` on linux-auto, set `pkgver` here, put
  the tarball sha256 in `sha256sums`
  (`curl -sL https://github.com/waynenilsen/linux-auto/archive/refs/tags/vX.Y.Z.tar.gz | sha256sum`),
  and run `tools/build-packages packages/linux-auto`.
- **Build:** Blood 0.0.22 publishes `linux-x86_64` and `linux-arm64`
  compiler archives. The UI is Python + PyGObject, so qemu-user does not
  compile Rust or Node. `check()` runs the GTK-free controller tests.
- Pixel 7 Pro (`cheetah`, `aarch64`) is the reference device.
