<!-- SPDX-License-Identifier: MIT -->
# oulu modem userspace on-device validation runbook

Status: 2026-12-19. **All steps below are for an attended, identity-gated
device session by the coordinator only.** Offline checks (U0) are safe on
any host. Nothing here was run on the phone by the userspace wave.

## 0. Hard safety rules (apply to every step)

- **Identity gate first.** Verify the attached device is the Moto Edge 2025
  **XT2519V / `oulu`** (`device/oulu/verify-device.sh` in the repository, or on Linux
  `/proc/device-tree/compatible` must contain `motorola,oulu` and
  `mediatek,mt6878`). Abort on any mismatch/ambiguity. `oulu-modemd`,
  `oulu-probe` (device mode) and `oulu-rild` (device mode) also check the
  DT identity and refuse on mismatch.
- **Offline unless explicitly assigned.** No USB/adb/fastboot/preloader in
  this wave; only the coordinator performs phone operations, one process
  on the device/USB at a time.
- **NV partitions are read-only.** Never open/write `modem*`, `mcf_ota*`,
  `nv*`, `md_sec`, `persist`, `prodpersist`, `protect*`, `tzapp*`,
  `carrier`, `proinfo`, `seccfg`, `frp`, `efuse*`, `otp`, `utags*` from
  Linux. Keep the storage guard active (`UFS_RW=""`). The FS server base
  snapshot (`/run/omamobile-modem/ro`) is **not** a live block device; all
  modem writes go to `/run/omamobile-modem/rw` (tmpfs). Never point
  `NV_ROOTS` or `MODEM_IMAGE` at `/dev/block/*`.
- **No radio writes without the explicit gate.** Radio-state changes
  require `--enable-radio-write` (and human approval for that step); no
  NV/EFS/IMSI/APN/SMS writes are implemented. `AT` is restricted to a
  read-only allowlist; emergency calls are refused; `state=start` requires
  `ENABLE_MODEM_START=yes` **and** `--start-modem`.
- **Never flash** `preloader`, `lk`, `modem*`, `mcf_ota*`, `vbmeta*`, or
  any partition for this userspace work. Firmware stays byte-exact stock;
  LK loads and verifies it before Linux boots.
- **No emergency-call claim/testing.** Never dial/test emergency numbers
  (112/911/000/...). Keep stock Android slot A bootable for calls and
  emergency; treat Omarchy as not an emergency phone.
- **No identifiers in logs/reports.** Redaction is on by default in
  `oulu-probe`; do not pass `--raw-identifiers` into shared logs. FS/RPC
  logging deliberately omits file contents and path details.
- **Baseline before any attended step:** coordinator records read-only
  SHA-256 checksums of `modem_a/b`, `mcf_ota_a/b`, `nvram`, `nvcfg`,
  `nvdata`, `md_sec`, `persist`, `prodpersist`, `protect1/2`, `tzapp_a/b`,
  `frp`, `proinfo`, `seccfg` from the owner's trusted source/off-repo
  backup; keep the log stream and a dead-man/hardware reset switch ready.
  Never write these partitions to "restore" anything.

## 1. U0 — offline build/unit/mock checks (safe now)

From `packages/omamobile-device-oulu` (package root):

```sh
bash test/all
# offline CLI demos:
python3 modem/src/oulu-probe --mock all --json
python3 modem/src/oulu-rild --self-test
python3 modem/src/oulu-modemd --self-test
# optional unit syntax check (uses existing /usr/bin path only in package):
systemd-analyze verify modem/omamobile-oulu-modemd.service
```

The offline suite also exercises the RAM-overlay FS/RPC servers, the
codecs, DRDI container parsing (synthetic regular-file fixture, no owner
image needed) and the enable-marker/emergency refusal gates.

Pass: `all offline user-tools tests passed`, no blobs/identifiers, gate
refusals exit non-zero, systemd unit hardening intact. `systemd-analyze`
may report a missing `/usr/bin/oulu-modemd` on a host without the package;
verify syntax/hardening tokens rather than installing just for the check.

