<!-- SPDX-License-Identifier: MIT -->
# oulu MT6878 APU/MDLA — runtime bring-up readiness package

> **Owner-reported update (2026-12-29, not re-verified in this tree):** after
> the 2026-12-19 offline audit below, the owner reported exercising
> compiled-model inference on the phone: a default-on MobileNetV2 soak ran
> 1020/1020 inferences clean (mean 1.094 ms, 913.9 inf/s); micro_speech int8
> matched reference output bit-for-bit (25/25); MobileNetV3 (EdgeTPU PTQ)
> compiled 79/79 ops and matched top-1 20/20 on 25 runs with 3/1001 output
> bins differing by at most 29/255; SSD/EfficientNet only partially compiled
> and LSTM was rejected; no APU thermal zone or frequency policy was
> observed. These are **owner-reported claims**: no phone was touched by this
> audit, and no logs/model files for those runs are committed here, so they
> are not independently reproducible from this tree. The 2026-12-19 status
> and §6/§7 unknowns below describe the offline audit only.

Status (2026-12-19): **offline audit and tooling only** (no phone, USB, adb,
fastboot, flash, reboot, kernel build or hardware register touched by this
task). Scope: audit and completion of
`packages/omamobile-device-oulu/npu/{runtime,user-tools,firmware-tools}`
against the APU kernel/MDW ABI, plus opt-in on-device validation scripts. No
vendor blob is committed; no serial/IMEI/MEID is recorded here. No kernel file
was modified by this task. The kernel side lives in the companion split PR
stack (`oulu-tee-fp`/`oulu-npu`); this userspace PR only documents and checks
its ABI.

Labels: **[V]** verified offline in source/artifact/compile/test this session,
**[C]** claimed by an existing report/owner (not re-proved here), **[U]**
needs hardware/firmware. The on-phone results above are **[C]**.

## 0. Bottom line

