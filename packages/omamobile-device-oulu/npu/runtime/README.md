<!-- SPDX-License-Identifier: MIT -->
# oulu NPU runtime bring-up package

Clean-room userspace, firmware-loader and validation tooling for the MediaTek
APUSys / MDLA v3.5 NPU on Omarchy (Moto Edge 2025 `oulu`, MT6878). See
[`../BRINGUP-READY.md`](../BRINGUP-READY.md) for the audit and evidence,
[`../HARDWARE-BRINGUP.md`](../HARDWARE-BRINGUP.md) for the hardware bring-up
runbook, and [`../USERSPACE-RE.md`](../USERSPACE-RE.md) for the stock
userspace/ABI reverse engineering notes.

Native C ABI/builder/client files that follow the GPL-2.0 kernel headers are
GPL-2.0-or-later; Python and documentation files are MIT. The package installs
the GPL-2.0-or-later license text as
`/usr/share/licenses/omamobile-device-oulu/LICENSE.GPL-2.0-or-later`. No vendor
binaries live here. Everything proprietary is extracted by the owner from
their own firmware into a directory outside the repository (default
`~/android/reference/oulu-npu-runtime` / `~/android/reference/oulu-npu-fw`).

## Files

| Path | What |
|---|---|
| `build.sh` | Offline build: native client/proto tests + static `npu-file`, firmware loader selftest, optional NDK `npu-probe`/`npu-file`. Artifacts under `$OUT` (default `${HOME}/.cache/omamobile/npu-bringup/build`). |
| `native/apu-mdw-client.c` | Clean-room glibc `/dev/apusys` + `/dev/apuext` client: `selftest`, `layout`, `handshake`, `ext-hs`, `mem`, `cmd`, `smoke`; in-process mock backend (`--mock`); sync_file fence status check; page-aligned DMA-buf handling. |
| `native/mdw_proto.{h,c}` | Clean-room wire builders: 72-byte `mdw_ipi_msg` BASIC/DEV/MEM/APU_CMD/PARAM, v4 command buffer layout+builder matching `mdw_rv_cmd_v4.c`, MDLA v2.0 `mdla_run_cmd_sync` (0x48) + 0x1C0 command entry. |
| `native/mdw-proto-tool.c` | CLI to emit `ipi-basic`, `ipi-cmd`, a sample `v4` buffer, or a 0x1C0 MDLA probe entry. |
| `native/test-mdw-proto.c` | 120 offline checks for wire offsets, v4 layout/builder, validation rejects (including link-index bounds), MDLA buffers. |
| `native/npu-file.c` | Tiny libc helper for the confined chroot (`ls`, `cat`, recursive `mkdir`), installed as `/usr/bin/npu-file` (built static by the package; copy it into `<chroot>/vendor/bin/litert/npu-file` for model tests). |
| `native/test-apu-mdw.sh` | gcc+clang x86_64 builds, aarch64 LP64/NDK compile checks, unit + mock tests. |
| `bionic/npu-probe.c` | Bionic dlopen/dlsym probe for owner-extracted vendor libs (safe first chroot test). |
| `tests/on-device-validate.sh` | **On-device validation** (read-only default, explicit opt-in stages, `[PASS]/[FAIL]/[SKIP]` markers, live-stage identity/booted gates, stop after failure). Accepts the split board's MDLA-disabled state as expected. |
| `tests/check-kernel-abi.sh` | Compares 71 field offsets/sizes/ioctl words with kernel `mtk_apu.h` from an explicit `KERNEL_SRC` checkout; verifies the logical-size/page-align ABI fix and reports old K1/K2/K3. `--require-kernel-fixes` fails closed when `KERNEL_SRC`, the header, or `mtk-apu-mdw.c` is missing; `--selftest` checks that. |
| `tests/test-validate-script.sh` | Offline fake-root tests of the validation script (including refused live stages and MDLA disabled). |
| `tests/npu-stream-validate.sh` | POSIX/busybox-ash validation for streaming initramfs/rootfs; read-only default, opt-in T2–T5 stages, stops on first FAIL. Installed client defaults to `/usr/bin/apu-mdw-client` (or PATH); `apu_ctl` is an external owner tool passed via `--ctl`/`NPU_CTL`. |
| `tests/test-stream-validate.sh` | Fake-root tests for `npu-stream-validate.sh` (including fail-fast/refusal and MDLA disabled). |
| `tests/test-all.sh` | Runs the offline regression suite; ABI parity is verified only when `KERNEL_SRC` is provided and the final line says so explicitly. |
| `tests/npu-bench.py`, `tests/model-matrix.json`, `tests/test-matrix.sh` | Model/inference matrix, compare/perf/power harness, and gated test driver (`NPU_ROOT` default `${HOME}/android/reference/oulu-npu-runtime/root`; NDK stages skip when the NDK compiler is absent). |
| `oulu-npu-files.list`, `extract-npu-runtime.py` | Owner-firmware extraction allowlist (115 files, hashes only) and self-contained staging tool (carving logic built in, works when installed). |
| `omamobile-npu-{chroot,exec,stack}` | Confined bionic chroot launcher/exec/opt-in stack. Requires the `omamobile-npu` user (shipped in `omamobile-npu.sysusers.conf`) and `/etc/omamobile/npu-enable`. |
| `../firmware-tools/load_apusys_segments.py` | Validates `apusys.img` and stages owner-local `mdla_v3_5_cfg{0,1}.bin`. |