## 2. U1 — read-only boot, modem driver disabled/absent

- Boot Omarchy with `mtk-ccci` not loaded (or node `status = "disabled"`).
- Identity gate passes. Confirm `/dev/ccci_*` absent, no modem sysfs
  state, no block/NV writes, checksums unchanged from baseline.
- Pass: clean console/SSH, no Oops/UFS/PMIC errors. Stop on any.
- Rollback: reboot to stock slot A/B; no writes were made.

## 3. U2 — driver probe only (no `state=start`)

- Coordinator enables the disabled modem DT fragment via the approved
  overlay and loads `mtk-ccci.ko`.
- Expect `state=off`, device nodes `/dev/ccci_fs`, `/dev/ccci_rpc`,
  `/dev/ccci_at`, `/dev/ccci_at2`, `/dev/ccci_mipc0..9`, `/dev/ccci_aud`
  and `ccmni0..7`; read-only sysfs `lk_tags`, `md_mem`, `smem`, `state`.
- Do **not** write `start` yet. Confirm `hdr_tbl_inf.errno == 0`, MD base
  inside `md_mem_usage`, `md_build_ver` matches
  `MT6878P_NR17.RC.MP.V18.6.6.P165.02.360R`.
- Also capture read-only DT/debugfs GPIO/EINT facts to replace provisional
  RPC tables (`/sys/kernel/debug/gpio`, DT `gpio_usage_mapping`).
- Stop on hang/Oops/SError/mismatch; rollback disable overlay/reboot.

## 4. U3 — RAM-only FS/RPC + gated `state=start`

Provisioning (owner/coordinator, off-repo data only):

1. Populate `/run/omamobile-modem/ro` as a **read-only snapshot copy** of
   the owner's own `nvdata`, `nvcfg`, `protect1/2` (if provided), `mcf_ota`
   content, and `/vendor/etc/md`/firmware copies as needed; permissions
   0500/0400 root. Do not mount or copy from live block devices into this
   tree during radio runtime; use the owner's existing trusted backup.
2. Verify `/run/omamobile-modem/rw` is tmpfs (0700 root) and
   `df -T /run/omamobile-modem/rw` says `tmpfs`. Empty it for a clean run.
