<!-- SPDX-License-Identifier: MIT -->
# Oulu (XT2519V / MT6878) APU/MDLA hardware bring-up notes

Status: offline tooling/runbook documentation for the split mainline port.
No phone, USB, adb, fastboot, flashing or hardware register was touched by
this documentation update; hardware steps below are **attended, explicitly
approved** procedures for the owner. No vendor blob, serial, IMEI/MEID or
token is stored in this repository.

Companion docs: [`BRINGUP-READY.md`](BRINGUP-READY.md) (ABI evidence and
readiness audit), [`USERSPACE-RE.md`](USERSPACE-RE.md) (stock userspace/ABI
reverse engineering), [`runtime/README.md`](runtime/README.md) (validation
scripts, chroot, model harness), and
[`firmware-tools/README.md`](firmware-tools/README.md) (owner-local firmware
validation/staging).

## 1. What the kernel split stack provides

- The kernel side is the companion split PR stack (`oulu-tee-fp` through
  `oulu-npu`), not stored in this userspace PR. It provides the APU top,
  RV33/APUMMU/IOMMU, MDW `/dev/apusys` + `/dev/apuext`, `apu-mdw-rpmsg`,
  the MDLA debug/IPI channels, and the fixed logical-size/page-align MDW ABI
  described in [`BRINGUP-READY.md`](BRINGUP-READY.md) §1.1.
- **MDLA stays disabled on the split board** (`&mdla` is not enabled until
  its IOMMU path is enabled; its `iommus` property remains present). In this
  state `apusys/info` prints `mdla: not probed`, `/sys/kernel/debug/mdla/info`
  does not exist and `/dev/mdlactl` is absent. This is expected, not a fault;
  the validation scripts report it as `[INFO]`/`[SKIP]`. Enabling MDLA is
  separate follow-up work and must be hardware-reviewed before use.
- The active MDLA execution path is `/dev/apusys` command ioctl → MDW v4
  buffer → `apu-mdw-rpmsg` → RV33 firmware → MDLA subcmd. `/dev/mdlactl` is
  the legacy/forwarding interface exposed only when the MDLA DT node is
  enabled.
- Firmware on Linux is LK-preloaded; `/lib/firmware/updates/mediatek/apusys.img`
  is only for the diagnostic kernel firmware validator / owner local staging,
  never uploaded by these scripts.

## 2. Bringing up the userspace package

The package installs everything **not enabled** (no NPU unit is enabled at
boot). The chroot stack is explicitly opt-in:

1. Install `omamobile-device-oulu`. It ships:
   - `/usr/bin/omamobile-npu-{chroot,exec,stack}`, `/usr/bin/apu-mdw-client`,
     `/usr/bin/mdw-proto-tool`, `/usr/bin/npu-file` (static helper),
   - `/usr/lib/omamobile-npu/{runtime,firmware-tools,user-tools}/...`,
   - `/usr/lib/sysusers.d/omamobile-npu.conf` (the unprivileged
     `omamobile-npu` user/group) and `/usr/lib/tmpfiles.d/omamobile-npu.conf`,
   - GPL-2.0-or-later license text for the native C/ABI files at
     `/usr/share/licenses/omamobile-device-oulu/LICENSE.GPL-2.0-or-later`.
2. Apply the account once if `systemd-sysusers` has not run since install:
   `sudo systemd-sysusers /usr/lib/sysusers.d/omamobile-npu.conf`.
3. Extract the owner's own stock firmware into an owner-local directory and
   copy the extracted `root` tree to the chroot path (never commit it):

   ```sh
   /usr/lib/omamobile-npu/runtime/extract-npu-runtime.py \
     --from-zip ~/firmware/TRAC_cid51_A171VDH.45-24_full.zip \
     --out ~/android/reference/oulu-npu-runtime
   sudo install -d /var/lib/omamobile-npu
   sudo cp -a ~/android/reference/oulu-npu-runtime/root /var/lib/omamobile-npu/chroot
   sudo cp /usr/bin/npu-file /var/lib/omamobile-npu/chroot/vendor/bin/litert/npu-file
   sudo omamobile-npu-chroot check
   ```
   `omamobile-npu-chroot check` is read-only; `start` needs `/dev/apusys`.
