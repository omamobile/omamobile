<!-- SPDX-License-Identifier: MIT -->
# Moto Edge 2025 (`oulu`) — fingerprint userspace plan (JiiOV primary, Goodix GF9578 alternate)

Status (2026-12-31): **OFFLINE DESIGN + BRING-UP ARTIFACTS, SHIPPED IN
`packages/omamobile-device-oulu` 0.2.4-7.** No phone, USB, adb, fastboot, TEE,
sensor, flash or reboot was touched by this PR. The files under
`packages/omamobile-device-oulu/fingerprint/userspace/` are staged by the
package as installed but NOT enabled, gated on `/etc/omamobile/fp-oulu-enable`;
no vendor blob, TA, HAL, `mcRegistry`, firmware, template, calibration file or
identifier is in this tree. Offline validation
(`packages/omamobile-device-oulu/fingerprint/userspace/validate.sh`, invoked by
`packages/omamobile-device-oulu/test/all`) passes (syntax, udev, systemd, PAM
helper, mock/HAL bridge protocol, runner preflight/env-gating; see §10). Every
device step below is gated and attended.

**Goal.** Make enroll/verify/unlock on Omarchy's lock screen (and sudo/polkit)
work on oulu without weakening stock persistent/TEE state, and state honestly
when it cannot yet work.

**Path abbreviations**

| Prefix | Meaning |
| --- | --- |
| `F/` | `packages/omamobile-device-oulu/fingerprint/` |
| `FU/` | `F/userspace/` (packaged bring-up tree) |
| `P/` | repository root (`omarchy-mobile`) |

Labels: **[V]** verified against a cited repository file/source; **[I]**
inference to check on hardware; **[U]** unknown/blocked until a gate.

Controllers cited: `packages/omamobile-fingerprint` (Pixel/Trusty reference),
`packages/libfprint` (`omamobile_udfps` virtual driver), `fingerprint/bridge`
(bionic Android bridge), `packages/omamobile-shell` (`omamobile.fingerprint`
plugin + `omamobile-fp-enroll`), `packages/omamobile-omarchy` (lock PAM
preservation), `tools/extract-oulu-firmware` (owner-side staging); oulu
hardware/TEE facts are recorded inline in this plan,
`CHROOT-HAL-CLOSURE.md` and `VALIDATION-RUNBOOK.md`.

---

## 1. Ground rules and current hard limits

- **No vendor blobs compiled/committed/packaged.** The vendor `mcRegistry`
  (TAs 0302/031c, 0506/0507, KeyMint/Gatekeeper, etc.), `mcDriverDaemon`,
  `libMcClient.so`, `anc.hal.so`, fingerprint HAL services, firmware and
  templates come only from the owner's own extracted factory image, staged
  outside the repository (e.g. `/usr/lib/omamobile-fingerprint-oulu/root`,
  root-owned, with a manifest), exactly like the Pixel chroot image
  (`packages/omamobile-fingerprint/install:3-9`,
  `tools/extract-oulu-firmware:171-173,211-217`).
- **Never write stock `persist`, `mcRegistry`, RPMB or any block device from
  Linux.** Trustonic secure storage (SFS/STH2: fingerprint templates, KeyMint
  keys, Gatekeeper state) lives in the RPMB and is accessed by Kinibi's own
  `DrRpmb` TA `0715` through the secure world, not a Linux block driver
  (see §3). The chroot sees only a Linux-owned private copy under
  `$STATE` (`FU/bin/omamobile-foulu-chroot`), never `/dev/block/*` or the
  phone's real `/persist`/`/data`. `mcDriverDaemon` can discover/format its
  storage on first connection (see §3), so the FP2 gate requires verified
  off-repo backups and an explicit opt-in marker
  (`/etc/omamobile/fp-oulu-enable`) created by a human.
- **Do not install `omamobile-fingerprint` on oulu.** It targets Google Trusty
  + Pixel Goodix/LHBM and ships Pixel prebuilts and props
  (`P/packages/omamobile-fingerprint/PKGBUILD`, `lib/props*.conf`);
  `packages/omamobile-device-oulu` declares
  `conflicts=(omamobile-device omamobile-sensors omamobile-fingerprint)` so
  the device, sensor and Pixel fingerprint package/PAM/drop-in/socket owners
  are mutually exclusive.
- **One start per boot, no restart loop.** The TEE/storage state must not be
  stopped/started in the same boot (the Pixel Trusty `storageproxyd` F19
  lesson, `P/packages/omamobile-fingerprint/vendor/systemd/system/omamobile-fp.service`).
  The oulu unit uses `Restart=no`; a failed stack stays failed and the lock
  falls back to the PIN/password until reboot.
- **Identity gate before every device step:** run
  `device/oulu/verify-device.sh` (XT2519V only; abort on mismatch or extra
  devices). Never flash `tee`, `gz`, `vbmeta`, `preloader` or modify secure
  images (see §3). Only one host process talks to the phone at a time; stream
  logs and arm a watchdog for risky steps (repository safety rules).
- **Never claim unlock without hardware evidence.** No fake/synthetic driver in
  production; the mock backend in the skeleton is test-only and refuses to
  run without `--test`.

---

## 2. How Omamobile implements fingerprint on Pixel (reference, [V])

Chain (`P/device/cheetah/FINGERPRINT-PLAN.md:37-70`,
`P/packages/omamobile-fingerprint`, `P/packages/libfprint`):

```
Omarchy lock (Quickshell PAM "omarchy-lock-fingerprint") / sudo / polkit
  -> fprintd (stock Arch)
  -> libfprint driver "omamobile_udfps" (FP_OMAMOBILE_UDFPS -> socket)
  -> omamobile-fp-bridge (bionic, in chroot, lines protocol)
  -> vendor fingerprint HAL service (AIDL over vndbinder)
  -> Trusty storageproxyd + trusty_apploader -> Trusty TA g7.app/g7a.app/g7b.app
  -> kernel goodix_fp + panel LHBM -> sensor capture
```