3. Optional DRDI: place a regular-file copy of the owner's stock `modem.img`
   outside `/dev` (verify size/SHA-256 against the owner's manifest), set
   `MODEM_IMAGE=` in `/etc/omamobile/oulu-modem.conf`; it must be a regular
   file (daemon refuses block devices). Otherwise leave empty (RPC 0x4014
   returns error, modem may still boot if DRDI copy is optional; [U]).
4. Run `oulu-modemd --config /etc/omamobile/oulu-modem.conf --dry-run`:
   config OK, block devices denied, no start.
5. Create `/etc/omamobile/oulu-modem-enable` (human gate).
6. Start serving only first (either systemd unit or manual
   `oulu-modemd --config ...`); verify logs show "FS/RPC handlers ready
   (serving only; no state=start)" and no tracebacks. **Only one process
   may own `/dev/ccci_fs` + `/dev/ccci_rpc`** (driver single-opener).
7. To start the modem, stop the serving-only instance and run with the
   double gate:
   `oulu-modemd --config /etc/omamobile/oulu-modem.conf --start-modem`
   (and `ENABLE_MODEM_START=yes` in config). Through systemd, add a
   drop-in overriding `ExecStart` to include `--start-modem`
   (`systemctl edit omamobile-oulu-modemd.service`, then
   `ExecStart=` and `ExecStart=/usr/bin/oulu-modemd --config
   /etc/omamobile/oulu-modem.conf --start-modem`); the unit keeps `/sys`
   writable and tmpfiles owns `/run/omamobile-modem/{ro,rw}` so a stop
   does not remove the owner snapshot. State write happens in a worker
   thread while FS/RPC are served.
8. Watch for HS1 (`state=wait_hs1`), HS2 (`wait_hs2`, FS/RPC traffic
   answered), then `state=ready` and `/sys/kernel/ccci/boot` = `md1:4`
   within <=120 s.

Pass: `ready`, FS/RPC answered during HS2, no block/NV checksum change,
no WDT/exception, audit shows daemon opened only `/dev/ccci_fs`/`rpc` and
never `/dev/block/*`. Stop/rollback on HS timeout, WDT, exception, checksum
change, or any block-device attempt: stop daemon, disable marker, remove
overlay, reboot stock, re-check checksums. Never restore by flashing.

## 5. U4 — AT/SIM/network read-only probes

With the daemon running and modem `ready` (serving-only or started):

```sh
# read-only, redacted; --json optional
oulu-probe --json capabilities
oulu-probe --json sim
oulu-probe --json net
oulu-probe --json radio
oulu-probe --json at 'AT+CFUN?'
# optional MIPC read (schema inferred):
oulu-probe --json net --mipc-net
```

Only allowlisted AT commands are accepted (`AT`, `ATI`, `AT+CFUN?`,
`AT+CPIN?`, `AT+CCID`/`AT+ICCID`, `AT+CIMI`, `AT+CREG?`, `AT+CEREG?`,
`AT+CGATT?`, `AT+CSQ`, `AT+COPS?`, `AT+CGSN`, `AT+CGMM`, `AT+CGMR`).
`AT+CCID`/`CIMI`/`CGSN` are redacted; keep `--raw-identifiers` out of logs.
No PIN retries beyond user-entered attempt; no SMS/SMS storage reads/writes.

Pass: responses sane, SIM detected (if inserted), registration/signal
fields present, checksums unchanged. Stop on garbage/timeout/reset/
exception.

Optional native RIL service check (same session):

```sh
oulu-rild --mock --self-test                 # offline only
oulu-rild --once ril.getCapabilities         # device mode, identity-gated
oulu-rild --once ril.getSimStatus
oulu-rild --once ril.emergencyDial --params '{"number":"112"}'
# MUST return error -32002 and send nothing to the modem
```

For the socket service: `/run/omamobile-modem/rild.sock` mode 0600; start
`oulu-rild` (add `--enable-radio-write` only for an approved radio-state
test). Never test emergency numbers.

Radio-state gate test (only with explicit approval; state change, no NV
write): `oulu-probe --enable-radio-write set-radio off`, verify response
result 0, then `set-radio on`; check checksums unchanged. Default remains
refused without the flag.

## 6. U5+ — not ready (separate gates)

| Gate | Feature | State |
| --- | --- | --- |
| U5 | SMS send/receive | not implemented; needs MIPC SMS schema/AT test SIM, user-approved number; no MMS |
| U6 | Data bearer (ccmni) | not implemented; needs AT+EIF vs MIPC DATA_ACT_CALL validation on NR17, networkd per-bearer, no default route until enabled |
| U7 | Voice/speech | not implemented; `/dev/ccci_aud` present, raw audio/speech path/call approval missing; never test emergency numbers |
| U8 | IMS/VoLTE/VoWiFi | blocked; needs separate design/container; see `specs/ril-ims-emergency.md`; keep stock slot A for calls/emergency |

## 7. Rollback (every gate)

1. Stop `oulu-modemd`/`oulu-rild` (do not leave a second opener).
2. If modem running, coordinator writes sysfs `state=stop` (driver clean
   stop; no auto reset loop).
3. Remove `/etc/omamobile/oulu-modem-enable`, unload/disable `mtk-ccci`,
   discard `/run/omamobile-modem/rw` tmpfs contents (keep the owner's
   read-only `/run/omamobile-modem/ro` snapshot; the unit does not delete
   the tmpfiles-managed `/run/omamobile-modem` tree on stop).
4. Re-check partition checksums read-only; expected unchanged.
5. Reboot stock Android (slot A/B) for calls/emergency; never flash or
   write NV/modem partitions to roll back Omarchy userspace changes.