4. Create `/etc/omamobile/npu-enable` only when you intend to start the
   chroot, then run `sudo omamobile-npu-stack start`. `omamobile-npu-stack`
   checks the oulu compatible, `/dev/apusys`, the enable file, the runtime
   tree, and a hang marker; `status` is read-only and `stop` tears down the
   namespace.

The chroot uses its own mount/PID/network namespaces, a read-only bind of the
runtime tree, a private tmpfs `/dev` exposing only the required nodes, a fresh
proc, read-only `/sys`, and drops to the non-root `omamobile-npu` user. No
partition, firmware, RPMB or NV write is performed by any script.

## 3. On-device validation order (T0/T1 → T5)

Run one process at a time on the phone; never run two validators or a
validator plus a live test simultaneously. Use `on-device-validate.sh` on the
rootfs, or the POSIX/busybox `npu-stream-validate.sh` on the streaming
initramfs/rootfs (it stops on first FAIL; `apu_ctl` is an external owner tool
passed with `--ctl`/`NPU_CTL` and is not shipped by this package).

| Order | Script / flag | Expected pass evidence | Stop if |
|---|---|---|---|
| T0/T1 read-only | `on-device-validate.sh` (default) or `npu-stream-validate.sh` | Identity `motorola,oulu`/`MT6878`; `/dev/apusys` + `/dev/apuext` present; rpmsg names `apu-mdw-rpmsg`, `mdla-tx-rpmsg`, `mdla-rx-rpmsg` once booted; DT mblocks secure+aee; debugfs `apusys/{info,firmware}` sane; `mdla: not probed`/missing `mdla/info` accepted while `&mdla` is disabled; no APU error markers. | Missing required node/marker, `[FAIL]`, SError/WDT/fault, or LK assert/cycle. |
| T2 power | `npu-stream-validate.sh --power --ctl <apu_ctl>` (after read-only pass) | `apu_ctl power on` rc 0; `aputop/status` `powered: yes`; dmesg powered-on marker; then `power off` rc 0 and `powered: no`. | RPC/FSM timeout, SMC error/hang; do not boot after failed power sequence without reboot. |
| T3 boot | `npu-stream-validate.sh --boot --ctl <apu_ctl>` | `apu_ctl boot start` rc 0; dmesg RV33 booted + `mdw: handshake done` + rpmsg channel; `apusys/info` `powered: yes booted: yes` and `mdw: ready=yes handshake=yes`; rpmsg channels present. | Boot timeout, `APU start SMC failed`, WDT, handshake failure, SError. **ATF boot SMCs are one-shot: after any failure reboot with the prior image; do not retry `boot start`.** |
| T4 firmware diag | `npu-stream-validate.sh --fw-load` (rootfs only) or `load_apusys_segments.py <img> --check [--kernel-staged]` | Kernel firmware debugfs `magic 0x58901690 segments 7` / `valid=1`; loader check passes with owner-local image (`--kernel-staged` enforces the inner container/8-segment/`hdr_len` limits the kernel accepts); streaming initramfs SKIP is expected. | Invalid/missing image, unexpected magic/segments, outer wrapper or >8 segments under `--kernel-staged`. |
| T4 handshake/mem | `on-device-validate.sh --handshake --mem` or `npu-stream-validate.sh --handshake --mem` | Handshake JSON `ok:true`, version 4, MDLA bit 2, nr0 probe ENOTTY; `/dev/apuext` HS returns 4; mem JSON ALLOC/mmap/MAP 32-bit/pattern/UNMAP ok. | Handshake timeout/error, missing MDLA bit, mem alloc/map error, non-32-bit VA, pattern mismatch. |
| T5 smoke | `on-device-validate.sh --smoke` (needs MDLA enabled) or `npu-stream-validate.sh --smoke` | Smoke JSON `ok:true`: handshake, mem, HANDSHAKE/DEV/MEM, 5-cmdbuf MDLA command (info 0x48, code 0x1C0 probe, PMU info + buf0/buf1), fence signaled, exec info ok; no WDT/SMMU fault. | Any failed stage, firmware `ret=1/2/3`, fence timeout/error, mdw timeout/bad growth, SError/SMMU/WDT; stop, capture logs, do not loop. |
| Model path | `npu-model-tiny.sh --execute` with owner-staged chroot | CPU/NPU outputs within tolerance (`--dtype` default tolerance 1 for int8/uint8, `1e-2` for float32), adapter log, APU active-time/thermal stable, no APU/SMMU/WDT dmesg markers. | Output mismatch, CPU fallback/unmappable op, fence/WDT/SMMU fault. |