| Piece | What it does | Evidence |
| --- | --- | --- |
| `packages/omamobile-fingerprint` | Runner (`omamobile-fp-chroot`), service (`omamobile-fp.service`), PAM file, fprintd drop-in (`FP_OMAMOBILE_UDFPS=/run/omamobile-fp/sock/bridge.sock`), sleep hook, ctl/probe tools, props | `P/packages/omamobile-fingerprint/install`, `vendor/systemd/system/fprintd.service.d/omamobile-udfps.conf` |
| `omamobile-fp-chroot` | Private mount+PID namespace chroot on tmpfs; bind-mounts owner-extracted Google image read-only; private `/var/lib/omamobile-fp` data/state; preflight copies/hashes `mfg_data` and `persist:/ss/{0,nsp}`, TDP guard, read-only partition checks, once-per-boot marker with token, ordered stop (bridge/fingerprint → gatekeeper/keymint → storageproxyd), pending marker | `P/packages/omamobile-fingerprint/lib/omamobile-fp-chroot` header and `preflight`, `start`, `stop` |
| `omamobile-fp-bridge` | Bionic C client of the vendor HAL: one session, shared secret/Gatekeeper tokens, touch+pupil/LHBM handling, line protocol `READY/ENROLL/AUTH/LIST/DELETE/CANCEL/RESETLOCKOUT/STATUS` ending in `ENROLLEMATCH/NOMATCH/LIST/DELETELOCKOUT/ERROR/OK`, root-only socket; writes world-readable UI state `/run/omamobile-fp-ui/state.json` | `P/fingerprint/bridge/omamobile-fp-bridge.c:1-60,1115-1320` |
| `packages/libfprint` | Upstream libfprint 1.94.100 + virtual driver `omamobile_udfps`; appears only when `FP_OMAMOBILE_UDFPS` names the socket; exposes 20 enroll stages, cancel, list/delete; no hardware access itself | `P/packages/libfprint/PKGBUILD`, `omamobile-udfps.c:24-36,700-740` |
| `packages/omamobile-shell` | `omamobile.fingerprint` plugin: target ring over sensor during verify/enroll, desktop touch guard, enrollment flow via `omamobile-fp-enroll` (fprintd D-Bus, polkit first), reads `/run/omamobile-fp-ui/state.json`; OSK inhibit dir | `P/packages/omamobile-shell/plugins/README.md` §`omamobile.fingerprint` |
| PAM/sudo/polkit | Lock uses `/etc/pam.d/omarchy-lock-fingerprint` (`auth required pam_fprintd.so`, `account include system-local-login`); Omarchy's lock probe only starts the fingerprint conversation when `fprintd-list` shows an enrolled finger (Omarchy 4.5 / patch 0022); package installs PAM file as `backup=`; sudo/polkit use the password plus optional `pam_fprintd` setup; `omamobile-omarchy/lib/lock-pam` preserves mobile password PAM | `P/packages/omamobile-fingerprint/vendor/pam.d/omarchy-lock-fingerprint`, `P/packages/omamobile-omarchy/lib/lock-pam`, `patches/omarchy/0022-*.patch` |
| Sleep/resume | `system-sleep/omamobile-fprintd-resume` restarts fprintd after wake unless Omarchy's own `fprintd-resume` hook exists | `P/packages/omamobile-fingerprint/vendor/systemd/system-sleep/omamobile-fprintd-resume` |
| Safety model | Owner extracts vendor files (`tools/extract-fingerprint-vendor`); package holds none; one storage proxy per boot; no restart; TDP check refuses if copied/partition state changes; `phone-provision --fingerprint` only copies calibration/persist:ss from factory image | `P/AGENTS.md` fingerprint gotcha, `P/device/cheetah/FINGERPRINT-PLAN.md` F19 |

**Key architectural point:** everything above the vendor HAL bridge
(`fprintd` → `libfprint` virtual driver → Unix socket line protocol →
`omamobile-shell` UI state / `omamobile-fp-enroll`) is **backend-agnostic**
and can be reused for oulu if the oulu host daemon serves the same protocol.
Only the runner/chroot, TEE daemons, HAL bridge and kernel device path differ.

---

## 3. What differs for oulu (JiiOV / Goodix + Trustonic Kinibi), [V]/[U]

