<!-- SPDX-License-Identifier: MIT -->
# oulu MT6878 APU/MDLA — runtime bring-up readiness package

Status: 2026-12-19, **offline only** (no phone, USB, adb, fastboot, flash,
reboot, kernel build or hardware register touched). Scope: audit + completion
of `device/oulu/npu/{runtime,user-tools,firmware-tools}` against the
`omamobile-oulu-apu2` kernel driver ABI and `FIRMWARE-RE.md`/`USERSPACE-RE.md`,
plus an opt-in on-device validation script. No vendor blob is committed; no
serial/IMEI/MEID is recorded here. No `Signed-off-by:`. No kernel file was
modified by this task.

Labels: **[V]** verified offline in source/artifact/compile/test this session,
**[C]** claimed by an existing report (not re-proved here), **[U]** needs
hardware/firmware.

## 0. Bottom line

1. **The blocking kernel ABI bug found during the first audit is fixed in the
   integrated branch.** `wt-oulu-int3` commit `c5bf48d9e` ("soc: mediatek: apu:
   fix MDW logical vs page-aligned buffer sizes") keeps the requested logical
   size in `mem->size` (vendor `mdw_mem` semantics) and adds
   `mem->alloc_size` for the `PAGE_ALIGN(size)` coherent DMA/dma-buf backing,
   so `mdw_cmd_ctx_alloc()`'s strict `mem->size == cb->size` and
   `exec_mem->size == 0x20 + 0x2c * num_subcmds` checks now work. Userspace
   was aligned to request/pass logical sizes (while MAP also accepts the
   aligned size for compatibility). Older `wt-oulu-apu2` still has the
   original bug where every `APU_MDW_IOCTL_CMD` RUN returned `-EINVAL`; see
   §1.1 for the fix, commit hash, compile evidence and remaining ABI notes.
2. **Userspace bugs found and fixed**: `--json` was documented but rejected by
   the CLI parser; CMD submitted only one MDLA cmdbuf while the GPL MDLA
   handler requires `MIN_CMDBUF_NUM=2` (`CMD_INFO_IDX=0` =
   `mdla_run_cmd_sync`, `CMD_CODEBUF_IDX=1` = 0x1C0 command entries); the mock
   disagreed with the kernel on `FREE`/`FLUSH`/`INVALIDATE`, page alignment
   and `HIGHADDR`; and firmware failures (`reply.ret != 0`) leave `exec_infos`
   zeroed, so the client now queries the `sync_file` fence status instead of
   trusting `exec_info.ret`.
3. **Missing pieces added**: clean-room `mdw_proto.{h,c}` (72-byte
   `mdw_ipi_msg` handshake/APU_CMD/PARAM builders, v4 command-buffer builder
   matching `mdw_rv_cmd_v4.c` byte-for-byte, MDLA 0x1C0 entry + 0x48
   `mdla_run_cmd_sync` builders), `mdw-proto-tool`, `firmware-tools/
   load_apusys_segments.py` (segment validation + owner-local `cfg0`/`cfg1`
   staging loader + synthetic selftest), `apu-mdw-client smoke` (RV33/MDW
   handshake + mem + 2-cmdbuf MDLA probe), `runtime/tests/on-device-validate.sh`
   (read-only default, explicit opt-in flags, `[PASS]/[FAIL]/[SKIP]` markers),
   `runtime/build.sh`, `runtime/tests/check-kernel-abi.sh`, `test-validate-script.sh`
   and `test-all.sh`.
4. **All offline builds/tests pass** with gcc 16.2, clang 23.1, NDK r28
   aarch64 clang, and Python 3.14: 118 proto checks, 36 client selftests, 16
   firmware-loader selftest checks, 71 kernel/UAPI parity fields, fake-root
   validation script tests, and the full `test-all.sh` suite exit 0.
5. **What is still unknown on hardware** is listed in §6: LK mblock/firmware
   presence, ATF SMC behavior, APUMMU/4-bank SMMU1 acceptance of direct 32-bit
   DMA addresses, RV33 handshake values/channel names, MDLA cfg0/cfg1 boot
   method, and the closed MDLA v3.5 command ISA. A handcrafted command entry
   is a **command-path probe**, not a numerically verified inference; real
   inference should use an owner-compiled buffer via the bionic chroot.

## 1. Audit: runtime/user-tools/firmware-tools vs kernel ABI and firmware RE

Kernel evidence (fixed integrated branch): worktree
`${KERNEL_SRC:-/path/to/linux-omamobile}`, branch
`omamobile-oulu-int3`, fix commit `c5bf48d9e` on top of tip `76a69f9a0`
(apu2/camera2/modem2/fp2 merges); files
`drivers/soc/mediatek/apu/mtk-apu-mdw.c` (SHA-256
`5c8b99fca83cba7836a0135561d7b3ef052c003869e84eb7da4bee841e32fff1` after fix;
before fix it was identical to apu2
`8bf7d4efd1df0dc1cbdc6d6de41482c06613e2874be042725e34eaac481c6da5`) and
`include/uapi/linux/mtk_apu.h` (SHA-256
`0a353c2dc80e7734f055fcdcd8fd174ec6fd52adf62285c2432de6986d820848`,
unchanged). Original defect reference: `wt-oulu-apu2` branch tip `d3a033715`.
Firmware evidence: stock `apusys.img` SHA-256
`a403ca3823e8e03cac0a018489703cd4994a2941a182cfda5d37a555ba0b2762` (analysed
read-only at `/tmp/opencode/npu-fw/apusys.img`, not copied into the repo).

### 1.1 Kernel ABI defect K1/K2/K3 — **fixed in `wt-oulu-int3` `c5bf48d9e`** [V]

**Original defect (found in first audit, still present in `wt-oulu-apu2`):**
`mdw_mem_alloc_ioctl()` did `size = PAGE_ALIGN(size); mem->size = size;`, while
`mdw_cmd_ctx_alloc()` required the exact logical sizes:

| # | Original problem | Original impact | Resolution in `c5bf48d9e` |
|---|---|---|---|
| K1 | `alloc` overwrote `mem->size` with `PAGE_ALIGN(size)`; `ctx->exec_mem->size != ctx->exec_size` (exact `0x20 + 0x2c*nsc`, 76..2840 B) could never match | Every `CMD RUN/RUN_STALE/ENQ` failed `-EINVAL` before firmware | `mem->size` now stays the user-requested logical size; new `mem->alloc_size = PAGE_ALIGN(size)` is used only for the coherent DMA/dma-buf backing; equality check stays strict against logical size (vendor semantics) |
| K2 | CMD cmdbuf check `mem->size != cb->size` compared against a page-rounded allocation | cmdbuf size had to be page-aligned, unlike vendor `mdw_mem` where `m->size` is requested | Same logical-size split; userspace client now requests/passes logical cmdbuf size (e.g. 448-byte 0x1C0 code, 0x48 info), equality check unchanged |
| K3 | MAP check `size && size != mem->size` rejected non-page-aligned `map.size` | MAP required page-aligned size | MAP now accepts `0`, logical `mem->size`, or page-aligned `mem->alloc_size`; userspace passes logical size |

**Fix details (`drivers/soc/mediatek/apu/mtk-apu-mdw.c`, 29 insertions /
16 deletions, only file changed):**
- `struct mtk_apu_mdw_mem` gains `size_t alloc_size;` with comments
  `size` = user-requested logical size, `alloc_size` = `PAGE_ALIGN(size)`.
- `mdw_mem_alloc_ioctl()` validates requested `size` as before
  (`1..256 MiB`, supported types `MAIN/SYSTEM/SYSTEM_ISP/SYSTEM_APU`, align
  validation) and sets `mem->size = size`, `mem->alloc_size = PAGE_ALIGN(size)`;
  `dma_alloc_coherent()`, zeroing, `dma_buf_export()` size, `sg_dma_len()`,
  `dma_mmap_coherent()`, both `dma_free_coherent()` paths (release and remove)
  and the alloc error path use `alloc_size`.
- `mdw_mem_map_ioctl()` accepts `size == 0 || size == mem->size ||
  size == mem->alloc_size` (keeps old callers that passed the page-aligned
  dma-buf size working while matching vendor logical-size callers);
  `FLUSH/INVALIDATE` bounds validate against `mem->alloc_size` (preserves the
  previously accepted page-range behavior).
- `mdw_cmd_ctx_alloc()` keeps the strict checks
  `mem->size != cb->size` and `exec_mem->size != ctx->exec_size`, now against
  logical sizes; comments document the split. `mtk_apu_mdw_run_single()`
  stack fake memories initialize `alloc_size` too (single-subcmd forwarding
  path unchanged).
- No UAPI header change; no serial/IMEI; no `Signed-off-by:`; no push.

**Userspace alignment (avoid regressions):** the clean-room
`apu-mdw-client` now requests logical sizes for ALLOC (`exec_size` 76,
`info` 0x48, code 0x1C0/owner file size, cmdbuf files) while still mmap-ing
the page-aligned dma-buf length; MAP and `mdw_subcmd_cmdbuf.size` use the
logical sizes; `mock_mem` models the fixed kernel (`size` + `alloc_size`;
MAP accepts either; CMD checks logical equality), and a regression test
covers an unaligned `size=100` request backed by `PAGE_ALIGN=4096`. The
`check-kernel-abi.sh` audit now reports fixed ABI on `wt-oulu-int3` and still
reports old K1/K2/K3 when pointed at `wt-oulu-apu2` (`--require-kernel-fixes`
fails on the old branch).

**Compile evidence (offline, no phone/USB; clang 22.0.2 pinned r596125):**
- Exact savedcmd compile of the changed file (`-Wall -Wextra` kernel flags):
  **PASS**, 0 warnings/0 errors; object ELF aarch64 relocatable
  `/tmp/opencode/apu-int3-fix/mtk-apu-mdw.o` (291,680 B).
- Project build in container `omamobile-build:24.04`, targeted incremental
  make `make ARCH=arm64 LLVM=1 O=out-oulu-int3 -j3
  drivers/soc/mediatek/apu/mtk-apu-mdw.o`: **PASS**, 0 warnings/0 errors
  (log `/tmp/opencode/apu-int3-fix/make-target-container.log`); then
  `drivers/soc/mediatek/apu/built-in.a`: **PASS** (all 9 APU objects compiled,
  archive updated; log `make-builtin-container.log`). Kernel release string
  regenerated clean: `7.3.0-rc6-omamobile-push1-gc5bf48d9ed50`.
- `ld.lld -r` of new `mtk-apu-mdw.o` + the other 8 `out-oulu-int3` APU
  objects: **PASS**; only expected undefined `mtk_apu_rpmsg_start/stop`
  (provided by `drivers/rpmsg/mtk_apu_rpmsg.c`).
- `git diff --check`: **PASS**; `scripts/checkpatch.pl --no-tree -` on the
  diff: **PASS** `total: 0 errors, 0 warnings, 152 lines checked`.
- Host RAM check before compile: 31 GiB total, ~19-20 GiB available (above the
  8 GiB threshold); load average was high, so only the targeted object/archive
  build was run, **no full `Image.gz`/module relink** by this task. A
  full/incremental kernel link is still needed before packaging/boot.
- Note: the first host-side `make` attempt lacked `bc` in the host PATH and
  failed during `prepare` before compiling the object; it briefly regenerated
  `kernel.release`/`compile.h` in `out-oulu-int3`; the subsequent clean
  container targeted make regenerated them at commit `c5bf48d9e`
  (`-gc5bf48d9ed50`, no `-dirty`). No source change from that failed attempt.

**Remaining ABI/safety notes:** `alloc.align` is validated (`power-of-two`,
`<= 1 MiB`, min `PAGE_SIZE`) but allocation alignment beyond the coherent DMA
page granularity is not separately enforced (existing limitation, unchanged);
foreign dma-buf import, VLM/LOCAL allocation (`EOPNOTSUPP`) and APUMMU/4-bank
SMMU1 mapping remain unsupported as documented in §6. `MDW_MEM_IOCTL_FREE`
returns 0, `FLUSH/INVALIDATE` return 0 after bounds check against
`alloc_size`, and `HIGHADDR` parity is enforced in MAP. Userspace must pass
logical sizes for CMD cmdbuf/exec-info descriptors (vendor behavior); callers
passing page-aligned sizes to `mdw_subcmd_cmdbuf.size` will still get
`-EINVAL` as in vendor GPL `mdw_cmd.c`. The fix is compile-verified offline
only; T5 hardware behavior remains unknown.

### 1.2 Other audit findings fixed in userspace [V]

- `apu-mdw-client`: `--json` parse (documented in README/runbook) was missing
  and returned exit 2; fixed.
- `apu-mdw-client`: `cmd` only created one cmdbuf; GPL `mdla_util.h`
  `MIN_CMDBUF_NUM=2`, `CMD_INFO_IDX=0`, `CMD_CODEBUF_IDX=1`, and
  `mdla_driver.c:63,105` rejects `<2`; added `smoke` with 2 cmdbufs
  (0x48-byte `mdla_run_cmd_sync` + 0x1C0-byte code entry) and made live
  MDLA `cmd` reject `<2` cmdbufs. `cmd --cmdbuf` is now repeatable (max 8).
- Fence error visibility: `mdw_cmd_ioctl()` returns 0 and delivers firmware
  errors through the dma-fence; `mdw_exec_cmd()` skips copying exec infos on
  early failure, leaving user exec_infos zeroed. Client now queries
  `SYNC_IOC_FILE_INFO` (`0xc0383e04`, `sync_file_info.status`) after poll;
  nonzero status is a failure even if `exec_info.ret == 0`.
- Mock backend aligned with the fixed `wt-oulu-int3` ABI: logical `size` +
  `PAGE_ALIGN` `alloc_size`, type/limit checks (`MAIN/SYSTEM/SYSTEM_ISP/
  SYSTEM_APU`, ≤256 MiB, align power-of-two ≤1 MiB), `HIGHADDR` parity,
  MAP accepts logical or aligned size, FLUSH/INVALIDATE bounds against
  `alloc_size`, FREE=0, UNMAP, CMD validation (priority, subcmd/cb limits,
  logical cb size, exact logical exec size, adj/link rules).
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
  `apusys.img`, refusing output inside the repo; never committed.
- Kernel audit note: `mtk-mdla.c:796` sets `mdla->cfg_valid = true`
  unconditionally after allocation, so debugfs `mdla/info` `valid: yes` does
  **not** prove microcode was staged/populated (PreSecureBoot leaves buffers
  zeroed); use boot_method + dmesg `loaded mediatek/mdla_v3_5_cfg*.bin` lines
  and the smoke command result instead. Kernel `mtk_mdla_load_cfg()` loads
  owner files only for `boot-method` `array`/`bin`/`elf`, not default
  `PreSecureBoot`; stock DT has no `boot-method`.

### 1.3 Kernel/UAPI parity and existing artifact audit [V]

- `runtime/tests/check-kernel-abi.sh` compared 71 field offsets/sizes/ioctl
  words between `user-tools/apu-mdw-abi.h` and kernel `mtk_apu.h`: **identical**
  (handshake `0xc0284120`, mem `0xc0304121`, cmd v4 `0xc0984122`, util
  `0xc0204123`, ext HS `0xc0204501`, ext CMD `0xc0204502`, all union sizes).
- Existing `firmware-tools` re-run against the stock image (read-only):
  `parse_apusys.py` 7 segments / chain end `0x1207c0` exact; `parse_cebin.py`
  3 `RCX_MDLA` records (sizes 0x210/0x260/0x1b0 at `0x190a4400/0x190a4610/
  0x190a4870`); `parse_rpmsg_table.py` 23 entries at body `0x124e0`;
  `parse_codebook.py` 257 tables/66 non-empty modules.
- Existing `RUNTIME-POC.md`, `KERNEL-DRIVER.md`, `FIRMWARE-RE.md`,
  `USERSPACE-RE.md`, bionic chroot scripts and `npu-bench.py` were read and
  cross-checked; no contradiction with the updated client other than the
  older `USERSPACE-RE.md` MEM error table noted in §1.1.

## 2. Files added/modified

Modified:
- `user-tools/apu-mdw-abi.h` — added kernel limit/F_MDW aliases, MDLA v2.0
  `mdla_run_cmd_sync`/entry constants, extra `_Static_assert` offset checks.
- `user-tools/README.md` — documents ABI/static-assert verification.
- `firmware-tools/README.md` — loader usage, staging rules, real-image hashes.
- `runtime/README.md` — full offline/on-device runbook and stage table.
- `runtime/native/apu-mdw-client.c` — OPS/JSON fixes, ext-hs, probe nr0,
  page-align/mock fixes, sync_file fence status, repeatable `--cmdbuf`,
  `smoke`, `--code/--count`.
- `runtime/native/Makefile` — builds client + proto test + proto tool.
- `runtime/native/test-apu-mdw.sh` — expanded unit/mock/NDK tests including
  unaligned logical-size regression.
- `runtime/README.md` — fixed-ABI note and client logical-size guidance.
- `runtime/tests/check-kernel-abi.sh` — fixed vs old page-align ABI detection.
- `runtime/native/apu-mdw-client.c` (follow-up) — ALLOC/MAP/cmdbuf descriptors
  switched to logical sizes while mmap uses page-aligned length; mock matches
  fixed kernel (`size` + `alloc_size`).
- Kernel worktree `/path/to/linux-omamobile/
  wt-oulu-int3` (branch `omamobile-oulu-int3`): commit `c5bf48d9e`
  `drivers/soc/mediatek/apu/mtk-apu-mdw.c` — logical `mem->size` +
  `mem->alloc_size` page-aligned backing split (see §1.1).

Added:
- `runtime/native/mdw_proto.h`, `runtime/native/mdw_proto.c` — wire/v4/MDLA
  builders.
- `runtime/native/mdw-proto-tool.c` — CLI emit tool (`ipi-basic`, `ipi-cmd`,
  `v4`, `mdla-entry`).
- `runtime/native/test-mdw-proto.c` — 118-check unit test.
- `firmware-tools/load_apusys_segments.py` — validator + owner-local cfg
  loader + `--selftest` (16 checks).
- `runtime/tests/on-device-validate.sh` — opt-in on-device validation script.
- `runtime/tests/check-kernel-abi.sh` — ABI parity + K1/K2/K3 defect audit.
- `runtime/tests/test-validate-script.sh` — fake-root offline tests.
- `runtime/tests/test-all.sh` — offline regression driver.
- `runtime/build.sh` — offline build entrypoint.
- `BRINGUP-READY.md` — this report.

Not modified: kernel worktree `wt-oulu-apu2` (kept as the original-defect
reference), `firmware/` zips, any vendor blob; no file >1 MiB added under
`device/oulu/npu` by this task; no serials, IMEI/MEID or `Signed-off-by:`.
No push was performed.

## 3. Offline tests and evidence

Environment: gcc 16.2.1, clang 23.1.7, Android NDK r28
(`aarch64-linux-android34-clang`), Python 3.14.10, GNU make 4.4.1; no
`musl-gcc` installed. Outputs under `/tmp/opencode/npu-bringup/build` (outside
repo). Full log: `/tmp/opencode/npu-bringup/test-all.log` (not committed).

| # | Check | Command | Result |
|---|---|---|---|
| 1 | Full offline suite | `OUT=/tmp/opencode/npu-bringup/build device/oulu/npu/runtime/tests/test-all.sh` | **PASS**, exit 0, `ALL OFFLINE TESTS PASSED` |
| 2 | Offline build | `device/oulu/npu/runtime/build.sh` | **PASS** — gcc/clang x86_64 client+proto+tools; NDK aarch64 `npu-probe`, client object, proto object; loader selftest |
| 3 | ABI parity/audit | `runtime/tests/check-kernel-abi.sh` (defaults to `wt-oulu-int3`) | **PASS** — 71 fields identical; fixed ABI detected (`alloc_size=PAGE_ALIGN` line 527, `mem->alloc_size` line 535, MAP line 610; logical exec/cmd checks lines 1138/1124); `--require-kernel-fixes` passes on int3 and fails on old `wt-oulu-apu2` |
| 4 | Proto unit tests | `test-mdw-proto` | **PASS** 118/118 checks: wire offsets, 72-byte IPI, v4 layouts `0x138`/`0x1f8`, byte-level header/sc/cb/ammu/links, all validation rejects, MDLA info/entry |
| 5 | Proto tool | `mdw-proto-tool` | **PASS** — `ipi-basic` 72 B (id=2 at byte 8), `v4` 4096 B page buffer (layout total 0x148 for 2 cmdbufs), `mdla-entry` 448 B (`LAYER_END` bit set) |
| 6 | Client selftest | `apu-mdw-client selftest` | **PASS** 36/36 checks |
| 7 | Native mock tests | `runtime/native/test-apu-mdw.sh` | **PASS** — handshake/ext-hs/mem/cmd/smoke mock; unaligned logical `size=100` / `alloc_size=4096` regression; VLM `EOPNOTSUPP`, HIGHADDR `EINVAL`, live MDLA `<2` cmdbufs rejected, 2-cmdbuf cmd & smoke (logical sizes), owner `--code` smoke, absent `/dev/apusys` ENOENT |
| 8 | Firmware loader selftest | `firmware-tools/load_apusys_segments.py --selftest` | **PASS** 16 checks (valid + 6 malformed cases + repo-out guard) |
| 9 | Firmware loader real image | `load_apusys_segments.py /tmp/opencode/npu-fw/apusys.img --check` and `--out /tmp/opencode/npu-bringup/fw-out` | **PASS** — file SHA matches; chain end 1,181,632; id0/1/2/3/4/9/10 hashes prefix match FIRMWARE-RE; cfg0 1024 B SHA `85a75293…f378c`, cfg1 65,280 B SHA `2ffdd616…bcc74c`; repo `--out` refused exit 1 |
| 10 | Validation script | `tests/test-validate-script.sh` and `on-device-validate.sh --mock --handshake --mem --smoke` | **PASS** — fake-root 17 PASS/1 SKIP; mock stages all PASS; non-oulu FAIL + live refusal; `--strict` SKIP→FAIL; `--plan` works |
| 11 | Bench/matrix | `npu-bench.py selftest`, `npu-bench.py list`, `test-matrix.sh list`, `preflight` | **PASS** — 3 selftest cases; 6 matrix tests; preflight JSON on host (not oulu, expected `ok:false`) |
| 12 | Existing firmware tools | `parse_apusys.py --no-extract`, `parse_cebin.py`, `parse_rpmsg_table.py`, `parse_codebook.py` on stock image | **PASS** — see §1.3 |
| 13 | Kernel fix compile | pinned clang savedcmd object compile; container `make ARCH=arm64 LLVM=1 O=out-oulu-int3 -j3 drivers/soc/mediatek/apu/mtk-apu-mdw.o` + `built-in.a`; `ld.lld -r`; `git diff --check`; checkpatch | **PASS** — 0 warnings/errors, archive updated, link only expected `mtk_apu_rpmsg_start/stop`, checkpatch 0/0/152 lines; kernel.release `7.3.0-rc6-omamobile-push1-gc5bf48d9ed50`; commit `c5bf48d9e` in `wt-oulu-int3` |

Key evidence commands (reproducible):

```sh
OUT=/tmp/opencode/npu-bringup/build device/oulu/npu/runtime/tests/test-all.sh
python3 device/oulu/npu/firmware-tools/load_apusys_segments.py --selftest
python3 device/oulu/npu/firmware-tools/load_apusys_segments.py /path/to/apusys.img --check
KERNEL_SRC=${KERNEL_SRC:-/path/to/linux-omamobile} \
  device/oulu/npu/runtime/tests/check-kernel-abi.sh --require-kernel-fixes
```

## 4. On-device validation runbook

Script: `device/oulu/npu/runtime/tests/on-device-validate.sh`. Runs on the
Omarchy device itself; no adb/fastboot/USB. **Default is read-only**; only the
explicit flags below open `/dev/apusys`/`/dev/apuext` or allocate memory.
Identity is checked from `/proc/device-tree/compatible` (`motorola,oulu` or
`mediatek,MT6878`); live stages are refused otherwise.

```sh
# build client on device (or copy matching aarch64 build)
gcc -O2 -std=c11 -Wall -Wextra -Werror \
  -I device/oulu/npu/user-tools -I device/oulu/npu/runtime/native \
  -o apu-mdw-client device/oulu/npu/runtime/native/apu-mdw-client.c \
     device/oulu/npu/runtime/native/mdw_proto.c
export NPU_CLIENT=$PWD/apu-mdw-client

# V0 read-only (default)
device/oulu/npu/runtime/tests/on-device-validate.sh --log-dir /tmp/oulu-npu-logs

# V1/V2/V3 opt-in (stream dmesg first; one process on device; human approval)
device/oulu/npu/runtime/tests/on-device-validate.sh \
  --handshake --mem --smoke --log-dir /tmp/oulu-npu-logs

# V4 owner-compiled code buffer (2-cmdbuf contract: info generated at runtime)
device/oulu/npu/runtime/tests/on-device-validate.sh \
  --smoke --code /path/to/owner_compiled_code.bin --log-dir /tmp/oulu-npu-logs
```

| Stage | Flag | Checks / action | Expected marker | Stop condition |
|---|---|---|---|---|
| V0 | *(none)* | compatible identity; `/dev/apusys` + `/dev/apuext`; `/dev/mdlactl` info; `/sys/bus/rpmsg/devices` names `apu-mdw-rpmsg`, `mdla-tx-rpmsg`, `mdla-rx-rpmsg`; DT mblock nodes `mediatek,apu_apusys-rv_secure` / `_aee-coredump`; debugfs `/sys/kernel/debug/apusys/{info,firmware}`, `/sys/kernel/debug/mdla/info`; thermal `apu`; optional staged firmware image validation | `[PASS] ...`, `RESULT: PASS` | missing node/channel/handshake/version mismatch; `[FAIL]` → stop |
| V1 | `--handshake` | `/dev/apusys` `0xc0284120` BASIC/DEV/MEM + UTIL; nr0 probe ENOTTY; `/dev/apuext` `0xc0204501` returns 4 | `handshake content: version>=4, MDLA bit2, nr0 probe ENOTTY`; `/dev/apuext HS ioctl: version 4` | ENOTTY/EINVAL/EFAULT/ENOENT, version<4, no MDLA bit |
| V2 | `--mem` | 4 KiB MAIN ALLOC → mmap → MAP(32-bit) → DMA_BUF_IOCTL_SYNC → pattern → UNMAP | `MDW memory: ALLOC/mmap/MAP(32-bit)/pattern/UNMAP` | alloc/map error, non-32-bit VA, pattern mismatch |
| V3 | `--smoke` | BASIC/DEV/MEM, MDLA bit/cores, DMA-buf, CMD RUN with 1 MDLA subcmd + 2 cmdbufs (idx0 `mdla_run_cmd_sync`, idx1 generated 0x1C0 probe entry), kernel v4 builder/fence/exec_info | `MDLA/RV33 smoke: ...` plus `[PASS] smoke stage *` | any failed stage; fence timeout/error; WDT/SError/IOMMU fault → stop, capture logs |
| V4 | `--smoke --code FILE` | same as V3 with owner-compiled code buffer copied to cmdbuf[1] (count = ceil(size/0x1C0) or `--count`); compare output to CPU with `tests/npu-bench.py compare` | smoke `ok:true`, JSON `code_source: owner-file`; benchmark comparison within tolerance | wrong output, SMMU/WDT/timeout → stop |

Safety/rollback: script never writes partitions/firmware/RPMB/NV, never
`modprobe`/`rmmod`, never touches preloader/vbmeta; only opens the two device
nodes in opt-in stages. Rollback = `omamobile-npu-stack stop` if chroot was
started, disable overlay/enable file, reboot. **Kernel K1/K2/K3 fix is
included in `wt-oulu-int3` commit `c5bf48d9e`** (§1.1), with userspace aligned
to logical sizes; on the older `wt-oulu-apu2` branch V3/V4 CMD still returns
`-EINVAL`. The default 0x1C0 probe entry exercises the command path only; it
is not verified numerical inference (MDLA v3.5 ISA closed). No vendor blobs
are committed or required by the script (owner `--code` stays outside the
repo).

## 5. First-boot capture checklist (what to record)

Run on the device after Omarchy boots; store logs outside the repo (e.g.
`/tmp/oulu-npu-logs`), no serials/IMEI/tokens in shared docs:

1. Identity / DT: `tr '\0' ' ' < /proc/device-tree/compatible`; find APU DT
   nodes (`apusys-rv@190e1000`, `apu-mdw-rpmsg`, `mdla-tx-rx-rpmsg`,
   `mediatek,mdla-rv`, `/mtk-apu-mem-code`, `/mtk-apu-mem-data`,
   `/apusys-apummu`, `/apu_iommu0` + bank nodes); dump mblock node `reg` pairs
   and `/proc/iomem` reserved ranges (`apu_apusys-rv*`).
2. Kernel driver log: `dmesg | grep -iE 'apusys|mdw|mdla|aputop|rpmsg|WDT|SError|IOMMU|SMMU|fault|mblock'`;
   capture full dmesg from early boot if possible (preserve prior boot log).
3. Debugfs: `cat /sys/kernel/debug/apusys/{info,firmware,mem,state}` (state is
   0600 root), `cat /sys/kernel/debug/mdla/info`,
   `/sys/kernel/debug/mdla/timeout_ms`, `/sys/kernel/debug/aputop/status`,
   `/sys/kernel/debug/iommu/status` if present.
4. Devices/sysfs: `ls -l /dev/apusys /dev/apuext /dev/mdlactl`,
   `cat /proc/misc`; list `/sys/bus/rpmsg/devices/*/name` and basenames; check
   `/sys/class/thermal/thermal_zone*/type` (`apu` temp),
   `/sys/devices/platform/*apu*/power/runtime_active_time` and
   `runtime_status`.
5. Interrupts: `/proc/interrupts` lines for RV WDT 566, mbox0 586, mbox1 587,
   CE 596, IOMMU 597..601 before/after each stage; note counts.
6. Firmware: `/lib/firmware/mediatek/apusys.img` presence/validation via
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

## 6. Exact remaining unknown hardware parameters

| Area | Unknown parameter(s) | How first boot resolves it |
|---|---|---|
| LK preload / mblocks | Whether LK fixup adds `mediatek,apu_apusys-rv_secure` and `_aee-coredump` nodes; their `reg` start/size; disjointness from System RAM; whether slot B boot loads `apusys.img` from `apusys_a` or `apusys_b`; firmware banner/version from `APU_IPI_INIT` | DT nodes + `/proc/iomem` + LK/UART log + debugfs `apusys/info` `mblocks`/`firmware_version` |
| ATF SMC / power | Whether stock ATF implements `MTK_SIP_APUSYS_CONTROL` `0x8200051e` ops 7 (DEVAPC), 9 (RESET_MP), 10 (SETUP_BOOT), 11 (START_MP), 12 (STOP_MP), 13/16 (WDT/CG), 30 (SETUP_APUMMU); `0x82000049` / `0x82000806`; PWR_RCX status/ACK bit values; APU top clock/PLL/OPP rates and PMIC supplies; thermal limit | T2 `apu_ctl power on/off`, debugfs `aputop/status`, dmesg SMC return codes, clock tree/thermal reads |
| APUMMU / 4-bank SMMU1 | Whether mainline 1-bank `mtk_iommu` aperture or full 4-bank vendor SMMU is active/needed; whether RV33 firmware accepts direct 32-bit physical DMA addresses with zeroed `mdw_rv_msg_ammu_v4` table (`table_size=0`) or faults; actual APUMMU table/VSID format if needed; MDLA tensor/command buffer IOVA range | T4/T5 command attempt + debugfs `iommu/status` + dmesg SMMU fault + `/proc/iomem`; bank IRQ counts 597..601 |
| RV33 rpmsg/MDW | Exact handshake reply fields (`magic`, `version`, `dev_bmp`, `mem_bmp`, `stat_iova`/`stat_size` acceptance, `power_gain_time`); per-device `dev_num`/32-byte `meta` (MDLA cores); per-memory `start`/`size` (VLM start/size); NS channel names/addresses on this firmware build; IPI serial/checksum behavior | V0/V1 logs + `handshake.json` + debugfs `apusys/info` `mdw: rv_version dev_mask mem_mask` and `mdw stats` |
| MDLA cfg0/cfg1 | Whether DT has/has LK-fixup `boot-method`; whether `PreSecureBoot`/ATF/LK supplies MDLA microcode or zeroed cfg buffers fail; whether owner-staged `mdla_v3_5_cfg{0,1}.bin` are required/loaded (kernel code loads them only for boot-method `array`/`bin`/`elf`, not default `PreSecureBoot`; `valid: yes` is set unconditionally at `mtk-mdla.c:796`, so use dmesg `loaded ...` lines); resulting MDLA fw version/commit/date; `mdla-tx/rx` INFO/FORCE_PWR_ON/IPI ack values | debugfs `mdla/info` (`boot_method`, cfg pointers), dmesg `mdla`/`loaded mediatek/mdla_v3_5_cfg` lines, V3 stage result; stage cfg only if needed |
| MDLA command contract/ISA | Exact cmdbuf array contract accepted by RV33 MDW (is idx0 `mdla_run_cmd_sync` 0x48 or only `mdla_run_cmd` 0x1c? does firmware use `req.mva` or derive from cmdbuf VA? idx1 0x1C0 entry count vs buffer size); mapping of `mdw_rv_msg_cb.size`/`cmdbuf_start_idx`; whether a minimal zero-layer probe entry with `LAYER_END`/`SWCMD_FINISH_INT_EN`/`INT_SWCMD_DONE` completes or returns error/timeout; full v3.5 per-layer register/ISA fields (closed; GPL only documents offsets 0x0/0x4/0x8/0x70/0x154/0x15c); tensor IOVA/alignment rules; PMU/debug-info events; abort/preempt/WDT recovery | V3 `smoke.json` (ret/sc_rets/timeout, dmesg), then owner-compiled code via V4/chroot; capture firmware codebook strings if error; do not retry failing command in a loop |
| Memory/dma-buf | Whether kernel dma-buf `mmap` + `DMA_BUF_IOCTL_SYNC` works on `mdw_dmabuf_ops` without `begin/end_cpu_access` (likely returns 0 no-op; verify live); actual 32-bit DMA addresses; max 256 MiB/alignment; foreign dma-buf import and VLM/LOCAL remain unsupported (`EOPNOTSUPP`/`EINVAL`) | V2 `mem.json` + dmesg; future import work |
| Device nodes / PM | Actual `/dev/apusys` + `/dev/apuext` major/minor/mode/owner (misc defaults; udev rule may be needed); debugfs mount at boot; runtime PM/suspend/resume behavior; WDT IRQ behavior/recovery (currently requires reboot); coredump/regdump absent | V0 output, `ls -l`, `/proc/misc`, suspend test, dmesg |
| Vendor chroot | `libapu_mdw.so` getVersion fallback path (`0xc0284100` ENOTTY → `0xc0284120`), absence of Android `debug.apusys.*` properties, `libneuron_adapter_mgvi.so` binder/HIDL dependency behavior with no services, `libneuronusdk_adapter.mtk.so` real-aarch64 constructor vs qemu loop, AOT model version pairing with stock 8.2.31 runtime | First live chroot `npu-probe` and `neuron-run` tests (`RUNTIME-POC.md` §5 N2–N5) |
| Kernel fixes | K1/K2/K3 fixed in `wt-oulu-int3` `c5bf48d9e` (logical `mem->size` + `alloc_size` backing); need hardware confirmation that V3/V4 CMD now passes; note `alloc.align` > `PAGE_SIZE` is validated but not separately enforced beyond coherent-DMA page alignment; foreign dma-buf/VLM/LOCAL still unsupported | Re-run `check-kernel-abi.sh --require-kernel-fixes` + V3 after kernel link/packaging/boot |

## 7. Confidence and open items

- **High confidence [V]**: userspace/kernel UAPI layouts (71 fields/ioctl
  words identical), wire/v4/MDLA builders (118 checks incl byte-exact offsets),
  fixed-Kernel logical-vs-alloc size ABI (`c5bf48d9e`; object/archive compile
  PASS, link PASS, checkpatch clean; tests detect fixed vs old branch),
  mock/client protocol path with aligned userspace, firmware segment
  parser/cfg loader on stock image SHA-256, repo-out guards, validation script
  marker logic/fake-root tests.
- **Medium confidence [V/C]**: GPL-derived MDLA 2-cmdbuf contract and
  `mdla_run_cmd_sync` layout (GPL headers, not yet exercised by MT6878 v3.5
  firmware); handcrafted 0x1C0 probe entry is only a command-path probe and
  its completion/error behavior on this firmware is unknown; `cfg0/cfg1`
  staging matches stock seg2/seg3 sizes/hashes but boot-method behavior is
  unverified on hardware.
- **Unknown [U]**: everything in §6 — LK/ATF/APUMMU/SMMU handoff, RV33
  handshake values/channels, MDLA microcode handoff and closed v3.5 command
  ISA, suspend/WDT recovery, vendor chroot runtime behavior, and first live
  performance/power. No hardware validation was performed; no hardware result
  is claimed.
- **Immediate next actions for coordinator**: (1) relink/build `Image.gz`
  + modules for `wt-oulu-int3` (`c5bf48d9e`; this task compiled only APU
  objects/archive) and confirm `check-kernel-abi.sh --require-kernel-fixes`;
  (2) run §4 V0 on first Omarchy boot and capture §5 outputs before V1–V3;
  (3) stage owner-local firmware files only if `mdla/info` shows cfg missing;
  (4) use V4/chroot for real numerical inference once V3 command path
  completes.