All live stages of `on-device-validate.sh` require both oulu/MT6878 identity
and `powered=yes booted=yes`; a refusal clears all selected live stages and
does not invoke the client. `--expect-booted` turns the booted check into a
hard requirement. Any failed stage skips later opt-in stages. The default
V3 probe entry is a command-path probe only (MDLA v3.5 ISA is closed); use an
owner-compiled buffer via `--smoke --code` / V4 or the bionic chroot for real
model validation.

## 4. Expected dmesg/debugfs state (reference)

- `dmesg` probe markers: APU top mapped, RV33 probed (left off), MDLA probe
  when its node is enabled, LK mblock secure + aee-coredump lines, mdw
  handshake/rpmsg lines after T3.
- Debugfs: `/sys/kernel/debug/apusys/info` (`powered/booted/mdw/mblocks/mdla`),
  `/sys/kernel/debug/apusys/firmware`, `/sys/kernel/debug/aputop/status`;
  `/sys/kernel/debug/mdla/info` only when MDLA is enabled.
- Dmesg error markers to stop on: APU watchdog IRQ, RV33 boot timeout, APU
  start SMC failed, RPC PWR_RDY/FSM/power-chain ack timeout, mdw handshake
  failure, APU inbox timeout, CE exception IRQ, SMMU fault, SError.
- After MDLA is enabled later: expect `cfg0/cfg1` secure-default state
  (`valid: no`, BOOT/MAIN IPIs skipped) unless an owner-staged cfg is
  explicitly used; debugfs `mdla/info` `valid: yes` alone does not prove
  microcode was populated.

## 5. Risks, one-shot behavior and rollback

- Never flash `preloader`, `lk*`, `vbmeta*`, `dtbo*`, `misc`, `super` or
  `userdata`; keep phone flashing procedures in the companion kernel/image PR
  docs, not here.
- APU boot ATF SMCs are one-shot; a failed T3 attempt requires a clean reboot
  with the previous working image. Do not loop `boot start`.
- After any WDT/SError/SMMU fault/Oops: capture dmesg/pstore/logs, stop the
  chroot stack, disable the enable file, reboot clean before the next test.
- Rollback of userspace: `sudo omamobile-npu-stack stop`, remove
  `/etc/omamobile/npu-enable` (never auto-created), optionally uninstall the
  package. No boot files or enabled units are installed by the NPU package.

## 6. Hardware capture checklist

Record these outside the repo (no serials/IMEI/tokens in shared docs):
`/proc/device-tree/compatible`; DT APU/MDLA node statuses, mblocks and
`/proc/iomem` reserved ranges; full dmesg; `/sys/kernel/debug/apusys/{info,
firmware,mem,state}`; `/sys/kernel/debug/mdla/info` if enabled;
`/sys/kernel/debug/aputop/status`; `/proc/interrupts` lines for WDT 566,
mbox0 586, mbox1 587, CE 596, IOMMU 597..601 before/after each stage;
`/dev/apusys` `/dev/apuext` `/dev/mdlactl` modes and `/proc/misc`; firmware
version/hash and active slot from `/proc/cmdline`; validation JSON logs and
the exact failure stage/errno/hint; if V3 runs, `cmd_exec_info`,
`subcmd_exec_info`, `cmd_done_usr`, fence status, runtime PM active time and
APU thermal readings.

## 7. Offline checks

Before any phone action run the offline suite (`runtime/tests/test-all.sh`,
`test-validate-script.sh`, `test-stream-validate.sh`,
`firmware-tools/load_apusys_segments.py --selftest`), and when a kernel
checkout is available:

```sh
KERNEL_SRC=<kernel-checkout> \
  packages/omamobile-device-oulu/npu/runtime/tests/check-kernel-abi.sh --require-kernel-fixes
```

The ABI check is fail-closed under `--require-kernel-fixes` and reports a
clear `SKIP` when `KERNEL_SRC` is unset. See [`runtime/README.md`](runtime/README.md)
for the full offline/on-device command list.