| Area | Pixel (Trusty) | Oulu | Consequence |
| --- | --- | --- | --- |
| TEE OS / driver | Google Trusty; `/dev/trusty-ipc-dev0`; `trusty_apploader`, `storageproxyd` | Trustonic Kinibi FF-A (`tee.img`, SP id 0xc000) under SPMC in EL3 + GenieZone/MKP; mainline port `kinibi-mobicore` creates `/dev/mobicore` (admin) and `/dev/mobicore-user` (client), version 10.0 gate | No Trusty IPC, no `storageproxyd`, no `trusty_apploader`, no TDP/TD copies. A different TEE daemon (`mcDriverDaemon`) and Kinibi client stack (`libMcClient.so`, TEEC) are needed. |
| TEE storage | `storageproxyd` maps Trusty stores and writes RPMB via `/dev/sg1` (Pixel runner guards copies/TDP, F19) | Kinibi persistent objects (SFS/STH2: fingerprint templates, KeyMint/Gatekeeper/Keybox) live in RPMB and `/mnt/vendor/persist` + vendor `mcRegistry`; DrRpmb TA `0715` reaches RPMB via the TEE path, not a Linux block driver (see §3); `mcDriverDaemon --P1` selects the persistence dir and discovers/formats on first connect (see §3) | Cannot sandbox RPMB writes via a copy; safety = opt-in marker + verified backups + no real partition mounted + once-per-boot + never format/reset. Treat stock templates/storage as non-recoverable if destroyed. |
| TEE daemon/loading | `trusty_apploader` loads `g7*.app`; `storageproxyd` first | `mcDriverDaemon` loads drivers/TAs from `mcRegistry` (33 `.drbin`, incl. JiiOV TA `0302`+`DrSpi 031c`, Goodix `0506`/`0507`, KeyMint/Gatekeeper) and sets `ro.vendor.trustonic.ready=true`; `-r` driver list/argv must be confirmed (owner TA analysis gate) | Runner uses an owner-provided `$STATE/tee-args` list instead of guessing argv; preflight refuses without private `mcRegistry` copy and opt-in marker. |
| Kernel sensor driver | Mainline `goodix_fp`: board control (reset/IRQ/regulator) + Trusty owns bus via SPI; vendor HAL ABI expected | Mainline `jiiov-fp.c` bound to `jiiov,fingerprint` on SPI1 CS1, `/dev/jiiov_fp` ioctls `POWER_ON/OFF`, `RESET`, `GET_STATUS` (magic `'J'`: `0x4a00`, `0x4a01`, `0x4a02`, `0x80104a03`) plus stock `0x61xx` aliases for the vendor HAL, read/poll IRQ waitqueue, netlink protocol 30 event; no normal-world SPI transfer ioctl (`JIIOV_FP_IOC_SPI_XFER` removed, DrSpi owns SPI1); alternate `goodix-fp.c` platform board-control driver for `goodix,goodix-fp` (netlink 30), Goodix SPI stub not used | Vendor `anc_fps_mmi.ko` ioctl ABI is accepted as aliases by mainline `jiiov-fp`; its stock sysfs attributes remain unimplemented, and no normal-world SPI transfer interface exists (blocked until the tee-only SPI1 path is validated), so no clean-room SPI read path exists yet. |
| Vendor HAL | `fingerprint-service.goodix` (Google AIDL IFingerprint) + `anc`-less bridge | JiiOV: `fingerprint-service-jv` (AIDL `IFingerprint/default` v3 + `com.motorola.hardware.fingerprint` v2 `IMotoFingerPrint`), `anc.hal.so` links `libMcClient.so`/TEEC; TA `0302` (7.58 MB Megface-v2 matcher), DrSpi `031c`; Goodix alternate: `fingerprint-service.goodix`, TA `0506`, DrGoodixUtils `0507`, firmware `goodix_firmware.bin`/`goodix_cfg_group.bin` | Existing Pixel bridge cannot be reused as-is: it calls `IFingerprint` v3 only and expects `anc_fps_mmi`/`goodix_fp` ABI + trusty paths. New bionic bridge (modeled on `fingerprint/bridge`) must drive `fingerprint-service-jv` and its `IMotoFingerPrint`/calibration calls, plus the kernel surface the HAL opens. [U] exact AIDL parcel/interface use → TA agent. |
| Sensor placing / display | Pixel under-display sensor; panel driver LHBM (`allow_lhbm=1`), touchscreen coordinates; bridge reads touchscreen and publishes panel `x,y,r,w,h` | Oulu JiiOV/Goodix DT has no LHBM/panel illumination properties; oulu panel driver has no LHBM (`P/packages/...` no allow_lhbm for oulu); sensor position (under-display vs side-mounted/edge) is [U] until hardware/stock log checks | Do **not** enable Pixel LHBM options, do not copy Pixel `state.json` target coordinates, do not publish UI state unless explicit oulu geometry is known. Kernel touchscreen + on-screen target integration is a separate FP-UX gate; off-screen/side sensor likely needs no target overlay. |
| Fitted vendor | Goodix (Pixel) | JiiOV is shipping path [I high: only fingerprint VINTF fragment + `anc.hal.so`; Goodix service has no VINTF fragment]; both DT nodes enabled in PVT overlay, physical fit [U] | Default vendor `jiiov`; `/etc/omamobile/fp-oulu-vendor` selects `goodix`; DT overlay must enable only one node per boot. First FP1 gate confirms fitted vendor/chip ID from stock boot logs or a read-only probe. |
| Stock userspace / extraction | `tools/extract-fingerprint-vendor` builds Google chroot from factory image | `tools/extract-oulu-firmware --groups fp,tee --tiers later` already knows `/app/mcRegistry`, `mcDriverDaemon`, `libMcClient.so`, `libMcRegistry.so`, JiiOV/Goodix HAL files and Goodix firmware names (`tools/extract-oulu-firmware:171-173,211-217,349-355`) but only copies individual files: a full chroot closure (bionic libc, libbinder, libtee_client/TEEC, JiiOV/Goodix dependencies, `libMcClient` deps) is not built yet | Owner-side `tools/extract-fingerprint-oulu` (or extension) is a blocker for FP2/FP3; no binary in repo. |

---

## 4. Complete path: enroll / verify / unlock

### 4.1 Target architecture (two paths, one desktop contract)

```
                Omarchy lock / sudo / polkit
                           | PAM (pam_fprintd.so)
                        fprintd
                           | D-Bus
        libfprint virtual driver omamobile_udfps
          (FP_OMAMOBILE_UDFPS=/run/omamobile-fp-oulu/sock/bridge.sock)
                           | root-only line protocol (same as Pixel)
             omamobile-foulu-bridge (host, root)
             /            |                     \
   backend=hal        backend=spi (fallback)   backend=mock (test only)
        |                     |                     no device
  chroot HAL bridge      direct protocol over
  (bionic, owner-built)  /dev/jiiov_fp board control
        |                + libfprint matching/driver
  vendor service + AIDL  + local encrypted templates (see 4.4)
  IFingerprint/IMotoFingerPrint
        |
  /dev/mobicore-user -> mcDriverDaemon + TA 0302 + DrSpi 031c (JiiOV)
                        or TA 0506 + DrGoodixUtils 0507 (Goodix)
        |                         |
        +--> TEE secure storage (SFS/RPMB via DrRpmb)   [/dev/jiiov_fp]
        +--> sensor SPI1 CS1 (JiiOV) / CS0 (Goodix)      power/reset/IRQ
             (normal-world bus via kernel or TEE DrSpi [U])
```

**Path A (primary, TEE):** vendor HAL/TA in chroot under
`omamobile-foulu-chroot`, `mcDriverDaemon` driving `/dev/mobicore*`, TA
`0302`/`031c` (or `0506`/`0507`) owning matching and templates in Kinibi
secure storage. A bionic HAL bridge inside the chroot (future, owner-built
from `fingerprint/`, never committed) speaks the vendor AIDL/Moto interfaces
and exposes a small root-only backend socket (`hal.sock`) to the host
`omamobile-foulu-bridge`. The host bridge serves the line protocol to
fprintd/libfprint and optionally writes the shell UI state.

