<!-- SPDX-License-Identifier: MIT -->
# omamobile-fingerprint

Runs the device's vendor fingerprint HAL and storage proxy inside a mount and
PID namespace chroot, bridged to `fprintd`'s `omamobile_udfps` driver.

## Pixel 7a (lynx)

The lynx profile selects the Goodix G7, Berlin touchscreen and 1080 × 2400
S6E3FC5 panel at 60 Hz. It requires the matching kernel, display support
and the owner's own vendor files. Installing the profile alone does not
provision the reader. Never reuse another device's secure storage.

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
