<!-- SPDX-License-Identifier: MIT -->
# strum

A touch-first Spotify player for Omamobile: one native Blood program, a
car window (`strum --car`), and MPRIS. The full tree lives in
[waynenilsen/strum](https://github.com/waynenilsen/strum); this package
builds a pinned commit from there. Strum has no release tags yet, and
its repository has no LICENSE file; the vendored `pkg/ui` and `pkg/abi`
are MIT.

Opt-in: `tools/build-packages` builds it only when named (`NAMED_ONLY`),
so it is not in the nightly image. Build and install it on the phone:

```sh
tools/phone-install-package packages/strum
```

- **A new pin:** set `_commit` to a strum SHA, set `pkgver` to
  `0.0.0.rYYYYMMDD.<7-char>`, put the tarball sha256 in `sha256sums`
  (`curl -sL https://github.com/waynenilsen/strum/archive/SHA.tar.gz | sha256sum`),
  and run `tools/build-packages packages/strum`.
- **Build:** Blood 0.0.21 publishes `linux-x86_64` and `linux-arm64`
  compiler archives. `prepare()` fetches that toolchain when `blood` is
  not on PATH, and fetches wgpu-native v29.0.1.1 for the host (GitHub
  digest checked). `check()` runs `blood test core diary live sim`
  (in-memory; no window).
- **Not in the package:** Spotify Soloist (Strum fetches it at runtime
  into `~/.local/share/strum`; Premium; glibc 2.38 or newer). Playing
  has not been tried with a real account. Touch on Wayland compiles but
  has not been run on a touchscreen.
- Pixel 7 Pro (`cheetah`, `aarch64`) is the reference device.
