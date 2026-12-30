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

## Motorola Edge 50 Fusion (`cusco`)

`tools/extract-fingerprint-vendor-cusco` takes Motorola's files from the owner's
own firmware or phone copy and checks their SHA-256. `prebuilt/omamobile-fp-*-cusco`
and `prebuilt/cusco-lib64` are optional and built by the owner
(`fingerprint/Makefile.cusco`). The calibration is copied on the phone, from
`persist`, which is only read.
`omamobile-fp-chroot-cusco` doesn't use `qseecomd` and refuses to start if
trusted apps could write to RPMB. It also creates `/run/faillock/USER`, which
makes the password's limit on the lock screen apply, shared with `sudo` and
logins: see `device/cusco/FINGERPRINT-PLAN.md`.
