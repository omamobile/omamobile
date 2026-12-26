<!-- SPDX-License-Identifier: MIT -->
# omamobile-device-dipper

This package configures the Mi 8's USB network, keeps Android partitions out
of desktop storage tools, disables the unstable CPU0 rail-collapse idle state,
transfers the hardware watchdog to systemd, and provides a `reboot-to` helper.

The runtime and reboot watchdog timeouts are 30 seconds, below the Dipper
`qcom_wdt` driver's 31-second limit.

It declares Mesa for the Freedreno graphics stack and the Qualcomm
QRTR userspace packages needed by the WLAN and modem stacks. Their services
are configured below; this package enables `rmtfs` and `tqftpserv` at boot.

The Dipper drivers request `a630_zap.mbn`, `ipa_fws.mbn`, `adsp.mbn`,
`mba.mbn` and `modem.mbn` under `qcom/sdm845/Xiaomi/dipper/`, `cdsp.mdt`
at the firmware root, and `venus.mbn` under `qcom/venus-5.2/`. The WCN3990
Bluetooth driver also needs `qca/Xiaomi/dipper/crnv21.bin` and
`qca/crbtfw21.tlv`. Obtain these files from the owner's own phone or firmware
image; none is included here.
Run `tools/extract-vendor-firmware -d dipper /path/to/local-backup` on a
local directory containing copied `vendor/`, `modem/` and `bluetooth/`
partition contents. It preserves the modem `.bNN` segments required by the
Qualcomm loader. `linux-firmware-qcom` supplies
generic Qualcomm firmware such as `a630_sqe.fw`; it does not supply these
Dipper-specific files. The
`[omamobile]` repository mirrorlist is installed for future package updates.
The kernel's SDM845 protection-domain mapper replaces the `pd-mapper` service.
The package starts `rmtfs` in read-only mode and `tqftpserv` at boot. On the
test phone, both had stopped after an upgrade to a package without their
service links; starting them brought Wi-Fi back and it associated again.
`rmtfs` is a hard dependency for that reason: the WCN3990's firmware lives in
the modem image on this SoC, so Wi-Fi needs the modem, and the modem needs
`rmtfs`. With it masked, `4080000.remoteproc` stays offline and no `wlan0`
appears at all.

Main's `rmtfs` 1.3 unit (#1215) drops `-s` and warns against it for external
MHI modems. The Mi 8's modem is instead an on-SoC MPSS remoteproc, which
`rmtfs` must start and stop; `-s` is the flag that does that. (Main's 1.3 also
sets `-o /var/lib/rmtfs`, which only names the working directory, not anything
MHI-specific.) A `rmtfs.service.d/10-omamobile-dipper.conf` drop-in resets
`ExecStart=` to `/usr/bin/rmtfs -r -P -s`, and the modem, and with it Wi-Fi,
comes up.

For the same reason the package loads the WLAN driver itself rather than
leaving it to udev. `ath10k_snoc` probes as soon as its device appears, before
the modem has started, and when the QMI lookup fails it gives up instead of
retrying, so Wi-Fi is missing until the next reboot; the modem restarts under
this phone's read-only EFS, so that race is lost often.
`omamobile-dipper-wlan.service` waits for the modem's remoteproc to stay
running and then loads the driver, and a `modprobe.d` entry keeps udev from
loading it first. If the modem never settles the driver is loaded anyway, so a
phone without one is no worse off.

The package installs the same device descriptor used by the build tools.

WCN3990 Bluetooth needs a public address before BlueZ can see it. A udev
trigger starts `omamobile-dipper-bt-addr` after the UART controller appears;
the helper retries until the management index is ready. It reads a private
`/var/lib/omamobile/bt-public-addr` (mode 600) when provisioned from the
owner's own backup. If absent, it creates one stable, locally administered
address on the phone. The address is never included in this package.

Dipper support remains RAM-boot only. The single `boot` partition and UFS
storage are not written by this package.

This package is built only when named explicitly in `tools/build-packages`.
The nightly repository must not publish it while the merged descriptor is
RAM-only: an update on the installed development root would replace its
persistent descriptor and remove its local SSH-ready guard. See
`device/dipper/NOTES.md` for the observed recovery.

The two UCM profiles under `vendor/alsa/ucm2` were written for this Mi 8
port from the phone's observed ALSA controls and tested capture/playback
routes; they were not copied from another device profile. Their source is
this package and their license is GPL-2.0-only (see `vendor/alsa/GPL-2.0`).

Suspend is untested and must stay disabled while booting an NFS root, since the
USB link carries the root filesystem.

The USB route uses metric 1000 for Dipper's NFS-root session, where USB carries
the root filesystem. The Pixel profiles use 2000 so Wi-Fi (metric 600) and
cellular (metric 700) stay preferred over USB.

## Build and test

```sh
tools/build-packages --local dipper packages/omamobile-device-dipper
packages/omamobile-device-dipper/test/all
```