1. **The blocking kernel ABI bug found during the first audit is fixed in the
   kernel split stack.** The kernel APU/MDW patches (originally commit
   `c5bf48d9e`, "soc: mediatek: apu: fix MDW logical vs page-aligned buffer
   sizes") keep the requested logical size in `mem->size` (vendor `mdw_mem`
   semantics) and add `mem->alloc_size` for the `PAGE_ALIGN(size)` coherent
   DMA/dma-buf backing, so `mdw_cmd_ctx_alloc()`'s strict `mem->size ==
   cb->size` and `exec_mem->size == 0x20 + 0x2c * num_subcmds` checks work.
   Userspace is aligned to request/pass logical sizes (while MAP also accepts
   the aligned size for compatibility). Older/out-of-tree pre-fix snapshots
   still have the original bug where every `APU_MDW_IOCTL_CMD` RUN returned
   `-EINVAL`; see §1.1.
2. **Userspace bugs found and fixed**: `--json` was documented but rejected by
   the CLI parser; CMD submitted only one MDLA cmdbuf while the MDLA handler
   requires `MIN_CMDBUF_NUM=2`; `smoke` now uses the firmware-required
   **5-cmdbuf** contract (0x48 info, 0x1C0 code, PMU info, PMU buf0, PMU
   buf1); the mock disagreed with the kernel on `FREE`/`FLUSH`/`INVALIDATE`,
   page alignment and `HIGHADDR`; and firmware failures (`reply.ret != 0`)
   leave `exec_infos` zeroed, so the client queries the `sync_file` fence
   status instead of trusting `exec_info.ret`.
3. **Missing pieces added**: clean-room `mdw_proto.{h,c}` (72-byte
   `mdw_ipi_msg` handshake/APU_CMD/PARAM builders, v4 command-buffer builder
   matching `mdw_rv_cmd_v4.c` byte-for-byte, MDLA 0x1C0 entry + 0x48
   `mdla_run_cmd_sync` builders), `mdw-proto-tool`, `firmware-tools/
   load_apusys_segments.py` (segment validation + owner-local `cfg0`/`cfg1`
   staging loader + synthetic selftest), `apu-mdw-client smoke` (RV33/MDW
   handshake + mem + 5-cmdbuf MDLA probe), `runtime/tests/on-device-validate.sh`
   (read-only default, explicit opt-in flags, identity/booted gates,
   `[PASS]/[FAIL]/[SKIP]` markers, stop-after-failure), `runtime/tests/
   npu-stream-validate.sh` (POSIX/busybox-ash, stops on first FAIL),
   `runtime/build.sh`, `runtime/tests/check-kernel-abi.sh`, fake-root tests and
   `test-all.sh`.
4. **Offline builds/tests pass** with gcc 16.2, clang 23.1, NDK r28 aarch64
   clang, and Python 3.14: 120 proto checks, 36 client selftests, 31
   firmware-loader selftest checks, 71 kernel/UAPI parity fields when
   `KERNEL_SRC` is supplied, fake-root validation script tests, and the full
   `test-all.sh` suite. `test-all.sh` explicitly reports when the kernel ABI
   parity step is skipped because `KERNEL_SRC` is unset.
5. **What was still unknown on hardware at the 2026-12-19 offline audit** is listed in §6 (later owner-reported phone results are summarized at the top and are not re-verified here): LK mblock/firmware
   presence, ATF SMC behavior, APUMMU/4-bank SMMU1 acceptance of direct 32-bit
   DMA addresses, RV33 handshake values/channel names, MDLA cfg0/cfg1 boot
   method, and the closed MDLA v3.5 command ISA. A handcrafted command entry
   is a **command-path probe**, not a numerically verified inference; real
   inference should use an owner-compiled buffer via the bionic chroot.
6. **MDLA stays disabled on the split board** (`&mdla` is not enabled until
   its IOMMU path is enabled). The kernel therefore reports `mdla: not probed`
   and exposes no `/sys/kernel/debug/mdla/info` or `/dev/mdlactl` by default;
   the validators accept that state as expected. The legacy `/dev/mdlactl`
   code is still present and would register when the node is enabled, but the
   active oulu path is `/dev/apusys` + `/dev/apuext` (MDW over rpmsg).

## 1. Audit: runtime/user-tools/firmware-tools vs kernel ABI and firmware RE

Kernel evidence: the split kernel stack's `include/uapi/linux/mtk_apu.h` and
`drivers/soc/mediatek/apu/mtk-apu-mdw.c` (`oulu-npu`; the APU UAPI and driver
files are in that split stack branch). The fixed driver keeps logical
`mem->size` and adds `mem->alloc_size = PAGE_ALIGN(size)`; the UAPI header
is unchanged. Firmware
evidence: owner-local stock `apusys.img` SHA-256
`a403ca3823e8e03cac0a018489703cd4994a2941a182cfda5d37a555ba0b2762`
(analysed read-only at `${HOME}/.cache/omamobile/npu-fw/apusys.img`, not
copied into the repo).

### 1.1 Kernel ABI defect K1/K2/K3 — fixed in the kernel split stack [V]

**Original defect (pre-fix snapshots):** `mdw_mem_alloc_ioctl()` did
`size = PAGE_ALIGN(size); mem->size = size;`, while `mdw_cmd_ctx_alloc()`
required the exact logical sizes:

| # | Original problem | Original impact | Resolution |
|---|---|---|---|
| K1 | `alloc` overwrote `mem->size` with `PAGE_ALIGN(size)`; `ctx->exec_mem->size != ctx->exec_size` (exact `0x20 + 0x2c*nsc`, 76..2840 B) could never match | Every `CMD RUN/RUN_STALE/ENQ` failed `-EINVAL` before firmware | `mem->size` stays the user-requested logical size; new `mem->alloc_size = PAGE_ALIGN(size)` is used only for the coherent DMA/dma-buf backing; equality check stays strict against logical size |
| K2 | CMD cmdbuf check `mem->size != cb->size` compared against a page-rounded allocation | cmdbuf size had to be page-aligned, unlike vendor `mdw_mem` where `m->size` is requested | Same logical-size split; userspace requests/passes logical cmdbuf size (e.g. 448-byte 0x1C0 code, 0x48 info), equality check unchanged |
| K3 | MAP check `size && size != mem->size` rejected non-page-aligned `map.size` | MAP required page-aligned size | MAP accepts `0`, logical `mem->size`, or page-aligned `mem->alloc_size`; userspace passes logical size |

**Userspace alignment:** the clean-room `apu-mdw-client` requests logical
sizes for ALLOC (`exec_size` 76, `info` 0x48, code 0x1C0/owner file size,
cmdbuf files) while mmap-ing the page-aligned dma-buf length; MAP and
`mdw_subcmd_cmdbuf.size` use logical sizes; `mock_mem` models the fixed kernel
(`size` + `alloc_size`; MAP accepts either; CMD checks logical equality), and
a regression test covers an unaligned `size=100` request backed by
`PAGE_ALIGN=4096`. `check-kernel-abi.sh` reports the fixed ABI against an
explicit `KERNEL_SRC` checkout and still reports old K1/K2/K3 when pointed at
a pre-fix tree (`--require-kernel-fixes` fails on the old tree).

### 1.2 Other audit findings fixed in userspace [V]

- `apu-mdw-client`: `--json` parse (documented in README/runbook) was missing
  and returned exit 2; fixed.
- `apu-mdw-client`: `cmd` only created one cmdbuf; `mdla_util.h`
  `MIN_CMDBUF_NUM=2`, `CMD_INFO_IDX=0`, `CMD_CODEBUF_IDX=1`, and the MDLA
  driver rejects `<2`; added `smoke` with the **5-cmdbuf** contract (idx0
  0x48-byte `mdla_run_cmd_sync`, idx1 0x1C0-byte code entry, idx2 PMU info,
  idx3/idx4 PMU result buffers) and made live MDLA `cmd` reject `<2` cmdbufs.
  `cmd --cmdbuf` is repeatable (max 8).
- Fence error visibility: `mdw_cmd_ioctl()` returns 0 and delivers firmware
  errors through the dma-fence; `mdw_exec_cmd()` skips copying exec infos on
  early failure, leaving user exec_infos zeroed. Client queries
  `SYNC_IOC_FILE_INFO` (`0xc0383e04`, `sync_file_info.status`) after poll;
  nonzero status is a failure even if `exec_info.ret == 0`.
- Mock backend aligned with the fixed ABI: logical `size` + `PAGE_ALIGN`
  `alloc_size`, type/limit checks (`MAIN/SYSTEM/SYSTEM_ISP/SYSTEM_APU`, ≤256
  MiB, align power-of-two ≤1 MiB), `HIGHADDR` parity, MAP accepts logical or
  aligned size, FLUSH/INVALIDATE bounds against `alloc_size`, FREE=0, UNMAP,
  CMD validation (priority, subcmd/cb limits, logical cb size, exact logical
  exec size, adj/link rules including `producer_idx`/`consumer_idx` bounds).
- Client alignment: ALLOC requests logical sizes (`exec_size` 76, info 0x48,
  code 0x1C0/owner size, cmdbuf files) while mmap uses page-aligned length;
  MAP and `mdw_subcmd_cmdbuf.size` pass logical sizes. Tested with unaligned
  `size=100` (`alloc_size=4096`) mock regression.
- `apu-mdw-abi.h`: field-for-field LP64 layout confirmed against kernel
  `mtk_apu.h` (71 fields/ioctl words, automated in
  `runtime/tests/check-kernel-abi.sh`); added `F_MDW_MEM_*`, kernel limit
  constants, MDLA v2.0 `mdla_run_cmd_sync` (0x48: req@0, res@0x20,
  mdla_id@0x40) and 0x1C0 entry offset/bit constants with static asserts.
- `/dev/apuext` HS probe added (`ext-hs`, expects version 4); nr-0
  `0xc0284100` probe expected `-ENOTTY` recorded in handshake JSON.
- Firmware loader (`firmware-tools/load_apusys_segments.py`) added: validates
  outer `part_hdr`, `0x58901690` chain, required segs 0/2/3/9, id1 split,
  CE bin records; stages `cfg0` (0x400 = id2 padded) and `cfg1` (0xFF00 = id3
  at offset 0 padded) named `mdla_v3_5_cfg{0,1}.bin` from the owner's own
  `apusys.img`, refusing output inside a git checkout; never committed.
- Kernel audit note: `mtk-mdla.c` sets `mdla->cfg_valid = true`
  unconditionally after allocation, so debugfs `mdla/info` `valid: yes` does
  **not** prove microcode was staged/populated (PreSecureBoot leaves buffers
  zeroed); use boot_method + dmesg `loaded mediatek/mdla_v3_5_cfg*.bin` lines
  and the smoke command result instead. `mtk_mdla_load_cfg()` loads owner
  files only for `boot-method` `array`/`bin`/`elf`, not default
  `PreSecureBoot`; stock DT has no `boot-method`.

### 1.3 Kernel/UAPI parity and existing artifact audit [V]

- `runtime/tests/check-kernel-abi.sh` compared 71 field offsets/sizes/ioctl
  words between `user-tools/apu-mdw-abi.h` and kernel `mtk_apu.h`: **identical**
  (handshake `0xc0284120`, mem `0xc0304121`, cmd v4 `0xc0984122`, util
  `0xc0204123`, ext HS `0xc0204501`, ext CMD `0xc0204502`, all union sizes).
  The check requires an explicit `KERNEL_SRC`; without it the script reports
  `KERNEL_ABI_CHECK: SKIP`, and `test-all.sh` labels the skip explicitly.
- Existing `firmware-tools` re-run against the stock image (read-only):
  `parse_apusys.py` 7 segments / chain end `0x1207c0` exact; `parse_cebin.py`
  3 `RCX_MDLA` records (sizes 0x210/0x260/0x1b0 at `0x190a4400/0x190a4610/
  0x190a4870`); `parse_rpmsg_table.py` 23 entries at body `0x124e0`;
  `parse_codebook.py` 257 tables/66 non-empty modules.
- Existing firmware tools, `USERSPACE-RE.md`, bionic chroot scripts and
  `npu-bench.py` were read and cross-checked against the updated client and
  the paired mainline kernel; `USERSPACE-RE.md` §3.3 now records the
  vendor-stock `FREE`/`FLUSH`/`INVALIDATE` `-EINVAL` behavior alongside the
  paired mainline kernel's implemented ops (FREE 0, FLUSH/INVALIDATE
  supported) and the correct `DMA_BUF_IOCTL_SYNC` value `0x40086200`.

## 2. Files added/modified

See [`runtime/README.md`](runtime/README.md),
[`firmware-tools/README.md`](firmware-tools/README.md) and
[`user-tools/README.md`](user-tools/README.md) for the current file list.
No vendor blob or >1 MiB file is added; no serials/IMEI/MEID are recorded. The
companion kernel fix lives in the split kernel PR stack, not this userspace
PR.

## 3. Offline tests and evidence

Environment: gcc 16.2.1, clang 23.1.7, Android NDK r28
(`aarch64-linux-android34-clang`), Python 3.14.10, GNU make 4.4.1.

| # | Check | Command | Result |
|---|---|---|---|
| 1 | Full offline suite | `OUT=${HOME}/.cache/omamobile/npu-bringup/build packages/omamobile-device-oulu/npu/runtime/tests/test-all.sh` | **PASS**; ABI parity verified only with `KERNEL_SRC` set, otherwise the final line reports the skip explicitly |
| 2 | Offline build | `packages/omamobile-device-oulu/npu/runtime/build.sh` | **PASS** — gcc/clang x86_64 client+proto+tools+static `npu-file`; NDK aarch64 `npu-probe`+static `npu-file`; loader selftest |
| 3 | ABI parity/audit | `KERNEL_SRC=<kernel-checkout> runtime/tests/check-kernel-abi.sh --require-kernel-fixes` | **PASS** — 71 fields identical; fixed ABI detected; `--require-kernel-fixes` fails on a pre-fix tree or missing source; `--selftest` covers missing-source behavior |
| 4 | Proto unit tests | `test-mdw-proto` | **PASS** 120/120 checks: wire offsets, 72-byte IPI, v4 layouts `0x138`/`0x1f8`, byte-level header/sc/cb/ammu/links, validation rejects including link-index boundaries, MDLA info/entry |
| 5 | Proto tool | `mdw-proto-tool` | **PASS** — `ipi-basic` 72 B (id=2 at byte 8), `v4` 4096 B page buffer (layout total 0x148 for 2 cmdbufs), `mdla-entry` 448 B (`LAYER_END` bit set) |
| 6 | Client selftest | `apu-mdw-client selftest` | **PASS** 36/36 checks |
| 7 | Native mock tests | `runtime/native/test-apu-mdw.sh` | **PASS** — handshake/ext-hs/mem/cmd/smoke mock; unaligned logical `size=100` / `alloc_size=4096` regression; VLM `EOPNOTSUPP`, HIGHADDR `EINVAL`, live MDLA `<2` cmdbufs rejected, 5-cmdbuf smoke (logical sizes), owner `--code` smoke, absent `/dev/apusys` ENOENT |
| 8 | Firmware loader selftest | `firmware-tools/load_apusys_segments.py --selftest` | **PASS** 31 checks (valid/malformed/short inputs, kernel-staged outer/9-segment rejection + repo-out guard) |
| 9 | Firmware loader real image | `load_apusys_segments.py <apusys.img> --check` and `--out ${HOME}/.cache/omamobile/npu-bringup/fw-out` | **PASS** — file SHA matches; chain end 1,181,632; id0/1/2/3/4/9/10 hashes match; cfg0 1024 B SHA `85a75293…f378c`, cfg1 65,280 B SHA `2ffdd616…bcc74c`; repo `--out` refused exit 1; `--check --out` rejected |
| 10 | Validation scripts | `tests/test-validate-script.sh`, `tests/test-stream-validate.sh`, `on-device-validate.sh --mock --handshake --mem --smoke` | **PASS** — fake-root passes; non-oulu/unbooted/refused live stages invoke no client; failed stages stop later stages; disabled MDLA state accepted; `--strict` SKIP→FAIL; `--plan` works |
| 11 | Bench/matrix | `npu-bench.py selftest`, `npu-bench.py list`, `test-matrix.sh list`, `preflight` | **PASS** — 11 selftest cases; 6 matrix tests; preflight JSON on host (not oulu, expected `ok:false`) |
| 12 | Existing firmware tools | `parse_apusys.py --no-extract`, `parse_cebin.py`, `parse_rpmsg_table.py`, `parse_codebook.py` on stock image | **PASS** — see §1.3 |

Key evidence commands (reproducible):

```sh
OUT=${HOME}/.cache/omamobile/npu-bringup/build packages/omamobile-device-oulu/npu/runtime/tests/test-all.sh
python3 packages/omamobile-device-oulu/npu/firmware-tools/load_apusys_segments.py --selftest
python3 packages/omamobile-device-oulu/npu/firmware-tools/load_apusys_segments.py <apusys.img> --check
KERNEL_SRC=<kernel-checkout> \
  packages/omamobile-device-oulu/npu/runtime/tests/check-kernel-abi.sh --require-kernel-fixes