**Path B (fallback, no TEE):** only if the TA RE proves a clean-room JIIOV
protocol and the kernel later exposes a validated native SPI transport on
`/dev/jiiov_fp` (`POWER_ON`, `RESET`, IRQ wait/netlink 30; the old
`JIIOV_FP_IOC_SPI_XFER` was removed, so no normal-world SPI transfer exists
today) without TA 0302/DrSpi — or for Goodix if a mainline protocol/firmware
path is proven. Then the host bridge's `spi` backend (or a new native
libfprint driver) talks directly to `/dev/jiiov_fp`, runs an open matcher
(e.g. libfprint's NBIS/bozorth3 machinery) and stores templates in a Linux
file under `$STATE` (see security caveats §4.4). This is a separate RE
project, not a shortcut to claim unlock before evidence.

### 4.2 Enroll / verify / unlock sequences

**Enroll (user-initiated, authenticated by polkit/password):**
1. User opens enrollment (`omamobile-fingerprint` plugin or
   `fprintd-enroll`); polkit prompts for the password/PIN before
   `fprintd`'s `Claim`/`EnrollStart` proceeds (same as Pixel,
   `P/packages/omamobile-shell/plugins/README.md`).
2. fprintd opens the virtual device; libfprint connects to
   `/run/omamobile-fp-oulu/sock/bridge.sock` and receives `READY x y r`
   (`0 0 0` when placement/UI geometry is unknown).
3. Host bridge starts an enroll operation through its backend. Path A:
   chroot HAL bridge opens the vendor service session, calls `enroll`
   on `IFingerprint`/`IMotoFingerPrint`; vendor HAL loads TA `0302`+`031c`
   via `mcDriverDaemon`, powers sensor through the kernel ABI/shim
   (`/dev/jiiov_fp` power/reset/IRQ), captures touches, returns
   `PROGRESS/ACQUIREENROLLED`; template IDs/matching stay inside TA/SFS
   (never reach host as raw template bytes). Path B: bridge drives
   `/dev/jiiov_fp`, captures frames, extracts template, stores it locally.
4. fprintd persists the user's print mapping (D-Bus/fprintd storage; IDs only
   in our protocol); the plugin shows progress. Cancel sends `CANCEL` →
   `ERROR 5` and cancels the vendor session.

**Verify / unlock (lock screen):**
1. Omarchy lock (Hyprland lock) has `/etc/pam.d/omarchy-lock-password` for
   PIN/password and `/etc/pam.d/omarchy-lock-fingerprint` for fingerprint
   (`pam_fprintd.so`). Omarchy 4.5 / patch 0022 probes `fprintd-list $USER`
   and only starts the fingerprint conversation when a finger is enrolled.
2. `pam_fprintd` asks fprintd to verify; libfprint sends `AUTH` over the
   socket; bridge waits for a finger (sensor IRQ via netlink/read/poll on
   `/dev/jiiov_fp` or vendor HAL callbacks), backend triggers TA match; result
   `MATCH <id>`/`NOMATCH`/`LOCKOUT` returns to fprintd → PAM success.
3. On success the lock unlocks; PIN/password always remains usable and the
   lock falls back silently if fprintd lists no device or the bridge is down.
   No on-screen sensor circle is shown unless oulu geometry is configured.

**sudo / polkit:** see §6; `auth sufficient pam_fprintd.so max-tries=1
timeout=10` before `pam_unix`/system-auth; password fallback.

### 4.3 Template storage (Path A, TEE)

- Enrolled templates and matching live in Trustonic secure storage
  (SFS/STH2 in RPMB) managed by TA `0302` (JiiOV) or `0506` (Goodix);
  `mcRegistry`/persist carry registry/config only; the kernel driver does not
  match (see §3).
- **Never export, copy, back up or log templates or auth tokens.** Existing
  stock slot-A enrollments share the same TEE/RPMB device key; do not
  format/clear/reinitialize storage. A factory reset/RPMB purge destroys
  them (see §3). Treat enrolled prints as non-recoverable.
- Linux-side fprintd storage holds only its own user/finger-to-ID mapping and
  auth metadata; it is not the biometric template.

### 4.4 Fallback template storage (Path B, no TEE) and caveats

If TEE/TA cannot load on mainline and the TA RE proves a clean-room native
SPI protocol:
- Store per-user templates (images/minutiae) under
  `/var/lib/omamobile-fp-oulu/templates/` (root-owned, dir `0700`, files
  `0600`), never under `/run`, `/tmp`, repo, VCS, logs or shared dirs.
  Encrypt at rest with a key generated at first provisioning and kept
  `0600` root-only (optionally sealed with kernel keyring; no TEE root of
  trust exists without Kinibi). **Security caveat:** without TEE, anyone
  with root or offline disk access can read/forge templates; this is weaker
  than a secure-element matcher and must be documented in the device notes.
  Raw frame capture must stay in RAM and never be written to disk or logs.
- The bridge rejects template file symlinks/non-root ownership/world-readable
  permissions; no template contents on the socket protocol/UI state.
- If protocol RE fails, fingerprint stays blocked; PIN/password is the
  accepted fallback (security rule §6.5).
