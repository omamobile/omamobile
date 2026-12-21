<!-- SPDX-License-Identifier: MIT -->
# oulu NPU runtime bring-up package

Clean-room userspace, firmware-loader and validation tooling for the MediaTek
APUSys / MDLA v3.5 NPU on Omarchy (Moto Edge 2025 `oulu`, MT6878). See
[`../BRINGUP-READY.md`](../BRINGUP-READY.md) for the full audit, blocking
kernel defects, tests, evidence and remaining hardware unknowns; see
[`../RUNTIME-POC.md`](../RUNTIME-POC.md) for the bionic chroot/model design.

**No vendor binaries live here.** Everything proprietary is extracted by the
owner from their own firmware into a directory outside the repository
(default `~/android/reference/oulu-npu-runtime` / `~/android/reference/oulu-npu-fw`).

## Files

| Path | What |
|---|---|
| `build.sh` | Offline build: native client/proto tests, firmware loader selftest, optional NDK `npu-probe`. Artifacts under `$OUT` (default `/tmp/opencode/npu-bringup/build`). |
| `native/apu-mdw-client.c` | Clean-room glibc `/dev/apusys` + `/dev/apuext` client: `selftest`, `layout`, `handshake`, `ext-hs`, `mem`, `cmd`, `smoke`; in-process mock backend (`--mock`); sync_file fence status check; page-aligned DMA-buf handling. |
| `native/mdw_proto.{h,c}` | Clean-room wire builders: 72-byte `mdw_ipi_msg` BASIC/DEV/MEM/APU_CMD/PARAM, v4 command buffer layout+builder matching `mdw_rv_cmd_v4.c`, MDLA v2.0 `mdla_run_cmd_sync` (0x48) + 0x1C0 command entry. |
| `native/mdw-proto-tool.c` | CLI to emit `ipi-basic`, `ipi-cmd`, a sample `v4` buffer, or a 0x1C0 MDLA probe entry. |
| `native/test-mdw-proto.c` | 118 offline checks for wire offsets, v4 layout/builder, validation rejects, MDLA buffers. |
| `native/test-apu-mdw.sh` | gcc+clang x86_64 builds, aarch64 LP64/NDK compile checks, unit + mock tests. |
| `bionic/npu-probe.c` | Bionic dlopen/dlsym probe for owner-extracted vendor libs (safe first chroot test). |
| `tests/on-device-validate.sh` | **On-device validation** (read-only default, explicit opt-in stages, `[PASS]/[FAIL]/[SKIP]` markers). |
| `tests/check-kernel-abi.sh` | Compares 71 field offsets/sizes/ioctl words with the kernel `mtk_apu.h` (defaults to fixed `wt-oulu-int3`); verifies the logical-size/page-align ABI fix and reports old K1/K2/K3 when pointed at `wt-oulu-apu2`. |
| `tests/test-validate-script.sh` | Offline fake-root tests of the validation script. |
| `tests/test-all.sh` | Runs the whole offline regression suite. |
| `tests/npu-bench.py`, `tests/model-matrix.json`, `tests/test-matrix.sh` | Model/inference matrix, compare/perf/power harness (existing). |
| `oulu-npu-files.list`, `extract-npu-runtime.py` | Owner-firmware extraction allowlist (115 files, hashes only) and staging tool. |
| `omamobile-npu-{chroot,exec,stack}` | Confined bionic chroot launcher/exec/opt-in stack. |
| `../firmware-tools/load_apusys_segments.py` | Validates `apusys.img` and stages owner-local `mdla_v3_5_cfg{0,1}.bin`. |

## Offline build + tests (no phone, no USB)

```sh
OUT=/tmp/opencode/npu-bringup/build \
  device/oulu/npu/runtime/tests/test-all.sh
# or individual pieces:
OUT=/tmp/opencode/npu-bringup/build device/oulu/npu/runtime/build.sh
OUT=/tmp/opencode/npu-bringup/build device/oulu/npu/runtime/native/test-apu-mdw.sh
python3 device/oulu/npu/firmware-tools/load_apusys_segments.py --selftest
KERNEL_SRC=.../omamobile-kernel/wt-oulu-apu2 \
  device/oulu/npu/runtime/tests/check-kernel-abi.sh
device/oulu/npu/runtime/tests/on-device-validate.sh --plan
```

## On-device validation runbook (Omarchy boots)

Run on the device itself (no adb/fastboot). The script refuses live ioctl
stages if `/proc/device-tree/compatible` is not `motorola,oulu` /
`mediatek,MT6878`. Build the client on the device (aarch64 glibc) or copy the
host static/dynamic build if ABI matches:

```sh
gcc -O2 -std=c11 -Wall -Wextra -Werror -I device/oulu/npu/user-tools -I device/oulu/npu/runtime/native \
  -o apu-mdw-client device/oulu/npu/runtime/native/apu-mdw-client.c device/oulu/npu/runtime/native/mdw_proto.c
export NPU_CLIENT=$PWD/apu-mdw-client
```

Stages, in order:

| Stage | Flag | What it does | Pass marker | Stop condition |
|---|---|---|---|---|
| V0 read-only | *(default)* | compatible identity, `/dev/apusys` + `/dev/apuext`, rpmsg `apu-mdw-rpmsg`/`mdla-tx/rx-rpmsg`, DT mblock nodes, debugfs `apusys/info`+`firmware`+`mdla/info`, thermal `apu`, optional staged firmware image check | `RESULT: PASS` with `[PASS]` lines | missing nodes/channels/handshake; `RESULT: FAIL` |
| V1 handshake | `--handshake` | `/dev/apusys` HANDSHAKE BASIC/DEV/MEM + UTIL, nr-0 probe must be ENOTTY, `/dev/apuext` HS must return 4 | `handshake content: version>=4, MDLA bit2, nr0 probe ENOTTY`; `/dev/apuext HS ioctl: version 4` | ENOTTY/EFAULT/EINVAL/ENOENT, version <4 or MDLA bit absent |
| V2 memory | `--mem` | 4 KiB MAIN `ALLOC` -> mmap -> `MAP`(32-bit) -> `DMA_BUF_IOCTL_SYNC` -> pattern -> `UNMAP` | `MDW memory: ALLOC/mmap/MAP(32-bit)/pattern/UNMAP` | alloc/map failure, non-32-bit VA, pattern mismatch |
| V3 MDLA/RV33 smoke | `--smoke` | reruns BASIC/DEV/MEM, checks MDLA dev bit/cores, DMA-buf, then CMD RUN with 1 MDLA subcmd + **2 cmdbufs** (idx0 `mdla_run_cmd_sync`, idx1 0x1C0 probe entry) through the kernel's v4 builder/fence/exec-info path | `MDLA/RV33 smoke: handshake + mem + cmd + poll + exec_info` and per-stage `[PASS] smoke stage ...` | any failed stage; fence timeout/error; WDT/SError -> stop, capture logs |
| V4 owner inference | `--smoke --code compiled_mdla_code.bin` | same as V3 but copies an owner-compiled MDLA code buffer into cmdbuf[1] (still 2-cmdbuf contract); compare output with CPU reference using `tests/npu-bench.py compare` | smoke `ok:true` + CPU/NPU comparison within tolerance | wrong output, SMMU/WDT/timeout -> stop |

Run examples:

```sh
# Read-only (default, safe):
device/oulu/npu/runtime/tests/on-device-validate.sh

# Full gated bring-up (explicit opt-in; one process; stream dmesg first):
device/oulu/npu/runtime/tests/on-device-validate.sh \
  --handshake --mem --smoke --fw-image /lib/firmware/mediatek/apusys.img \
  --log-dir /tmp/oulu-npu-logs
# Offline script self-test (fake root + mock backend, no device):
NPU_CLIENT=$OUT/apu-mdw-client \
  device/oulu/npu/runtime/tests/on-device-validate.sh --mock --handshake --mem --smoke
```

`--strict` turns any `[SKIP]` into a failed result. JSON logs (`handshake.json`,
`ext-hs.json`, `mem.json`, `smoke.json`, `fw-check.json`, debugfs copies) are
written to the log dir outside the repo.

**Note:** the kernel page-align ABI bug found in the first audit is fixed in
`wt-oulu-int3` commit `c5bf48d9e` (`mem->size` logical, `mem->alloc_size`
page-aligned backing; see [`../BRINGUP-READY.md`](../BRINGUP-READY.md) §1.1).
The client now requests/passes logical sizes (mmap uses page-aligned length;
MAP accepts logical or aligned size). On the older `wt-oulu-apu2` branch
V3/V4 `CMD RUN` still returns `-EINVAL`; on `wt-oulu-int3` it needs a full
kernel link/boot first. The MDLA v3.5 command ISA is closed, so the default V3
0x1C0 entry is a **command-path probe**, not a numerically verified inference;
use an owner-compiled buffer (V4 / bionic chroot) for real models.

## Firmware staging (owner-local only)

```sh
device/oulu/npu/firmware-tools/load_apusys_segments.py /path/to/apusys.img --check
OUT=~/android/reference/oulu-npu-fw
device/oulu/npu/firmware-tools/load_apusys_segments.py /path/to/apusys.img --out "$OUT"
# copy OUT/mdla_v3_5_cfg0.bin / cfg1.bin to /lib/firmware/mediatek/ on the device
# ONLY as an explicit bring-up step if MDLA cfg is missing; never commit them.
```

## When the kernel `/dev/apusys` is enabled

```sh
export NPU_CLIENT=$PWD/apu-mdw-client
$NPU_CLIENT handshake --json
$NPU_CLIENT mem --type main --size 4096 --align 4096 --json
$NPU_CLIENT smoke --timeout-ms 5000 --json          # wt-oulu-int3 (c5bf48d9e)
sudo device/oulu/npu/runtime/omamobile-npu-stack start   # requires /etc/omamobile/npu-enable
sudo device/oulu/npu/runtime/omamobile-npu-exec run /system/bin/npu-probe --json
```

Before running anything on the phone, read `../BRINGUP-READY.md` and follow the
safety rules: one process on the device, human approval, no preloader/firmware
partition writes, no vendor blobs in git, rollback = stop/disable/reboot.