## Offline build + tests (no phone, no USB)

```sh
OUT=${HOME}/.cache/omamobile/npu-bringup/build \
  packages/omamobile-device-oulu/npu/runtime/tests/test-all.sh
# or individual pieces:
OUT=${HOME}/.cache/omamobile/npu-bringup/build packages/omamobile-device-oulu/npu/runtime/build.sh
OUT=${HOME}/.cache/omamobile/npu-bringup/build packages/omamobile-device-oulu/npu/runtime/native/test-apu-mdw.sh
python3 packages/omamobile-device-oulu/npu/firmware-tools/load_apusys_segments.py --selftest
KERNEL_SRC=<kernel-checkout> \
  packages/omamobile-device-oulu/npu/runtime/tests/check-kernel-abi.sh --require-kernel-fixes
packages/omamobile-device-oulu/npu/runtime/tests/on-device-validate.sh --plan
```

`test-all.sh` runs `check-kernel-abi.sh --selftest` always; UAPI parity is
checked only if `KERNEL_SRC` is set (and then with
`--require-kernel-fixes`). Without it, the final line reports the skip
explicitly instead of claiming a full ABI pass.

## On-device validation runbook (Omarchy boots)

Run on the device itself (no adb/fastboot; one process at a time). Live ioctl
stages require `motorola,oulu`/`mediatek,MT6878` identity and a booted APU
(`powered=yes booted=yes`); both checks refuse all selected live stages and
print `[FAIL]` if they do not pass. `--expect-booted` makes the booted state a
hard requirement instead of merely reporting it. Build the client on the
device (aarch64 glibc) or use the packaged `/usr/bin/apu-mdw-client`:

```sh
export NPU_CLIENT=/usr/bin/apu-mdw-client
```

Stages, in order:

| Stage | Flag | What it does | Pass marker | Stop condition |
|---|---|---|---|---|
| V0 read-only | *(default)* | compatible identity, `/dev/apusys` + `/dev/apuext`, rpmsg `apu-mdw-rpmsg`/`mdla-tx/rx-rpmsg`, DT mblock nodes, debugfs `apusys/info`+`firmware`+`mdla/info`, thermal `apu`, optional staged firmware image check | `RESULT: PASS` with `[PASS]` lines | missing nodes/channels/handshake; `RESULT: FAIL`. On the split board MDLA is intentionally disabled: DT `/mdla status=disabled`, `apusys/info` `mdla: not probed` and missing `mdla/info` are reported as expected `[INFO]`, not failures. |
| V1 handshake | `--handshake` | `/dev/apusys` HANDSHAKE BASIC/DEV/MEM + UTIL, nr-0 probe must be ENOTTY, `/dev/apuext` HS must return 4 | `handshake content: version>=4, MDLA bit2, nr0 probe ENOTTY`; `/dev/apuext HS ioctl: version 4` | ENOTTY/EFAULT/EINVAL/ENOENT, version <4 or MDLA bit absent; later live stages are skipped after a failure |
| V2 memory | `--mem` | 4 KiB MAIN `ALLOC` -> mmap -> `MAP`(32-bit) -> `DMA_BUF_IOCTL_SYNC` -> pattern -> `UNMAP` | `MDW memory: ALLOC/mmap/MAP(32-bit)/pattern/UNMAP` | alloc/map failure, non-32-bit VA, pattern mismatch |
| V3 MDLA/RV33 smoke | `--smoke` | reruns BASIC/DEV/MEM, checks MDLA dev bit/cores, DMA-buf, then CMD RUN with 1 MDLA subcmd + **5 cmdbufs**: idx0 `mdla_run_cmd_sync` (0x48), idx1 0x1C0 probe entry, idx2 PMU info (0x100), idx3/idx4 PMU buf0/buf1 (4 KiB) through the kernel's v4 builder/fence/exec-info path | `MDLA/RV33 smoke: handshake + mem + cmd + poll + exec_info` and per-stage `[PASS] smoke stage ...` | any failed stage; fence timeout/error; WDT/SError -> stop, capture logs |
| V4 owner inference | `--smoke --code compiled_mdla_code.bin` | same as V3 with the owner-compiled MDLA code buffer in cmdbuf[1] (still 5-cmdbuf contract); compare output with CPU reference using `tests/npu-bench.py compare` | smoke `ok:true` + CPU/NPU comparison within tolerance | wrong output, SMMU/WDT/timeout -> stop |