```

## 4. On-device validation runbook

Script: `packages/omamobile-device-oulu/npu/runtime/tests/on-device-validate.sh`.
Runs on the Omarchy device itself; no adb/fastboot/USB. **Default is
read-only**; only explicit flags open `/dev/apusys`/`/dev/apuext` or allocate
memory. Identity is checked from `/proc/device-tree/compatible`
(`motorola,oulu` or `mediatek,MT6878`) and live stages also require
`powered=yes booted=yes`; either refusal clears all selected live stages (and
invokes no client). `--expect-booted` makes the booted state a hard
requirement. On the split board MDLA is intentionally disabled: DT
`/mdla status=disabled`, `apusys/info` `mdla: not probed`, and missing
`mdla/info` are reported as expected `[INFO]` in V0.

```sh
# build client on device (or use the packaged /usr/bin/apu-mdw-client):
export NPU_CLIENT=/usr/bin/apu-mdw-client

# V0 read-only (default)
packages/omamobile-device-oulu/npu/runtime/tests/on-device-validate.sh --log-dir /tmp/oulu-npu-logs

# V1/V2/V3 opt-in (stream dmesg first; one process on device; human approval)
packages/omamobile-device-oulu/npu/runtime/tests/on-device-validate.sh \
  --handshake --mem --smoke --log-dir /tmp/oulu-npu-logs

