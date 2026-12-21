<!-- SPDX-License-Identifier: MIT -->
# omamobile-modem-oulu (0.1.0)

Native oulu (MT6878) modem userspace path; **not enabled at boot** and
**not hardware-validated yet**. It deliberately contains no vendor
binaries, firmware, NV data or decompiled code. Offline unit/mock tests
cover the codecs, servers and safety gates; on-device bring-up is gated by
`RUNBOOK.md`.

Design and gates: `device/oulu/modem/USERSPACE-RE.md`,
`device/oulu/modem/USERSPACE-COMPLETE.md`,
`device/oulu/modem/user-tools/specs/{ccci-uapi,mipc-protocol,ril-ims-emergency}.md`,
`device/oulu/modem/user-tools/RUNBOOK.md`.

Files installed:

- `/usr/bin/oulu-modemd`: guarded native FS/RPC daemon. Serves
  `/dev/ccci_fs` (RAM-overlay FS, base snapshot read-only) and
  `/dev/ccci_rpc` (GPIO/EINT/ADC/DTSI/property/DRDI; refuses stock
  0x4015 para write). Requires `/etc/omamobile/oulu-modem-enable`;
  `state=start` needs `ENABLE_MODEM_START=yes` plus `--start-modem`.
  `--self-test` runs offline with no devices.
- `/usr/bin/oulu-probe`: read-only SIM/network probe; AT allowlist,
  ICCID/IMSI/IMEI redaction, `--mock` in-memory modem, radio write only
  with `--enable-radio-write`, emergency always refused.
- `/usr/bin/oulu-rild`: minimal native RIL bring-up JSON-line Unix socket
  service (not Android binder RIL); voice/SMS/data/IMS return
  not-implemented and emergency calls are hard-refused.
- `/usr/lib/oulu-modem/{oulu_mipc,oulu_ccci,oulu_telephony,oulu_rild}.py`:
  protocol/server/probe libraries (no third-party deps).
- `/usr/share/omamobile-modem/mipc-ids.tsv`: 989 MIPC ID names.
- `/etc/omamobile/oulu-modem.conf`: RAM overlay + char-device allowlist,
  `MODEM_IMAGE=` optional staged regular-file copy for DRDI, start gate no.
- `/usr/lib/systemd/system/omamobile-oulu-modemd.service`: hardened unit
  with cgroup `DevicePolicy=closed`, only `/dev/ccci_*` char devices (no
  block devices), `ConditionPathExists=/etc/omamobile/oulu-modem-enable`.
- `77-omamobile-oulu-mm-ignore.rules`: keeps ModemManager off raw CCCI
  nodes and `ccmni*` until a gated plugin exists.
- `/run/omamobile-modem/{ro,rw}` tmpfiles directories.

Owner provisioning (outside the repo, with the phone's own backups):
`/run/omamobile-modem/ro` must be a read-only snapshot of the owner's own
`nvdata`, `nvcfg`, `protect1/2`, `mcf_ota` content and firmware/md configs
(as needed by FS/RPC); `/run/omamobile-modem/rw` is tmpfs only. Never point
these at `/dev/block/*`, `nvram`, `nvdata`, `persist` or any real partition.
No persistent NV write path exists. Emergency calls are not supported;
keep stock Android slot A for calls/emergency.
