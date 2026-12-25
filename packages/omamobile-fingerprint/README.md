<!-- SPDX-License-Identifier: MIT -->
# omamobile-fingerprint

Runs the device's vendor fingerprint HAL and storage proxy inside a mount and
PID namespace chroot, bridged to `fprintd`'s `omamobile_udfps` driver.

## Prebuilt Bionic helpers

The Pixel prebuilts (`prebuilt/omamobile-fp-shim.so` and
`prebuilt/omamobile-fp-bridge`) are required by `./install`.

For the Samsung Galaxy S20 FE (`r8q`), `prebuilt/omamobile-fp-shim-r8q.so` and
`prebuilt/omamobile-fp-bridge-r8q` are optional and built by the owner from
their own extracted vendor image (`tools/extract-fingerprint-vendor-r8q` and
`fingerprint/Makefile.r8q`), then copied into `prebuilt/` before packaging.

## Samsung Galaxy S20 FE (`r8q`) QSEE opt-in

Because `qseecomd` binds the UFS RPMB device inside the chroot,
`omamobile-fp-chroot-r8q` refuses to start unless `/etc/omamobile/fp-qsee-enable`
exists. Create that file explicitly once the phone is provisioned and you want
to opt in to QSEE fingerprint authentication.

## Pixel 8 Pro (`husky`): `adopt-tdp`

husky's storage proxy writes `/var/lib/omamobile-fp/tdp.img`, so the guard
records its new hash when a run stops, and the next start adopts a change
left by a run that never stopped cleanly, if `tdp.img` is newer than that
run's in-use mark. A `tdp.img` written by our own runs before the in-use mark
existed can be adopted by hand, as root, with fingerprint not running this
boot:

```sh
systemctl mask omamobile-fp && reboot
/usr/lib/omamobile-fp/omamobile-fp-chroot adopt-tdp --linux-wrote-it
systemctl unmask omamobile-fp && reboot
```

Only if this phone's `tdp.img` was written by our own fingerprint runs, never
by anything else. It is refused if `trusty_persist` no longer matches its
record (stock Android ran). It does not check mtimes, so it is also the way out when an
honest unclean run is refused for an older mtime (a clock stepped back, or a
new mtime lost in a hang). It is not limited to once: it trusts whoever runs
it.