# V4 owner-compiled code buffer (5-cmdbuf contract: info + code + PMU buffers)
packages/omamobile-device-oulu/npu/runtime/tests/on-device-validate.sh \
  --smoke --code owner_compiled_code.bin --log-dir /tmp/oulu-npu-logs
```

| Stage | Flag | Checks / action | Expected marker | Stop condition |
|---|---|---|---|---|
| V0 | *(none)* | compatible identity; `/dev/apusys` + `/dev/apuext`; `/dev/mdlactl` info; `/sys/bus/rpmsg/devices` names `apu-mdw-rpmsg`, `mdla-tx-rpmsg`, `mdla-rx-rpmsg`; DT mblock nodes `mediatek,apu_apusys-rv_secure` / `_aee-coredump`; debugfs `/sys/kernel/debug/apusys/{info,firmware}`, `/sys/kernel/debug/mdla/info` (absent expected when MDLA disabled); thermal `apu`; optional staged firmware image validation | `[PASS] ...`, `RESULT: PASS` | missing node/channel/handshake/version mismatch; `[FAIL]` → stop |
| V1 | `--handshake` | `/dev/apusys` `0xc0284120` BASIC/DEV/MEM + UTIL; nr0 probe ENOTTY; `/dev/apuext` `0xc0204501` returns 4 | `handshake content: version>=4, MDLA bit2, nr0 probe ENOTTY`; `/dev/apuext HS ioctl: version 4` | ENOTTY/EINVAL/EFAULT/ENOENT, version<4, no MDLA bit; later stages stop |
| V2 | `--mem` | 4 KiB MAIN ALLOC → mmap → MAP(32-bit) → DMA_BUF_IOCTL_SYNC → pattern → UNMAP | `MDW memory: ALLOC/mmap/MAP(32-bit)/pattern/UNMAP` | alloc/map error, non-32-bit VA, pattern mismatch |
| V3 | `--smoke` | BASIC/DEV/MEM, MDLA bit/cores, DMA-buf, CMD RUN with 1 MDLA subcmd + 5 cmdbufs (idx0 `mdla_run_cmd_sync` 0x48, idx1 0x1C0 code, idx2 PMU info, idx3/4 PMU buf0/buf1), kernel v4 builder/fence/exec_info | `MDLA/RV33 smoke: ...` plus `[PASS] smoke stage *` | any failed stage; fence timeout/error; WDT/SError/IOMMU fault → stop, capture logs; needs MDLA enabled |
| V4 | `--smoke --code FILE` | same as V3 with owner-compiled code buffer in cmdbuf[1] (count = ceil(size/0x1C0) or `--count`); compare output to CPU with `tests/npu-bench.py compare` | smoke `ok:true`, JSON `code_source: owner-file`; benchmark comparison within tolerance | wrong output, SMMU/WDT/timeout → stop |

Safety/rollback: script never writes partitions/firmware/RPMB/NV, never
`modprobe`/`rmmod`, never touches preloader/vbmeta; only opens the two device
nodes in opt-in stages. Rollback = `omamobile-npu-stack stop` if chroot was
started, disable the enable file, reboot. The default 0x1C0 probe entry
exercises the command path only; it is not verified numerical inference
(MDLA v3.5 ISA closed). No vendor blobs are committed or required by the
script (owner `--code` stays outside the repo).

## 5. First-boot capture checklist (what to record)

Run on the device after Omarchy boots; store logs outside the repo (e.g.
`/tmp/oulu-npu-logs`), no serials/IMEI/tokens in shared docs:

1. Identity / DT: `tr '\0' ' ' < /proc/device-tree/compatible`; find APU DT
   nodes (`apusys-rv@190e1000`, `apu-mdw-rpmsg`, `mdla-tx-rx-rpmsg`, MDLA
   node status, `/apusys-apummu`, `/apu_iommu0` + bank nodes); dump mblock
   node `reg` pairs and `/proc/iomem` reserved ranges
   (`apu_apusys-rv*`).
2. Kernel driver log: `dmesg | grep -iE 'apusys|mdw|mdla|aputop|rpmsg|WDT|SError|IOMMU|SMMU|fault|mblock'`;
   capture full dmesg from early boot if possible (preserve prior boot log).
3. Debugfs: `cat /sys/kernel/debug/apusys/{info,firmware,mem,state}` (state is
   0600 root), `cat /sys/kernel/debug/mdla/info` when MDLA is enabled,
   `/sys/kernel/debug/mdla/timeout_ms`, `/sys/kernel/debug/aputop/status`,
   `/sys/kernel/debug/iommu/status` if present.
4. Devices/sysfs: `ls -l /dev/apusys /dev/apuext /dev/mdlactl`,
   `cat /proc/misc`; list `/sys/bus/rpmsg/devices/*/name` and basenames; check
   `/sys/class/thermal/thermal_zone*/type` (`apu` temp),
   `/sys/bus/platform/devices/*apu*/power/runtime_active_time` and
   `runtime_status` (matches nested `soc/1c000000.apu-top` and
   `soc/190e1000.apusys-rv` as well as the direct glob).
5. Interrupts: `/proc/interrupts` lines for RV WDT 566, mbox0 586, mbox1 587,
   CE 596, IOMMU 597..601 before/after each stage; note counts.
6. Firmware: `/lib/firmware/updates/mediatek/apusys.img` presence/validation via
   `load_apusys_segments.py --check`; `mdla_v3_5_cfg{0,1}.bin` presence;
   kernel `staged_firmware` debugfs; LK/UART log lines for
   `platform_load_apusys_rv` / magic `0x58901690` / `app_load_apusys_rv` if
   accessible; active slot from `/proc/cmdline` and whether `apusys_a`/`b` is
   populated (do not read/modify partitions from the script).
7. Validation logs: run V0→V1→V2→V3 with `--log-dir /tmp/oulu-npu-logs`; keep
   `handshake.json`, `ext-hs.json`, `mem.json`, `smoke.json`,
   `apusys-info.txt`, `mdla-info.txt`, `fw-check.json`; capture any failure
   errno/stage/hint.
8. If V3 passes, capture `cmd_exec_info` (`total_us`, `ret`, `sc_rets`),
   `subcmd_exec_info` (`driver_time`, `ip_time`, `ret`,
   `executed_core_bitmap`), `cmd_done_usr`, fence status, and whether MDLA
   WDT/timeout or IOMMU fault appears in dmesg.
9. Suspend/idle (later): runtime PM active_time delta, thermal, `systemctl
   suspend` behavior, dmesg after resume.

## 6. Exact remaining unknown hardware parameters (2026-12-19 offline audit)

| Area | Unknown parameter(s) | How first boot resolves it |
|---|---|---|
| LK preload / mblocks | Whether LK fixup adds `mediatek,apu_apusys-rv_secure` and `_aee-coredump` nodes; their `reg` start/size; disjointness from System RAM; whether slot B boot loads `apusys.img` from `apusys_a` or `apusys_b`; firmware banner/version from `APU_IPI_INIT` | DT nodes + `/proc/iomem` + LK/UART log + debugfs `apusys/info` `mblocks`/`firmware_version` |
| ATF SMC / power | Whether stock ATF implements `MTK_SIP_APUSYS_CONTROL` `0x8200051e` ops 7 (DEVAPC), 9 (RESET_MP), 10 (SETUP_BOOT), 11 (START_MP), 12 (STOP_MP), 13/16 (WDT/CG), 30 (SETUP_APUMMU); `0x82000049` / `0x82000806`; PWR_RCX status/ACK bit values; APU top clock/PLL/OPP rates and PMIC supplies; thermal limit | T2 `apu_ctl power on/off`, debugfs `aputop/status`, dmesg SMC return codes, clock tree/thermal reads |
| APUMMU / 4-bank SMMU1 | Whether mainline 1-bank `mtk_iommu` aperture or full 4-bank vendor SMMU is active/needed; whether RV33 firmware accepts direct 32-bit physical DMA addresses with zeroed `mdw_rv_msg_ammu_v4` table (`table_size=0`) or faults; actual APUMMU table/VSID format if needed; MDLA tensor/command buffer IOVA range | T4/T5 command attempt + debugfs `iommu/status` + dmesg SMMU fault + `/proc/iomem`; bank IRQ counts 597..601 |
| RV33 rpmsg/MDW | Exact handshake reply fields (`magic`, `version`, `dev_bmp`, `mem_bmp`, `stat_iova`/`stat_size` acceptance, `power_gain_time`); per-device `dev_num`/32-byte `meta` (MDLA cores); per-memory `start`/`size` (VLM start/size); NS channel names/addresses on this firmware build; IPI serial/checksum behavior | V0/V1 logs + `handshake.json` + debugfs `apusys/info` `mdw: rv_version dev_mask mem_mask` and `mdw stats` |
| MDLA cfg0/cfg1 | Whether DT has/has LK-fixup `boot-method`; whether `PreSecureBoot`/ATF/LK supplies MDLA microcode or zeroed cfg buffers fail; whether owner-staged `mdla_v3_5_cfg{0,1}.bin` are required/loaded (kernel loads them only for boot-method `array`/`bin`/`elf`, not default `PreSecureBoot`; `valid: yes` is set unconditionally at `mtk-mdla.c`, so use dmesg `loaded ...` lines); resulting MDLA fw version/commit/date; `mdla-tx/rx` INFO/FORCE_PWR_ON/IPI ack values | debugfs `mdla/info` when MDLA is enabled (`boot_method`, cfg pointers), dmesg `mdla`/`loaded mediatek/mdla_v3_5_cfg` lines, V3 stage result; stage cfg only if needed |
| MDLA command contract/ISA | Exact cmdbuf array contract accepted by RV33 MDW (is idx0 `mdla_run_cmd_sync` 0x48 or only `mdla_run_cmd` 0x1c? does firmware use `req.mva` or derive from cmdbuf VA? idx1 0x1C0 entry count vs buffer size); mapping of `mdw_rv_msg_cb.size`/`cmdbuf_start_idx`; whether a minimal zero-layer probe entry with `LAYER_END`/`SWCMD_FINISH_INT_EN`/`INT_SWCMD_DONE` completes or returns error/timeout; full v3.5 per-layer register/ISA fields (closed; GPL only documents offsets 0x0/0x4/0x8/0x70/0x154/0x15c); tensor IOVA/alignment rules; PMU/debug-info events; abort/preempt/WDT recovery | V3 `smoke.json` (ret/sc_rets/timeout, dmesg), then owner-compiled code via V4/chroot; capture firmware codebook strings if error; do not retry failing command in a loop |
| Memory/dma-buf | Whether kernel dma-buf `mmap` + `DMA_BUF_IOCTL_SYNC` works on `mdw_dmabuf_ops` without `begin/end_cpu_access` (likely returns 0 no-op; verify live); actual 32-bit DMA addresses; max 256 MiB/alignment; foreign dma-buf import and VLM/LOCAL remain unsupported (`EOPNOTSUPP`/`EINVAL`) | V2 `mem.json` + dmesg; future import work |
| Device nodes / PM | Actual `/dev/apusys` + `/dev/apuext` major/minor/mode/owner; debugfs mount at boot; runtime PM/suspend/resume behavior; WDT IRQ behavior/recovery (currently requires reboot); coredump/regdump absent | V0 output, `ls -l`, `/proc/misc`, suspend test, dmesg |
| Vendor chroot | `libapu_mdw.so` getVersion fallback path (`0xc0284100` ENOTTY → `0xc0284120`), absence of Android `debug.apusys.*` properties, `libneuron_adapter_mgvi.so` binder/HIDL dependency behavior with no services, `libneuronusdk_adapter.mtk.so` real-aarch64 constructor vs qemu loop, AOT model version pairing with stock 8.2.31 runtime | First live chroot `npu-probe` and `neuron-run` tests (see `runtime/README.md` model path and `tests/model-matrix.json` command templates) |
| Kernel fixes | K1/K2/K3 fixed in the kernel split stack; need hardware confirmation that V3/V4 CMD passes; note `alloc.align` > `PAGE_SIZE` is validated but not separately enforced beyond coherent-DMA page alignment; foreign dma-buf/VLM/LOCAL still unsupported | Re-run `check-kernel-abi.sh --require-kernel-fixes` + V3 after kernel link/packaging/boot |

## 7. Confidence and open items

- **High confidence [V]**: userspace/kernel UAPI layouts (71 fields/ioctl
  words identical when `KERNEL_SRC` is supplied), wire/v4/MDLA builders
  (120 checks incl byte-exact offsets), fixed logical-vs-alloc size ABI
  (tests detect fixed vs pre-fix tree), mock/client protocol path with
  aligned userspace, firmware segment parser/cfg loader on stock image
  SHA-256, repo-out guards, validation script marker logic/fake-root tests.
- **Medium confidence [V/C]**: GPL-derived MDLA contract and
  `mdla_run_cmd_sync` layout (GPL headers, not yet exercised by MT6878 v3.5
  firmware); handcrafted 0x1C0 probe entry is only a command-path probe and
  its completion/error behavior on this firmware is unknown; `cfg0/cfg1`
  staging matches stock seg2/seg3 sizes/hashes but boot-method behavior is
  unverified on hardware.
- **Unknown [U]**: everything in §6 — LK/ATF/APUMMU/SMMU handoff, RV33
  handshake values/channels, MDLA microcode handoff and closed v3.5 command
  ISA, suspend/WDT recovery, vendor chroot runtime behavior, and first live
  performance/power. The 2026-12-19 offline audit performed no hardware
  validation and claims no hardware result; the 2026-12-29 on-phone results
  at the top are owner-reported claims (no committed logs/models) and are not
  re-verified by this tree.
- **Immediate next actions for coordinator**: (1) keep the companion kernel
  stack built/linked and confirm `check-kernel-abi.sh --require-kernel-fixes`
  with `KERNEL_SRC`; (2) run §4 V0 on first Omarchy boot and capture §5 outputs
  before V1–V3; (3) stage owner-local firmware files only if MDLA is enabled
  and `mdla/info` shows cfg missing; (4) use V4/chroot for real numerical
  inference once V3 command path completes.