- Matching on this path is Linux-side (new libfprint driver or helper using
  libfprint's open matcher); no vendor algorithm/blob is copied.

### 4.5 Goodix GF9578 alternate

- Select with `/etc/omamobile/fp-oulu-vendor` = `goodix` (default `jiiov`).
  Runner expects `/dev/goodix_fp`, HAL `fingerprint-service.goodix`,
  TA `0506`, DrGoodixUtils `0507`, and owner-extracted
  `goodix_firmware.bin`/`goodix_cfg_group.bin` (`tools/extract-oulu-firmware`
  marks them optional; verify filenames on hardware).
- DT overlay must enable **only** `fingerprint_goodix`/SPI1 CS0 per boot
  (never both sensor nodes); the mainline `goodix-fp.c` is platform
  board-control only (reset/IRQ/regulator, netlink 30), not SPI transport.
- Same gates as JiiOV (FP1–FP8) on a Goodix-fitted XT2519V; do not test both
  vendors in one boot. If VINTF/stock logs confirm JiiOV, Goodix remains an
  untested alternate (do not spend bring-up risk on it first).

---

## 5. Recommended packages and exact integration

### 5.1 Packaging recommendation

1. **Keep stock `fprintd`** (Arch/dbus/Polkit integration) and **`P/packages/libfprint`**:
   reuse the existing `omamobile_udfps` virtual driver unchanged — it is
   backend-agnostic and only needs `FP_OMAMOBILE_UDFPS` pointed at the oulu
   socket (`omamobile-udfps.c:24-36,718`). Optionally in a follow-up rename
   its `full_name` to a device-neutral "Fingerprint sensor (Omamobile)" and
   add a dedicated oulu driver only if a native in-process SPI driver is
   proven. Do not install stock Arch `libfprint-git` (Omarchy's setup script
   would replace our package; same caveat as Pixel `FINGERPRINT-PLAN.md`
   F9). Verify with `packages/libfprint/test/run` and offline checks.
2. **Integration in `omamobile-device-oulu` 0.2.4-7 (as shipped).** A separate
   `omamobile-fingerprint-oulu` package was considered during the skeleton
   phase, but the userspace is staged by `packages/omamobile-device-oulu`:
   - `PKGBUILD`: `conflicts=(omamobile-device omamobile-sensors omamobile-fingerprint)`
     (mutually exclusive device package, sensor stack and Pixel/oulu
     PAM/drop-in/socket owner), `depends` includes `libfprint fprintd`, `backup` includes
     `/etc/pam.d/omarchy-lock-fingerprint`, `check()` runs `test/all` which
     invokes `fingerprint/userspace/validate.sh`, and `install` stages the
     fingerprint tree (see §5.2 and the package README).
   - Installed paths include `/usr/lib/omamobile-fingerprint-oulu/`
     (`omamobile-foulu-{chroot,init,bridge,ctl,pam,discover,enable}` +
     `omamobile-foulu-validate`),
     `/usr/share/omamobile/device-oulu/fingerprint-tools/*.py`,
     `usr/lib/udev/rules.d/90-omamobile-fingerprint-oulu.rules`,
     `usr/lib/systemd/system/omamobile-fp-oulu.service`,
     `usr/lib/systemd/system/fprintd.service.d/omamobile-oulu-fprintd.conf`,
     `usr/lib/systemd/system-sleep/omamobile-oulu-fprintd-resume`,
     `/etc/pam.d/omarchy-lock-fingerprint` and the docs under
     `/usr/share/doc/omamobile-device-oulu/fingerprint/`. **Not** enabled
     by the package; enable only after FP4/FP5 pass. No vendor files, no
     prebuilt Pixel binaries, no blobs.
   - README/runbook/closure docs: no blobs, owner staging instructions
     (`tools/extract-oulu-firmware ... --groups fp,tee --tiers later` plus
     chroot closure), and the opt-in marker requirement.
   - Rootfs: keep oulu `ROOTFS_PACKAGES=""`; `fprintd`/`libfprint` are package
     dependencies, not added to the shared rootfs for oulu.
3. **Owner-side extraction:** extend `tools/extract-oulu-firmware` (or add
   `tools/extract-fingerprint-oulu`) to build a minimal chroot closure from
   the owner's image: vendor HAL services, `anc.hal.so`/Goodix HAL libs,
   `mcDriverDaemon`, `libMcClient/libMcRegistry` + TEEC/binder/bionic
   dependencies, `mcRegistry` (36 files, ~43 MB — never commit) and the
   private copy under `$STATE`. Produce `MANIFEST.sha256` outside the repo.
   Missing closure is a blocker for FP2/FP3, not something to guess.

### 5.2 Files staged here (see `FU/README.md`)

`FU/bin/omamobile-foulu-chroot` (runner) + `FU/bin/omamobile-foulu-init`
(inner PID-namespace init), `FU/bin/omamobile-foulu-bridge` (host daemon,
same line protocol as Pixel bridge), `FU/bin/omamobile-foulu-ctl` (test
client), `FU/bin/omamobile-foulu-pam` (sudo/polkit helper),
`FU/bin/omamobile-foulu-discover` (read-only gates), `FU/bin/omamobile-foulu-enable`
(opt-in enablement), `F/on-device-validate.sh`, `F/tools/{chroot_closure_check,tee_args_gen,mclf_inspect}.py`,
udev rule, systemd unit + fprintd drop-in + sleep hook, lock PAM file,
`validate.sh`, `install-preview.sh`, docs and the test-only HAL stub.

### 5.3 Lock screen / Hyprland / PAM / sudo / polkit

- **Lock screen:** ship `/etc/pam.d/omarchy-lock-fingerprint` exactly as
  `FU/vendor/pam.d/omarchy-lock-fingerprint` (same as Pixel package:
  `auth required pam_fprintd.so`, `account include system-local-login`).
  Omarchy's Omarchy-4.5 probe/patch 0022 prevents a retry storm when no
  finger is enrolled; `omamobile-omarchy/lib/lock-pam` preserves the mobile
  password PAM and `patches/omarchy/0022` preserves the PAM file through
  desktop setup. Rollback: remove the PAM file or mask/disable the unit;
  PIN/password remains. Do not put `pam_fprintd` in
  `/etc/pam.d/omarchy-lock-password`.
- **Hyprland/shell UI:** `omamobile-shell`'s `omamobile.fingerprint` plugin
  reads `/run/omamobile-fp-ui/state.json` and drives enrollment via
  `omamobile-fp-enroll` (fprintd D-Bus + polkit). The host bridge only
  publishes state when `--ui-geometry X Y R W H` is explicitly set; oulu
  sensor placement is [U], so leave UI state off until FP-UX. If the sensor
  is side-mounted, no on-screen target should be shown; the lock still
  accepts the finger through `pam_fprintd` and the PIN pad stays usable.
  Any oulu shell geometry/enrollment wording changes belong in
  `omamobile-shell` after hardware confirmation (do not edit unrelated
  packages now).
- **sudo/polkit:** do not overwrite stock PAM files from the package.
  After FP5/FP8, optionally run `omamobile-foulu-pam install` as root; it
  inserts, before the first `auth` line of `/etc/pam.d/sudo` and
  `/etc/pam.d/polkit-1`:
  `auth       sufficient                    pam_fprintd.so max-tries=1 timeout=10`
  with a marker comment, one `.omamobile-foulu.bak` backup, atomic rewrite,
  refusal of symlinks/non-root/writable files, idempotence and `remove`.
  `sufficient` keeps the password fallback; `max-tries=1` prevents PAM retry
  loops. Rollback: `omamobile-foulu-pam remove` or restore the `.bak`.
- **Resume:** `system-sleep/omamobile-oulu-fprintd-resume` restarts fprintd
  after wake (`systemctl --no-block try-restart fprintd.service`), standing
  aside when Omarchy's own `fprintd-resume` exists. The runner/unit never
  restarts on resume; a dead TEE stack needs a reboot.

---

## 6. Security rules (must hold for every implementation/test)

1. **No raw templates/secrets**: never expose template bytes, raw images,
   matching scores, auth tokens, Gatekeeper/KeyStore secrets, TEE session
   keys or `mcRegistry` contents on the socket, UI state, logs, journal,
   screenshots, reports or commit. Line protocol only returns IDs/codes; UI
   state only `op/finger/x/y/r/w/h/seq/acquired/remaining/error/last/contact`.
   Raw capture debug (if ever needed) stays in RAM, never written to disk.
2. **No vendor blobs**: no TA/HAL/firmware/mcRegistry/`mcDriverDaemon`/
   libMcClient in repo, packages, docs or chat; owner-extracted files live
   outside the repo under root-only paths with SHA-256 manifest; no
   decompiled code copied.
3. **No calibration/identity/storage writes**: never write `persist`,
   `mcRegistry`, RPMB, `proinfo`, `frp`, `nv*`, `modem*`, `tee/gz` images or
   block devices; only private `$STATE` copies inside the chroot. Never call
   `mcDriverDaemon` with format/reset/reinitialize options; never reset
   lockout from an unauthenticated context; never run `storageproxyd`/
   `mcDriverDaemon` without backups, opt-in marker and a human. Do not
   weaken the UFS storage guard or `UFS_RW`.
4. **Device permissions**: udev sets `/dev/mobicore`, `/dev/mobicore-user`,
   `/dev/jiiov_fp`, `/dev/goodix_fp` to `0600 root:root` and removes
   `uaccess`; bridge socket directory `0700`, socket `0600`, daemon runs as
   root; `omamobile-foulu-ctl` root-only. Kernel netlink protocol 30 must
   not let unprivileged processes spoof sensor events (verify driver policy
   in kernel review). fprintd runs as root and is the only client.
5. **Always keep fallback**: PIN/password lock, password sudo/polkit; PAM
   stanza `sufficient`; lock probe only starts fingerprint if enrolled;
   failed bridge/service must fail closed (`No device`, password path), never
   fake `MATCH`; `mock` backend requires `--test` and is refused otherwise.
6. **One start per boot / no auto-restart** for the TEE stack; no
   `KillMode=control-group` shortcuts; ordered stop; opt-in marker
   `/etc/omamobile/fp-oulu-enable` missing → unit skipped/refused.
7. **Process hygiene**: identity gate (`verify-device.sh`) before any device
   operation; one host process opening the USB/phone; logs redacted (no
   serial/IMEI/MAC/tokens); SPDX MIT headers; commits carry the repository
   author's `Signed-off-by`; no push by subagents.

---

## 7. Gated test plan / acceptance (all attended on a verified XT2519V)

Preconditions before any device gate: read-only off-repo backups with
checksums verified (`persist`, `modem_a/b`, `mcf_ota_a/b`, `nvram`, `nvcfg`,
`md_sec`, `protect1/2`, `tzapp_a/b`, `frp`, `proinfo`, `seccfg`, slot-A
state), stock slot A untouched, core boot/USB/SSH/storage guard working.
Stream `/dev/kmsg` to laptop and arm a watchdog/dead-man.
Never enable both fingerprint DT nodes at once.

| Gate | Action | Expect / pass | Stop condition / rollback | Risk |
| --- | --- | --- | --- | --- |
| **U0 offline** (done 2026-12-18) | `packages/omamobile-device-oulu/fingerprint/userspace/validate.sh`, `install-preview.sh <DESTDIR>` | all selected/tests pass (SPDX, no blobs, syntax, udev/systemd/PAM, mock protocol + socket perms, UI contract, runner preflight/vendor guards, PAM helper, sleep hook) | fix offline failure before any device step | none |
| **FP0 kernel proof** | Merge the TEE/fingerprint kernel branches: `CONFIG_TEE=y`, `ARM_FFA_TRANSPORT`, `KINIBI_MOBICORE`, `JIIOV_FP`/`GOODIX_FP`, SPI/PINCTRL/MT6369 VFP; run the T0 read-only boot under stock LK/GZ/MKP with `/mobicore` disabled, then T1 `/mobicore` enabled overlay, inspect dmesg/FF-A devices/IRQ | T0 stable; T1 driver logs MobiCore API 10.0, FF-A protocol/SP id 0xc000, creates `/dev/mobicore*`; no secure fault; F0 enable only one sensor node, driver probe logs, `/dev/jiiov_fp` exists, power/reset toggles VFP/GPIO155, IRQ count changes | any FFA/secure fault/hang → disable overlay/blacklist module, reboot; never load TAs | medium |
| **FP1 read-only presence / sensor identity** | With TEE stack **not** started: `verify-device.sh`; `ls -l /dev/mobicore* /dev/jiiov_fp` (or goodix), `cat /sys/class/regulator/*/name \| grep -i vfp`, `/proc/interrupts`; read stock boot logs/`init.oem.fingerprint2.sh` if available; optionally one bounded `GET_STATUS`/power-on probe under log stream/watchdog (no normal-world SPI transfer ioctl exists) | Fitted vendor confirmed (JiiOV [I high] vs Goodix); node exists; sensor powers/resets without SPI hang; chip ID matches JiiOV/GF9578 if documented; no TEE writes | unexpected reset/spi hang/both nodes enabled → unbind/blacklist, disable overlay, reboot; never use raw SPI writes to guess commands | medium |
| **FP2 TEE + TA load** | Verify backups/checksums; create `/etc/omamobile/fp-oulu-enable`; stage owner image + `$STATE/persist/mcRegistry` copy + `$STATE/tee-args` from TA RE; `systemctl start omamobile-fp-oulu` (or `omamobile-foulu-chroot start tee` with log stream); watch `mcDriverDaemon` log, TA/driver load, `/run/omamobile-fp-oulu/started` token, `ro.vendor.trustonic.ready` equivalent in props | `mcDriverDaemon` reports version 10.0, loads/answers for TA `0302` + DrSpi `031c` (or `0506`/`0507`); no RPMB/storage error; no real persist/RPMB write observed; once-per-boot marker 0600 | ANY RPMB/storage error, format prompt, secure fault, hang → stop service, remove marker? no (keep marker until reboot), power off, reboot; never retry same boot; verify backups and stock slot A; rollback mask unit/remove enable marker | high |
| **FP3 sensor/HAL capture** | `systemctl start ...` stage `hal`/`bridge` with private chroot; confirm vendor HAL service binds, host bridge proxy/socket starts; run `omamobile-foulu-ctl STATUS/LIST`; touch sensor for capture (no raw image persisted/logged) | bridge `READY`, `LIST` returns IDs, touch delivers finger events/progress/capture; HAL/TA logs show acquisition; no template bytes or image file anywhere; UI state absent unless geometry explicitly configured | HAL crash/hang/TEE error → stop, reboot; never dump raw frames/templates; mask unit | high |
| **FP4 enroll** | `fprintd-enroll` (or shell enroll with polkit) on **one test finger**; `fprintd-list $USER`; `omamobile-foulu-ctl LIST`; verify TA/template storage; delete test finger after gate | Enrollment completes through polkit prompt/PIN, `fprintd-list` shows finger, `LIST` shows ID, service alive, no template exported | error/panic/RPMB error → cancel, stop, reboot, verify backups; delete finger or restore stock slot A if needed | high |
| **FP5 verify + lock/unlock** | `fprintd-verify $USER` with test finger; lock via `omarchy-system-lock`/loginctl, wake, touch; test wrong finger, PIN fallback, missing bridge (`systemctl stop`/mask not in same boot? only after reboot or test with socket absent) | match unlocks; wrong finger no match; PIN always unlocks; without service fprintd lists no device and lock uses PIN; no retry storm (Omarchy 0022/4.5) | false unlock/hang/retry loop → stop service, remove PAM file, lock with PIN; never weaken PAM | high |
| **FP6 suspend/resume** | Lock, suspend (`systemctl suspend`), wake with Power, unlock with test finger and PIN; check `system-sleep` hook restarts fprintd, sensor IRQ/power recovers; repeat a few cycles | fprintd/device returns after wake, unlock works or cleanly falls back to PIN, no wedged claim/storm, TEE daemon still alive, no resume hang | wedge/hang → reboot (not service restart); disable fingerprint PAM/hook; report | medium |
| **FP7 failure recovery** | Inject: kill bridge/fprintd; stop HAL (expect service exit, no restart); second start in same boot refused; missing device node; socket permissions; cancel during enroll; lockout path; simulated TEE timeout | Service stays failed until reboot; second start refused; fprintd lists no device and lock uses PIN; cancel returns `ERROR 5`/clean cancel; lockout surfaces; no data/storage write; next boot recovers cleanly | any hang/storage error → stop, power off/reboot; keep unit masked until root cause fixed; never restart TEE stack in same boot | medium |
| **FP8 sudo/polkit** | After FP5: `omamobile-foulu-pam status`, `install`; `sudo -k; sudo true` with finger + with password; polkit prompt (e.g. enrollment) with finger + password; `omamobile-foulu-pam remove` and re-check password fallback | Fingerprint authenticates sudo/polkit; failed/unavailable falls back to password; helper refuses unsafe files; remove restores exact original; no enrollment without polkit | auth bypass/loop → `omamobile-foulu-pam remove` immediately; verify `/etc/pam.d/{sudo,polkit-1}` diff/backup | medium |
| **FP9 Goodix alternate** | Only on an XT2519V confirmed fitted with GF9578; overlay enables **only** `fingerprint_goodix`; `echo goodix > /etc/omamobile/fp-oulu-vendor`; stage Goodix HAL/TA `0506`/`0507` + owner firmware; repeat FP1–FP7 | Same acceptance as JiiOV on Goodix: `/dev/goodix_fp`, chip Icapture, enroll/verify/unlock, resume, fallback; no JiiOV node enabled | same stop/rollback; if chip doesn't answer, revert overlay/vendor file and reboot; never enable both nodes | high |

**Acceptance for "fingerprint works on Omarchy" (oulu):** U0 + FP0–FP8 pass
on JiiOV with evidence recorded (date, kernel release, gate outputs, no
identifiers); unlock works on lock screen and sudo/polkit with PIN/password
fallback; suspend/resume works; failure modes fail closed; no stock
persistent/TEE data changed except intended TA/PAM enrollment storage; no
blobs/templates committed; docs updated (`USERSPACE-PLAN` §10, device notes). Goodix alternate only counts when tested on that SKU.

---

## 8. Open questions / blockers (handoff to TA and kernel agents)

1. **FF-A/Kinibi on hardware:** does mainline `arm_ffa` discover Kinibi
   partition UUID under stock LK/GenieZone/MKP, and do direct messages/memory
   sharing work? (FP0 blocker). `kinibi-mobicore` not yet built
   against 7.3-rc6.
2. **mcDriverDaemon semantics on mainline:** exact argv (`--P1`, `-r` driver
   list, paths), whether first run formats/discovers SFS, what it writes,
   how `ro.vendor.trustonic.ready` is set without Android property service,
   and whether stock slot-A enrolled templates remain usable. Must be answered
   by TA RE before FP2; never guess or test on real persist.
3. **Vendor HAL ↔ kernel ABI:** JiiOV `anc.hal.so`/`fingerprint-service-jv`
   expects `anc_fps_mmi.ko` sysfs/ioctls (`device_power`, `hw_reset`,
   `irq_set`, `netlink_event`); mainline `jiiov-fp` accepts the stock
   `0x61xx` ioctl aliases but not the stock sysfs attributes. Does DrSpi TA
   `031c` access SPI1 from secure world (`tee-only` DTBO), and is the
   runtime-PM clock hold for `0x6109`/`0x610a` sufficient without touching
   SPI1 registers? What is the exact `IMotoFingerPrint` v2 AIDL usage,
   calibration/test calls, and required properties
   (`ro.vendor.trustonic.ready`, vendor props)? TA agent deliverable for the
   TA analysis → FP3 bridge.
4. **Fitted vendor and sensor placement:** confirm JiiOV vs Goodix GF9578,
   panel/sensor geometry (under-display vs side-mounted), need for screen
   illumination; decides whether shell target/UI code changes are needed
   (FP1/FP-UX).
5. **Fallback native SPI protocol:** whether the kernel should later expose a
   validated native SPI transport on `/dev/jiiov_fp` (no `SPI_XFER` ioctl is
   exposed today; it was removed until the tee-only SPI1 path is validated),
   and whether it can carry a usable image/protocol, firmware upload needs,
   matcher feasibility and template format; only then implement `spi`
   backend/native libfprint driver. No claim of fingerprint without TA or
   proven direct path.
6. **Chroot closure/tooling:** `tools/extract-oulu-firmware` needs a complete
   owner-side fingerprint/TEE chroot extraction + manifest; the staged image
   layout (`$IMAGE/vendor/bin/...`, shim props, bionic libs, binder) is [U]
   and the runner's paths/args must be reconciled with TA RE.
7. **Kernel module names/config:** confirm `kinibi-mobicore`/`jiiov_fp`/
   `goodix_fp` module names and DT overlay enablement; add `ExecStartPre`
   modprobe lines to the unit only after kernel gate FP0.
8. **Delta to other repository docs:** repository-level hardware/TEE notes and
   the test matrix are outside this package PR; this plan and
   `VALIDATION-RUNBOOK.md` are the package-level reference, and
   `packages/omamobile-device-oulu` now stages this fingerprint userspace.

---

## 9. Sources and licences

- All staged files in `FU/` are original MIT code/configuration; SPDX headers
  on every file. No vendor binary/firmware/TA/mcRegistry/template copied.
- Omamobile patterns: `packages/omamobile-fingerprint` (MIT),
  `packages/libfprint` (PKGBUILD 0BSD; upstream libfprint LGPL-2.1-or-later),
  `fingerprint/bridge`, `packages/omamobile-shell` plugins, `packages/omamobile-omarchy/lib/lock-pam`,
  `device/cheetah/FINGERPRINT-PLAN.md`.
- Oulu hardware/TEE facts: recorded inline in this plan, `CHROOT-HAL-CLOSURE.md`
  and `VALIDATION-RUNBOOK.md` (from the Motorola GPL kernel tree, Trustonic
  GPL-2.0 `cmf-mainline` driver, and private stock captures).
- No decompiled proprietary code; protocols/behaviour are described as facts
  only.

---

## 10. Results (appended)

- **2026-12-18 (offline):** Read Pixel fingerprint stack (`packages/omamobile-fingerprint`,
  `packages/libfprint`, `fingerprint/bridge`, `omamobile-shell` plugin docs,
  `omamobile-omarchy` lock PAM) and the oulu TEE/fingerprint design facts.
  Staged MIT skeleton under
  `packages/omamobile-device-oulu/fingerprint/userspace/` (runner, host bridge skeleton with
  test-only mock backend, ctl, PAM helper, udev, systemd unit/drop-in/sleep
  hook, lock PAM file, README, validate/install-preview). Ran
  `packages/omamobile-device-oulu/fingerprint/userspace/validate.sh`:
  `ok - all oulu fingerprint userspace offline checks passed` (SPDX, no
  blobs, shell/Python syntax, udevadm verify, systemd-analyze verify, PAM
  syntax, sleep hook, mock bridge protocol + 0700/0600 socket perms + no-test
  refusal + stub backends fail loudly, UI state contract, runner offline
  check/preflight/vendor guards, PAM helper install/status/remove/symlink
  refusal). No phone/USB/TEE/sensor touched; nothing installed/enabled.
  Blocker: owner TA analysis, FP0 kernel build/boot and owner chroot
  extraction gate every device step.
- **2026-12-19 (offline):** Advanced the skeleton to bring-up-ready host
  artifacts: host bridge `--backend hal` protocol relay (fail-closed,
  cancel-safe; test-only helper stub), `bin/omamobile-foulu-discover`
  (FF-A/Kinibi/sensor discovery + gates), `on-device-validate.sh` +
  `VALIDATION-RUNBOOK.md`, `userspace/HAL-PROTOCOL.md` (+ derived vendor
  JIIOV ioctl shim map), `tools/tee_args_gen.py` (registry scan or stock
  `trustonic.rc`), `tools/mclf_inspect.py --summary`, runner requires
  `$STATE/tee-args`. `userspace/validate.sh` passes all offline checks
  (including HAL relay/cancel/fail-closed and fixture gates). Also found a
  mainline `goodix-fp.c` `GF_IOC_INIT` copy-size mismatch vs stock; reported
  in `fingerprint/USERSPACE-PLAN.md` (no kernel worktree changes).
- **2026-12-31 (offline, review fixes):** Wired `validate.sh` into
  `packages/omamobile-device-oulu/test/all` (with the missing `PWbin` fixed),
  hardened the runner with an inner PID-namespace init that chroots PID 1,
  mounts a namespace-local procfs with `/proc/sys` read-only and
  `/proc/sysrq-trigger` masked, maps namespace root to a non-root host uid
  (65534), and drops all capabilities for the vendor stack (`omamobile-foulu-init`), fixed `ns`/`run` host-PID/token validation,
  gated all test-only env overrides, required the owner HAL helper for
  `hal`/`bridge`, scrubbed the env before `enable`'s chroot check, declared
  `conflicts=(omamobile-device omamobile-sensors omamobile-fingerprint)`,
  moved T2 probe prerequisites before any `/dev/mobicore` open (root +
  identity/T1 checked in discover and `--stage t2`), tightened HAL bridge
  response/handshake validation, and refreshed docs to the shipped package
  layout. Offline `test/all` and `validate.sh` passed; no hardware tested.
- **2026-12-31 (offline, round-2 review fixes):** Confined the vendor stack
  in a user namespace mapping namespace root to host uid/gid 65534 (direct
  non-root uid/gid fallback if user namespaces are unavailable), with
  `/proc/sys` read-only, `/proc/sysrq-trigger` masked via `/dev/null`,
  `/dev/kmsg` replaced by `/dev/null`, private sandbox-owned device nodes,
  and a separate sandbox-owned HAL helper socket directory. Fixed the HAL
  bridge CANCEL/completion race (operation terminal followed by trailing
  `ERROR 5`, and `ERROR 5`-only, in normal and `syncing` paths), updated the
  JIIOV ioctl magic/GET_STATUS constant to `'J'`/`0x80104a03` and removed
  stale `SPI_XFER`/clock-stub claims from docs, preserved relative installed
  doc layout under `fingerprint/`, fixed the runbook/closure image paths and
  stale conflict/section references. Offline `test/all`/`validate.sh` pass; no
  hardware tested.