Note: `--smoke` needs an enabled MDLA node; the split board keeps MDLA disabled
unless its IOMMU path is brought up later, so expect V0 to pass while V3/V4
report MDLA unavailable until that enablement lands.

Model path: `tests/npu-model-tiny.sh --dry-run-plan` prints the planned owner
TinyML run through LiteRT `run_model` inside the chroot; `tests/model-matrix.json`
lists the wider matrix and the owner `neuron-run` command templates
(`omamobile-npu-exec run /vendor/bin/neuron-run ...`). None of those vendor
binaries or models ships in the package.

Run examples:

```sh
# Read-only (default, safe):
packages/omamobile-device-oulu/npu/runtime/tests/on-device-validate.sh

# Full gated bring-up (explicit opt-in; one process; stream dmesg first):
packages/omamobile-device-oulu/npu/runtime/tests/on-device-validate.sh \
  --handshake --mem --smoke --fw-image /lib/firmware/mediatek/apusys.img \
  --log-dir /tmp/oulu-npu-logs
# Offline script self-test (fake root + mock backend, no device):
NPU_CLIENT=$OUT/apu-mdw-client \
  packages/omamobile-device-oulu/npu/runtime/tests/on-device-validate.sh --mock --handshake --mem --smoke
```

`--strict` turns any `[SKIP]` into a failed result. JSON logs (`handshake.json`,
`ext-hs.json`, `mem.json`, `smoke.json`, `fw-check.json`, debugfs copies) are
written to the log dir outside the repo.

**Note:** the kernel page-align ABI fix keeps `mem->size` logical and adds
page-aligned `mem->alloc_size` backing (see
[`../BRINGUP-READY.md`](../BRINGUP-READY.md) §1.1). The client now
requests/passes logical sizes (mmap uses page-aligned length; MAP accepts
logical or aligned size). The MDLA v3.5 command ISA is closed, so the default
V3 0x1C0 entry is a **command-path probe**, not a numerically verified
inference; use an owner-compiled buffer (V4 / bionic chroot) for real models.

## Firmware staging (owner-local only)

```sh
IMG=~/android/reference/oulu-fw/apusys.img
OUT=~/android/reference/oulu-npu-fw
packages/omamobile-device-oulu/npu/firmware-tools/load_apusys_segments.py "$IMG" --check
packages/omamobile-device-oulu/npu/firmware-tools/load_apusys_segments.py "$IMG" --out "$OUT"
# copy OUT/mdla_v3_5_cfg0.bin / cfg1.bin to /lib/firmware/mediatek/ on the device
# ONLY as an explicit bring-up step if MDLA cfg is missing; never commit them.
```

`--check` is validate-only and rejects `--out`/`--json`/`--extract-segments`.
Add `--kernel-staged` to enforce the exact staged-inner form the kernel
`mtk-apu-fw.c` validator accepts (inner `0x58901690` at offset 0, <=8 segments,
`hdr_len <= 0x10000`); `on-device-validate.sh --fw-image` uses
`--check --kernel-staged`.

## Chroot runtime tree provisioning

Install the package, then create the unprivileged user (shipped as
`/usr/lib/sysusers.d/omamobile-npu.conf`; `systemd-sysusers` applies it at
boot, or run it once) and stage the owner-extracted tree:

```sh
sudo systemd-sysusers /usr/lib/sysusers.d/omamobile-npu.conf
/usr/lib/omamobile-npu/runtime/extract-npu-runtime.py \
  --from-zip ~/firmware/TRAC_cid51_A171VDH.45-24_full.zip \
  --out ~/android/reference/oulu-npu-runtime
sudo install -d /var/lib/omamobile-npu
sudo cp -a ~/android/reference/oulu-npu-runtime/root /var/lib/omamobile-npu/chroot
sudo cp /usr/bin/npu-file /var/lib/omamobile-npu/chroot/vendor/bin/litert/npu-file
sudo omamobile-npu-chroot check
```

(When running from a source checkout, use
`packages/omamobile-device-oulu/npu/runtime/extract-npu-runtime.py` and
`packages/omamobile-device-oulu/npu/runtime/omamobile-npu-chroot check`; installed
commands are `/usr/bin/omamobile-npu-chroot`, `/usr/bin/omamobile-npu-exec` and
`/usr/bin/omamobile-npu-stack`.) The chroot's `start` is gated on
`/etc/omamobile/npu-enable` and `/dev/apusys`.

```sh
sudo omamobile-npu-stack start   # requires /etc/omamobile/npu-enable
sudo omamobile-npu-exec run /system/bin/npu-probe --json
```

Before running anything on the phone, read [`../BRINGUP-READY.md`](../BRINGUP-READY.md)
and [`../HARDWARE-BRINGUP.md`](../HARDWARE-BRINGUP.md) and follow the safety
rules: one process on the device, human approval, no preloader/firmware
partition writes, no vendor blobs in git, rollback = stop/disable/reboot.
