<!-- SPDX-License-Identifier: MIT -->
# Oulu (XT2519V / MT6878) APU/MDLA hardware bring-up stage

Status (2026-12-19): **complete offline preparation — no phone, USB, adb,
fastboot, libusb, BROM, flash, reboot or hardware register was touched.**
The new image set is ready to validate on rootfs/streaming-init after human
approval; nothing was flashed.

Work products:
- `out/oulu-diag-images/npu-stage/` — new DTB + `boot.img` + `init_boot.img` +
  `vendor_boot.img` + validation logs + static aarch64 tools (§2).
- `device/oulu/npu/tools/dts/mt6878-motorola-oulu-npu-stage.dts` — new DTS.
- `device/oulu/npu/tools/build-npu-stage.sh` — reproducible offline builder.
- `device/oulu/npu/runtime/tests/npu-stream-validate.sh` — POSIX/busybox
  safe opt-in validation for the streaming initramfs.
- `device/oulu/npu/runtime/tests/on-device-validate.sh` — updated for the
  int5 secure-default/ABI/debugfs reality and owner-rootfs validation.
- `device/oulu/npu/runtime/tests/npu-model-tiny.sh` — gated NPU-vs-CPU
  tiny-model path using the owner-local bionic chroot + LiteRT `run_model`.
- `device/oulu/npu/runtime/tests/test-stream-validate.sh` — fake-root tests.
- `device/oulu/npu/firmware-tools/load_apusys_segments.py` — now validates
  both the stock outer image and the derived inner `0x58901690` container
  staged at `/lib/firmware/updates/mediatek/apusys.img`.
- `device/oulu/npu/runtime/native/npu-file.c` — tiny static chroot helper
  (`ls`/`cat`/`mkdir`) for copying model outputs out of `/data`.

No vendor blob is committed; no serial/IMEI/MEID/token is recorded; no
`Signed-off-by:`; no push. Existing `out/oulu-diag-images/stage-*`,
`stage-int5/` and `out/oulu/` images were not modified or re-flashed.

Labels: **[V]** verified offline in source/artifact/compile this session,
**[C]** claimed by a prior report/input, **[U]** needs hardware.

---

## 0. Question and plan (written before starting)

Question: what is the minimal safe DTB/image variant that takes the oulu APU
and MDLA stack from offline builds to first hardware probe/validation, using
the live-proven stage-3b storage/UFS base and int5 kernel, without breaking
the P0 stock-LK contract or adding guessed memory carveouts?

Plan:
1. Audit `mt6878-oulu-apu.dtsi`, the stage-3b DTB/DTS, LK
   `app_load_apusys_rv` requirements, the ATF SMC surface, `mtk-apu-*` probe
   paths, `mtk_iommu` APU probe, mblock/firmware handoff and optional
   supplies.
2. Choose the minimal enable set, build a new DTB/image set under
   `out/oulu-diag-images/npu-stage/`, and validate 110 labels, fdtoverlay,
   dt-validate, headers and SHA256SUMS.
3. Prepare safe opt-in on-device validation scripts and the tiny-model
   NPU-vs-CPU path; verify owner rootfs firmware staging and built-in vs
   module/initramfs loading.
4. Record exact expected dmesg markers, one-shot/watchdog risks, rollback and
   the hardware capture list for the next RE iteration.

---

## 1. Audit and enablement decision

### 1.1 Inputs and baseline [V]

| Input | Evidence |
| --- | --- |
| Kernel source | `wt-oulu-int3` and `wt-oulu-int5` both at `5d85ce5a6` (int5 MTU3 fix) on `17630e78f` (P0 APU fixes) on `c5bf48d9e` (MDW logical-size ABI fix). `mt6878-oulu-apu.dtsi` SHA-256 `05d716f0…ccf3009` identical in both. |
| Kernel build | `out-oulu-int3` release `7.3.0-rc6-omamobile-push1-g5d85ce5a6544`; `Image.gz` 15,769,609 B sha256 `58ba90fb1469cd76f062521afdd0e017d549383e323632c2706cff9162cbd996`; `boot.img` 15,777,792 B sha256 `839b1f4449e790cad43c25dbe720748c45664416c75d8b2aecea936a1c6b16f4`; modules tarball 17,293,319 B sha256 `3ff69c4fa105dc17c41e94b96dce2452906d73e1fbff284e264dabf8a139786f` (1,827 `.ko`, no APU/MDLA/IOMMU `.ko`). |
| Built-in status | `out-oulu-int3/.config`: `CONFIG_MTK_APUSYS=y`, `CONFIG_RPMSG_MTK_APU=y`, `CONFIG_MTK_IOMMU=y`, `CONFIG_DMA_SHARED_BUFFER=y`, `CONFIG_SYNC_FILE=y`. `System.map` has `mtk_apusys_init`, `mtk_apu_top_probe`, `mtk_apu_probe`, `mtk_mdla_probe`, `mtk_iommu_probe`. No APU module is needed in initramfs/rootfs. |
| Streaming initramfs | `out/oulu-diag-images/lkfix-fbd-stream/diag-lkfix-fbd-stream/init_boot.img` 6,672,384 B sha256 `2b533625331750f58189b259f4b4cdc3f44623988a736ca052e5b044d82b294e`; 581 cpio entries (Alpine busybox + dropbear + streaming fbd), no modules and no firmware. Its `init` mounts proc/sys/devtmpfs/configfs/tmpfs `/run` but **does not mount debugfs**; the validation script mounts it when root. |
| Owner rootfs | `out/oulu/omamobile-rootfs-oulu-2026.12.19-oulu4-owner-aarch64.img.zst` sha256 `5e8c319ebc7f6fd857365ca65837baf70e968bc025afe98241bbe8e50d7c2a83`; `owner-verify.sh` passed on 2026-12-19 and verified `/usr/lib/firmware/updates/mediatek/apusys.img` sha256 `70da4887efc0adc5aa40c2f6c4dcbb2fcdcaaa2bfcff34ba17ec49b38dd37bb4` (1,181,632 B). On the usrmerge rootfs `/lib -> usr/lib`, so this is `/lib/firmware/updates/mediatek/apusys.img`. |
| Firmware overlay | `out/oulu-firmware-overlay/` derived inner container `usr/lib/firmware/updates/mediatek/apusys.img` sha256 `70da4887…dd37bb4`, 1,181,632 B, source stock outer image slice `[0x200, 0x1209c0)`; stock outer `apusys.img` sha256 `a403ca38…0b2762`, 1,185,936 B. `mdla_v3_5_cfg{0,1}.bin` are intentionally not staged. |
| Live-tested stage-3b baseline | `out/oulu-diag-images/stage-int5/stage-3b-storage-ufs/` boot `839b1f44…`, init `2b533625…`, vendor_boot `5abe0161af9093490931f16184b61abff91c3f33a2cfd506a98760fb1fb2e36b`, DTB `3c8b04d3058256e16fdc86d0d4c25e5c0ee41b79333853553a70a49006cd5dbf` (110,452 B padded; 110 labels). It has **no APU nodes** (only the P0 root `/apusys-rv@190e1000` stub, disabled), scpsys disabled, empty `/reserved-memory`. The live-tested artifact lacks `apwdt_en` (the source `stage-3b` DTS added `apwdt_en=<0>` later as a static reset-mitigation hypothesis). |
| APU fragment | `arch/arm64/boot/dts/mediatek/mt6878-oulu-apu.dtsi`: `apu_top` (13 reg/reg-names windows, optional supplies commented), `apu_iommu` (0x19010000/0x5000, IRQ 597, `#iommu-cells=1`), `apusys_rv` (8 regs, IRQs 566/586/587/596, 16 rpmsg children, `mediatek,apusys-power=<&apu_top>`, `apu-iommu0=<&apu_iommu>`, `mediatek,preload-firmware`, `auto-boot` commented, `iommus` commented), root `/mdla` (`mediatek,apu=<&apusys_rv>`, `core-num=1`, `version=0x68780305`, `dma-ranges` 4 GiB, `iommus` commented). All nodes default `disabled`. |
| LK firmware loader | `app_load_apusys_rv` (`0x5073dd8c`) tries `/apusys-rv@190e1000`, `/soc/apusys-rv@190e1000`, `/apusys_rv`, `/soc/apusys_rv` in order. A node with no `status` asserts; `status != "okay"` cleanly skips; `status = "okay"` loads `tinysys-apusys-RV33_A`, reads the seven `*-buf-sz` properties, allocates LK mblocks `apu_apusys-rv_secure` + `apu_apusys-rv_aee-coredump`, and calls ATF `MTK_SIP_BL_APUSYS_CONTROL` (`0xc200040c`) sub-ops 1 (reset), 5 (mbox), 2 (secure mem), 3 (AEE coredump), 8 (CE bin). No `compatible` check in the loader; confirmed by disassembly of `0x5073dd8c–0x5073e24c` (path loop, status string compare, property fetches via `apusys_rv_get_buf_sz`). |

### 1.2 Minimal safe enablement decision [V/C/U]

| Requirement | Decision in `npu-stage` | Rationale / evidence |
| --- | --- | --- |
| Mainline APU nodes | Enable `/soc/apu-top@1c000000`, `/soc/iommu@19010000`, `/soc/apusys-rv@190e1000`, `/mdla`. | Probe-only set; `auto-boot` stays absent; T1/T2/T3 gates are explicit user ioctls. APU top maps 13 windows with `devm_ioremap()` only (no exclusive region request; no probe register read); RV33 maps 8 windows, requests IRQs 566/586/587/596, allocates config/IPI DMA and registers `/dev/apusys`; MDLA allocates only debug DMA and registers `/dev/mdlactl`. |
| LK firmware-load trigger | Root P0 `/apusys-rv@190e1000`: keep `reg`, set `status="okay"`, add the seven stock `*-buf-sz` values (`up-code 0x100000`, `up-coredump 0x160000`, `ce-coredump 0x10000`, `regdump 0x10000`, `mdla/mvpu/mvpu-sec 0`), **delete `compatible`**. | LK uses the first matching path and only needs path/status/props. Without deleting the kernel-matching `mediatek,mt6878-apusys_rv` compatible, `mtk-apu-rv` would also try to bind this one-reg stub (missing reg-names/IRQs). The full mainline node at `/soc/apusys-rv@190e1000` keeps `mediatek,mt6878-apusys-rv` and is the only one the kernel binds. |
| P0 stock-LK nodes | All intact: `/scp` (`mediatek,scp`, okay + stock props), `/vcp` (`mediatek,vcp`, okay, `vcp-support=0`), `/scp-audio-mbox`, `/soc/emicen@10219000`, `/soc/emiisu`, `/soc/soc-dbg-error-flag@d01a000`, `/soc/consys`, `/soc/wifi`, `/debug-kinfo`, 8-byte `/chosen/kaslr-seed`, `panic=0` + ramoops/`ramoops.ftrace_size=0` bootargs. | LK `io_task` and pre-jump fixups require them; builder asserts each one. Root apusys node is intentionally upgraded as above. |
| Reserved memory / LK mblocks | Keep `/reserved-memory` with **zero static children**, FDT padded +65,536 B. Expected LK dynamic nodes: `mediatek,apu_apusys-rv_secure` and `mediatek,apu_apusys-rv_aee-coredump` (observable at `/proc/device-tree` and `/proc/iomem`). | Any static carveout risks LK `mblock.c:0x5a5` overlap assert; LK owns the mblock allocation and secure IOVA map (`secure_info` at IOVA 0x300000, base 0x200000 per ATF/firmware). Kernel only records the nodes (`mtk_apu_fw_parse_mblocks`), never maps/writes them. |
| Secure memory / APUMMU | Do **not** add `/apusys-apummu`, `/mtk-apu-mem-code`, `/mtk-apu-mem-data`, SMI or `iommus`/`dma-ranges` consumers yet. Kernel MDW builds its per-device APUMMU stable-info table + EVA translation (DATA IOVA−0x20000000, CMD identity, 20 B tail in v4 buffer) with direct 32-bit coherent DMA fallback. | The vendor 4-bank SMMU1/5-region model and APUMMU IOVA manager are not landed/validated (REMAINING-GAPS §6/§7). `iommus` on `apusys_rv`/`mdla` would call `mtk_iommu_hw_init()` (bank0 MMIO + SMC `0x82000514` secure-bank init) during first attach, potentially before APU power; keeping `iommus` commented preserves direct-DMA fallback. `apu_iommu` node is enabled only so `apu-iommu0=<&apu_iommu>` resolves (`of_find_device_by_node()` otherwise yields `-EPROBE_DEFER`). With no `iommus` consumer, `mtk_iommu` probe only ioremaps/registers ops; no bank0 MMIO or ATF secure-bank SMC runs until attach. [U] whether RV33 accepts direct physical addresses; T4/T5 will tell. |
| Power domain / scpsys | Keep `/soc/syscon@1c001000` (scpsys) `disabled`; no `power-domain@21` node, no `power-domains` on APU nodes. | `mt6878-pm-domains.h` has no `MT6878_POWER_DOMAIN_APU` data entry (only CONN/AUDIO/CSI_RX/VEN0/VDE0/DISP/CAM_VCORE/CAM_MAIN/MM_PROC/SSUSB); enabling scpsys unconditionally probes/powers enabled domains. The vendor MP path powers APU through `apu_top` runtime PM + ATF SMC op26 (`AFC_EN`, `WAKEUP_RPC`, poll `PWR_RDY`/`STATUS_1`/`PWR_ACK`, `CG_EN`), then `mtk_apu_mbox` sync writes `+0x428=0xffffffff`, `+0x43c=0`. |
| Optional supplies | Leave `vapu-supply`/`vcore-supply`/`vsram-supply` absent (commented). | int4 P0 fix treats `devm_regulator_get_optional()` `-ENODEV` as NULL; ATF owns PMIC rails in the MP path. APU top debugfs will show `vapu: absent vcore: absent vsram: absent`. |
| ATF SMC | Keep stock IRQ set including CE IRQ 596. Justification: `mtk_apu_rv_smc(CE_MASK_INIT)` (op29) runs at RV probe; disassembly of ATF op29 `0x66d4` writes only `0x0d29b4f8=0x1111` and `0x0d29b5b0..0x0d29b5c4=0xffffffff` (APU CE debug block), no one-shot guard. | Boot SMC ops 7/30/9/10/11 each have one-shot guards in ATF; only BL sub-op 1 clears them (unreachable via `0x8200051e`). Driver tracks `smc_boot_attempted`: second boot returns `-EBUSY`, reset returns `-EOPNOTSUPP`. Normal power-off does not call STOP_MP (op12 only works when WDT register == 1). Deep-idle `0x5a02` schedules power-off. Probe-time op29 is still an ATF SMC before APU power; documented as a risk/stop condition (§5). If hardware shows a hang at probe, the fallback is a DTB variant omitting `ce_exp_irq`/interrupt so the driver skips op29 and CE IRQ (not built; requires follow-up). |
| MDLA cfg | No `boot-method` property -> P0 `secure-default`; no cfg0/cfg1 allocation, no `MDLA_IPI_ADDR` BOOT/MAIN; debug IPIs remain unconditional when rpmsg exists. | Stock MT6878 has no `boot-method`; RV33 loads MDLA id2/id3 from `apusys_secure_info`; sending zeroed BOOT/MAIN overwrites firmware vectors. `cfg_valid=false`; debugfs shows `cfg staging: secure_info default; BOOT/MAIN IPIs skipped`. |
| Firmware on Linux | Boot path is **LK-preloaded** only; `/lib/firmware/updates/mediatek/apusys.img` is for the diagnostic `APU_IOC_FW_LOAD` validator on the owner rootfs only. | `mtk-apu-fw.c` request_firmware("mediatek/apusys.img") validates the inner `0x58901690` chain; it never uploads. Streaming initramfs has no firmware; that is fine for boot. `load_apusys_segments.py` now auto-detects the derived inner container (validated: 1,181,632 B, sha `70da4887…`, 7 segments ids 0,1,2,3,4,9,10, exact EOF). |
| Stage-3b fixes | Include `&ufshci lanes-per-direction=<2>`, `&watchdog apwdt_en=<0>`, USB `mediatek,u3p-dis-msk=<1>`, peripheral-only, no power-domains, SPMI+MT6363 only, UFS_RW empty (read-only guard). | matches stage-3b source; `apwdt_en=0` is an extra static variable not present in the live-tested 3c8b04d3 DTB (§5). |

Resulting DTB: 230 nodes (stage-3b 210 + 4 APU nodes + 16 rpmsg children),
113,772 B padded, 110 stock-DTBO labels, DTC 0 warnings.

---

## 2. Built artifacts

Built by `device/oulu/npu/tools/build-npu-stage.sh` (offline, deterministic
repeat: identical hashes).

| Artifact | Size (B) | SHA-256 |
| --- | ---: | --- |
| `out/oulu-diag-images/npu-stage/boot.img` | 15,777,792 | `839b1f4449e790cad43c25dbe720748c45664416c75d8b2aecea936a1c6b16f4` |
| `out/oulu-diag-images/npu-stage/init_boot.img` | 6,672,384 | `2b533625331750f58189b259f4b4cdc3f44623988a736ca052e5b044d82b294e` |
| `out/oulu-diag-images/npu-stage/vendor_boot.img` | 126,976 | `253967676fea918d5ddd6aab775f76a3278cc826a303b6dd451584ab18f48be7` |
| `out/oulu-diag-images/npu-stage/dtb/mt6878-motorola-oulu-npu-stage.pruned.dtb` | 113,772 | `c8bf3b39beb940fac2946bf752af599a97d1ed74d654cbae01fd7094eeec0dbb` |
| `HEADERS` | 642 | `54df9e73beda45d1fec2c3343a711f4c2feac85fcc9116bdbe9df0bbfc40f806` |
| `SHA256SUMS` | 728 | `3767b46487975667c3027931f156d61f1795a7b130b9f02a00ea127988436c68` |
| `validation/npu-stage.verify.json` | 2,728 | `b84f4f39e6e12fe87e68a26df6f8b2950aefac90d974202b52e9b3f4f29565c1` |
| `device/oulu/npu/tools/dts/mt6878-motorola-oulu-npu-stage.dts` | — | `5fed2e0e0f36d46d54e108eb0d515a2f9d6966811ad9d493b53f6338b824d463` |
| `device/oulu/npu/tools/build-npu-stage.sh` | — | `166683b0a58a3625843c0899bec23996eb36de633524d57488ac06ffbf96bd57` |
| `device/oulu/npu/runtime/tests/npu-stream-validate.sh` | — | `5b753e28ecb5b5ba18e4055b38fc451c807281588cb6a3ae3903acc7e023a40d` |
| `device/oulu/npu/runtime/tests/on-device-validate.sh` | — | `4b23a90244c1befce50e7b660bde3b67155fe5e1563fd8521171ae52df4269e8` |
| `device/oulu/npu/runtime/tests/npu-model-tiny.sh` | — | `9833eb2e7169c400635ce2a998d059fcaef5f8841a3090906a94ddae0140463a` |
| `device/oulu/npu/firmware-tools/load_apusys_segments.py` | — | `30ba3ab0574ed787a05a6cc4394d82f2fb1f9c2fd954a0a705dd9f6288914ed6` |
| `device/oulu/npu/runtime/native/npu-file.c` | — | `e4d89314a86ad4d58420f90992031e2f882b7364ea658af5ef6f6ad4f57f0c6c` |

Clean-room static aarch64 tools under `npu-stage/tools/aarch64/` (NDK r28
`aarch64-linux-android34-clang -static`; verified runnable under qemu-aarch64
on Linux host):

| Tool | Size (B) | SHA-256 |
| --- | ---: | --- |
| `apu-mdw-client` | 2,170,136 | `2fa9782ebb9826d04f52aa3e472ae4bdf1105eefcc12faf4d6e470945cb6a5f3` |
| `apu_ctl` | 2,143,896 | `ad94f41314ce7faf6840a2abe46cebed412db6f497d5c210b8e99a4bd8c9ee27` |
| `npu-file` | 2,152,320 | `b222b841fcb34d867c4f6ad6ae0def548cb500490bfa02dd6e42e6d035d20043` |

`tools/` also carries copies of `npu-stream-validate.sh`,
`on-device-validate.sh`, `npu-model-tiny.sh`, `load_apusys_segments.py` and
`tools/SHA256SUMS`. The image set's `HEADERS` (v4, page 4096, gzip kernel
15,769,609 B / 43,747,840 B decompressed, LZ4-legacy init ramdisk 6,667,135
B, vendor_boot cmdline `bootopt=64S3,32N2,64N2`, empty platform fragment,
1-entry dt_table 113,836 B) and `SHA256SUMS` verify (9/9 top-level and 7/7
tools OK). `validation/` holds zero-byte DTC log, prune log (263→110
symbols), 14-line fdtoverlay+ufdt log, dt-validate log (exit 0, 693 schema
notices only), and `verify.json` with **0 errors / 0 warnings**, 110/110
labels, embedded DTB sha/size match, boot/init hashes match.

---

## 3. On-device validation runbook

All phone actions are **attended, human-approved, slot B only**. Never flash
`preloader`, `lk*`, `vbmeta*`, `dtbo*`, `misc`, `super` or `userdata`; never
write `apusys_*`/`tee_*`/`gz_*`/`modem*` partitions. Only one host process
may touch the phone at a time. Serial is owner-private and must not appear in
logs/reports/chat.

### 3.1 Pre-flash gates and flash (streaming-init NPU stage)

```sh
cd /path/to/omarchy-mobile
device/oulu/verify-device.sh                 # exit 0 only for one XT2519V/oulu
FB=/path/to/platform-tools-34/fastboot
V=out/oulu-diag-images/npu-stage
(cd "$V" && sha256sum -c SHA256SUMS)
# private serial from the verified fastboot device; do not echo it
export SERIAL="$(...)"

timeout 8  "$FB" -s "$SERIAL" getvar current-slot     # expect b; do not switch slots
timeout 120 "$FB" -s "$SERIAL" flash boot_b        "$V/boot.img"
timeout 90  "$FB" -s "$SERIAL" flash init_boot_b   "$V/init_boot.img"
timeout 90  "$FB" -s "$SERIAL" flash vendor_boot_b "$V/vendor_boot.img"
timeout 20  "$FB" -s "$SERIAL" reboot
```

Expected first boot: USB gadget `1d6b:0104` appears ~20 s, SSH
`root@172.16.42.1` works, UFS read-only enumeration completes
(`/run/ufs-probe.txt` = 3 disks / 97 partitions, all `ro=1`). Keep a USB
monitor and capture dmesg/pstore; if the phone cycles quickly (LK assert) or
the ~31 s reset persists, stop and roll back (§5).

### 3.2 Validation order (T0/T1 → T5)

Upload the static validation tools once over SSH (initramfs has `/usr/bin`
ramfs, busybox, no python; `/run` is tmpfs):

```sh
V=out/oulu-diag-images/npu-stage
ssh root@172.16.42.1 'mkdir -p /usr/local/bin /run/omamobile-npu/logs'
ssh root@172.16.42.1 'cat > /usr/local/bin/apu-mdw-client' < "$V/tools/aarch64/apu-mdw-client"
ssh root@172.16.42.1 'cat > /usr/local/bin/apu_ctl'        < "$V/tools/aarch64/apu_ctl"
ssh root@172.16.42.1 'cat > /usr/local/bin/npu-file'       < "$V/tools/aarch64/npu-file"
ssh root@172.16.42.1 'cat > /usr/local/bin/npu-stream-validate.sh' < "$V/tools/npu-stream-validate.sh"
ssh root@172.16.42.1 'chmod 755 /usr/local/bin/apu-mdw-client /usr/local/bin/apu_ctl /usr/local/bin/npu-file /usr/local/bin/npu-stream-validate.sh'
ssh root@172.16.42.1 'mountpoint -q /sys/kernel/debug || mount -t debugfs debugfs /sys/kernel/debug'
```

| Order | Action (device via SSH) | Expected pass evidence | Stop if |
| --- | --- | --- | --- |
| T0/T1 read-only | `uname -a; cat /proc/device-tree/compatible; dmesg > /tmp/npu-dmesg-boot.txt; sh /usr/local/bin/npu-stream-validate.sh --log-dir /run/omamobile-npu/logs` | Identity `motorola,oulu`/`MT6878`; release `g5d85ce5a6544`; read-only script `RESULT: PASS`; `/dev/apusys` `/dev/apuext` `/dev/mdlactl`; DT statuses okay; both mblocks present; probe dmesg markers present; no APU error markers; UFS 97 partitions all `ro=1`. | Missing node/marker, any `[FAIL]`, SError/WDT/fault, or LK assert/cycle. |
| T2 power | `sh /usr/local/bin/npu-stream-validate.sh --power --log-dir /run/omamobile-npu/logs` (only after T1 pass) | `apu_ctl power on` rc 0, dmesg `APU top powered on`, debugfs `powered: yes`, `last_smc_op: 2 last_smc_ret: 0`; then `power off` rc 0, `APU top powered off`, `powered: no`. | `RPC PWR_RDY timeout` / `RPC FSM timeout` / `RPC power chain ack timeout` / SMC error or hang; do not boot after a failed power sequence without reboot. |
| T3 boot | `sh /usr/local/bin/npu-stream-validate.sh --boot --log-dir /run/omamobile-npu/logs` | `apu_ctl boot start` rc 0; dmesg `starting RV33 via ATF SMC (preloaded firmware; IOMMU companion present)`, `APU RV33 booted, firmware version: …`; `mdw rpmsg channel apu-mdw-rpmsg`, `mdw: handshake with RV33 firmware`, `mdw: rv_version=4 …`, `mdw: handshake done`; debugfs `powered: yes booted: yes`, `mdw: ready=yes handshake=yes`; rpmsg channels `apu-mdw-rpmsg`, `mdla-tx-rpmsg`, `mdla-rx-rpmsg`; MDLA rpmsg ready. | Boot timeout (`APU RV33 boot timeout`), `APU start SMC failed`, WDT IRQ, handshake timeout/failure, SError. **ATF boot SMCs are one-shot; after any failure reboot with the prior image, do not retry `boot start`.** |
| T4 firmware diag (rootfs only) | `sh /usr/local/bin/npu-stream-validate.sh --fw-load` or on rootfs `apu_ctl fw load` | `fw size=1181632 magic=0x58901690 segments=7 valid=1`; debugfs `apusys/firmware` `magic 0x58901690 segments 7`. Streaming initramfs has no firmware file (SKIP is expected). | Invalid/missing firmware, unexpected magic/segments. |
| T4 handshake/mem | `sh /usr/local/bin/npu-stream-validate.sh --handshake --mem --log-dir /run/omamobile-npu/logs` | `handshake` JSON `ok:true`, version 4, MDLA bit 2, nr0 probe ENOTTY; `/dev/apuext` HS version 4; `mem` JSON ALLOC fd/mmap/MAP 32-bit/pattern/UNMAP ok. | Handshake timeout/error, `dev_bitmask` without MDLA bit, mem alloc/map error, non-32-bit VA, pattern mismatch. |
| T5 smoke | `sh /usr/local/bin/npu-stream-validate.sh --smoke --log-dir /run/omamobile-npu/logs` | `smoke` JSON `ok:true`, 2-cmdbuf MDLA probe (0x1C0 entry) fence signaled/exec info ok; `apu_ctl mdla dry-run|info-ipi` optional; no WDT/SMMU fault. | Any failed stage, firmware `ret=1/2/3`, fence timeout/error, debugfs `mdw stats timeouts/bad` growth, SError/SMMU/WDT; stop and capture logs, do not loop. |
| Model path (rootfs) | See §3.3 | `npu-model-tiny.sh` CPU/NPU outputs within tolerance, NPU adapter 8.2.31 log, APU active-time/thermal stable, no errors. | Output mismatch, CPU fallback/unmappable op, fence/WDT/SMMU fault. |

Capture the device logs back to the host (private dir, no serial in names):
`ssh root@172.16.42.1 'cat /run/omamobile-npu/logs/*.json /run/omamobile-npu/logs/*.txt; cat /sys/kernel/debug/apusys/info; cat /sys/kernel/debug/apusys/firmware; cat /sys/kernel/debug/mdla/info; cat /sys/kernel/debug/aputop/status; cat /proc/interrupts; cat /proc/iomem'`.

### 3.3 Owner rootfs + NPU-vs-CPU tiny model path

The owner rootfs image (`oulu4-owner`, sha `5e8c319e…`) already contains:
`/usr/bin/apu-mdw-client`, `/usr/lib/omamobile-npu/...`,
`/usr/lib/firmware/updates/mediatek/apusys.img` (`70da4887…`) and int5
modules (`g5d85ce5a6544`). Confirm on device:

```sh
uname -r                                              # 7.3.0-rc6-omamobile-push1-g5d85ce5a6544
sha256sum /lib/firmware/updates/mediatek/apusys.img   # 70da4887efc0...dd37bb4
ls -l /usr/bin/apu-mdw-client /usr/bin/omamobile-npu-*
```

Run the updated rootfs validator (read-only default; it now expects int5
secure-default, `/lib/firmware/updates/mediatek/apusys.img`, and optional
mounted debugfs):

```sh
device/oulu/npu/runtime/tests/on-device-validate.sh --log-dir /tmp/oulu-npu-logs
device/oulu/npu/runtime/tests/on-device-validate.sh --expect-booted \
  --handshake --mem --smoke \
  --fw-image /lib/firmware/updates/mediatek/apusys.img --log-dir /tmp/oulu-npu-logs
python3 device/oulu/npu/firmware-tools/load_apusys_segments.py \
  /lib/firmware/updates/mediatek/apusys.img --check
```

(The loader accepts the derived inner `0x58901690` container; selftest is
19 checks.) Then stage the owner-local bionic runtime/LiteRT/model per
`MODEL-COMPILE.md` §4 C1 (never commit): extract-npu-runtime (`--groups all`),
extract the four missing stock bionic libs (`libandroid/libEGL/libGLESv2/
libGLESv3`), fetch Android arm64 `run_model`, `libLiteRt.so`,
`libLiteRtDispatch_MediaTek.so` (2.5.0), copy `tools/aarch64/npu-file` into
`<chroot>/vendor/bin/litert/npu-file`, AOT-compile a TinyML int8 model
(`T2-tinyml-mlp` / `tiny_mlp_int8.tflite` → `model_MediaTek_MT6878.tflite`)
with input `.raw` under `<chroot>/vendor/bin/litert/inputs/`, enable and
start the chroot stack:

```sh
mkdir -p /etc/omamobile/npu-enable
omamobile-npu-stack start
device/oulu/npu/runtime/tests/npu-model-tiny.sh --dry-run-plan
device/oulu/npu/runtime/tests/npu-model-tiny.sh --execute \
  --dtype int8 --max-diff 1 --repeat 10 --out-dir /tmp/oulu-npu-model
```

Expected model evidence: `run_model --accelerator=npu` log loads
`libneuronusdk_adapter.mtk.so` 8.2.31 (v8 bytecode compatibility), execution
completes, `summary.json` `ok: true` (bit-equal or ≤1 int8 step), APU
`runtime_active_time` changes / thermal < 119000 mC, no
APU/SMMU/WDT/SError dmesg markers. CPU reference runs on the original
uncompiled model; NPU runs on the compiled model. A non-zero CPU/NPU diff,
CPU fallback (no MTK partition), or adapter major mismatch stops validation
and is captured in `cpu.log`, `npu.log`, `summary.json`, `dmesg.txt`.

---

## 4. Exact expected dmesg markers and debugfs state

Probe (T0/T1, before any opt-in command; ordering across async probes may
vary):

- `mtk_apusys: MT6878 APU/MDLA stack loaded`
- `APU top mapped (13 windows), left powered off`
- `APU RV33 probed (left off; firmware LK-preloaded)`
- `LK mblock secure: 0x<addr>+0x<size>` and `LK mblock aee-coredump: 0x<addr>+0x<size>`
  (warning `no mediatek,apu_apusys-rv_aee-coredump mblock in DT` is a fail
  for this stage)
- `MDLA probed: version 0x68780305 cores 1 boot_method secure-default (mt6878 MDLA v3.5 / RV platform)`
- `page table is mirrored by the hypervisor` only appears if GZ HYPMMU type2
  is enabled on a domain allocation/attach; no domain/attach at boot.
  (Kernel `dev_info` prefixes may differ; match the quoted substrings.)
- `/sys/kernel/debug/apusys/info`: `powered: no booted: no ...`,
  `irqs: wdt=566 mbox0=586 mbox1=587 ce_exp=596`,
  `power_dev: ... iommu_dev: ...`, `mblocks: secure=yes(...) aee=yes(...)`,
  `mdw: ready=no handshake=no ...`, `mdla: version=0x68780305 cores=1 rpmsg_ready=no`.
- `/sys/kernel/debug/mdla/info`: `version: 0x68780305 cores: 1 boot_method: secure-default`;
  `tx_rpmsg: absent rx_rpmsg: absent`; `cfg0: kva=(null) da=0x0 cfg1: kva=(null) da=0x0 valid: no`;
  `cfg staging: secure_info default; BOOT/MAIN IPIs skipped (RV33 loads MDLA code)`.
- `/sys/kernel/debug/aputop/status`: `powered: no`, `last_smc_op: 0 last_smc_ret: 0`,
  `vapu: absent vcore: absent vsram: absent`.

T2 (`apu_ctl power on/off`): `APU top powered on`, debugfs `powered: yes`,
`last_smc_op: 2 last_smc_ret: 0`, then `APU top powered off`, `powered: no`.
Failure markers: `APU PWR_RCX op ... returned < 0`, `RPC PWR_RDY timeout`,
`RPC FSM timeout`, `RPC power chain ack timeout`.

T3 (`apu_ctl boot start`): `starting RV33 via ATF SMC (preloaded firmware;
IOMMU companion present)`, `APU RV33 booted, firmware version: <ver>`,
`mdw rpmsg channel apu-mdw-rpmsg src=0x...`, `mdw: handshake with RV33
firmware`, `mdw: rv_version=4 dev_mask=0x... mem_mask=0x... pwr_gain=...
us`, `mdw: dev type 2 cores ...`, `mdw: mem type ...`, `mdw: handshake
done`, `mdla-tx rpmsg channel: name=mdla-tx-rpmsg src=0x...`, `mdla-rx
rpmsg channel: name=mdla-rx-rpmsg src=0x...`. Debugfs becomes `powered: yes
booted: yes ... mdw: ready=yes handshake=yes rv_version=4 ...`. Error/stop
markers: `APU RV33 boot timeout`, `APU start SMC failed`, `APU watchdog IRQ
fired: firmware hung? masking WDT IRQ and clearing via SMC (reboot to
recover)`, `APU CE exception IRQ`, `mdw: handshake failed`, `mdw short msg`,
`APU inbox timeout`, `APU reset rejected: ATF MP boot SMCs are one-shot`.

---

## 5. Risks, one-shot behavior and rollback

| Risk | Likelihood / evidence | Mitigation / stop condition / rollback |
| --- | --- | --- |
| LK APU firmware load fails or mblock allocation fails | Medium [U]; root node now status okay triggers stock LK `app_load_apusys_rv` and BL SMC ops + mblock alloc. Failure is an LK ASSERT/reset before kernel/USB (fast cycle). | Verify flash chain hashes; if fast LK reset cycle/no SSH, roll back vendor_boot_b (and other stage images if needed) to stage-int5/stage-1c or stock slot-B chain. Never write apusys partitions. |
| Probe-time ATF SMC op29 `CE_MASK_INIT` before APU power | Medium [U]; handler writes APU CE debug block `0x0d29b4f8..0x0d29b5c4` (verified disasm). Could hang/SError on unclocked block. | Watch first boot dmesg; if hang/SError at probe, stop, power off/reboot and build a fallback DTB omitting `ce_exp_irq` so the driver skips op29 + CE IRQ (documented follow-up; not built). |
| T2 power RPC timeouts / PWR_ACK bits | Medium [U]; P0 fixed ACK poll to `val & 0x3`; still untested. | Run only after T1 passes; stop on first timeout; `apu_ctl power off` best effort, then reboot if hung. |
| T3/T5 ATF one-shot guards + watchdog | High impact [V]; ATF one-shot guards op9/10/11/30; `STOP_MP` only WDT path; WDT IRQ masks/clears via SMC and marks not booted, no auto recovery; `apwdt_en=0` reset mitigation is static/untested. | One `boot start` attempt per boot; never call boot/reset twice; stop on WDT IRQ; capture pstore/dmesg and reboot the previous image. If ~31 s reset persists, treat as the known stage-3b watchdog issue (check `apwdt_en` property present in our DTB; collect pstore). |
| APUMMU/4-bank SMMU1 missing / direct-DMA addresses rejected | High [U] for T4/T5; no `iommus`; 32-bit coherent physical DMA and kernel APUMMU table placeholder/EVA fallback; 4-bank SMMU1 not ported. | Expect possible firmware fault/timeout on handshake/mem/smoke; stop at first error, capture `mdw stats`, `iommu` debugfs, dmesg; next iteration lands mtk_iommu 5-region + attach/APU-power ordering and APUMMU follow-up. Do not loop failing commands. |
| MDLA cfg/ISA | Secure-default verified by design; MDLA v3.5 ISA closed; handcrafted 0x1C0 probe is command-path only. | If T5 shows missing cfg, stage owner-local `mdla_v3_5_cfg{0,1}.bin` only with explicit DT `boot-method=array` fix (not default); never run zeroed PreSecureBoot. Real inference uses owner-compiled code via chroot. |
| No APU thermal zone / no thermal guard | Medium [U]; stage DTB has no LVTS/thermal zones, scpsys off, no thermal service. | Keep probes short; monitor board/CPU thermal; stop on heat; add LVTS/thermal before any long NPU workload. |
| Stage-3b `apwdt_en=0` extra variable | Medium [U]; live-tested stage-3b DTB `3c8b04d3` did not contain `apwdt_en`; our DTB does. | If boot differs from stage-3b (silent/hang/reboot), compare with stage-int5/stage-3b or stage-1c; report whether `apwdt_en=0` helped or regressed. |
| Debugfs mount/rootfs assumptions | Low [V]; streaming init does not mount debugfs; owner rootfs has `/lib -> usr/lib` and firmware under updates. | Runbook mounts debugfs; scripts search `/lib/firmware/updates/mediatek/apusys.img` first; static helper validated under qemu-aarch64. |
| Rollback | — | With fastboot 34.0.5, private serial, slot B active: flash `out/oulu-diag-images/stage-int5/stage-1c-usb-gadget/{boot,init_boot,vendor_boot}.img` (boot `839b1f44…`, init `2b533625…`, vendor `ba2f65a4…`) or stage-3b vendor_boot `5abe0161…`; or stock slot-B chain from `/path/to/private-stock-extract/package/` (expected stock hashes `0f45def4…`, `6eef3bcb…`, `6d875826…`). Never flash lk/preloader/vbmeta/dtbo/misc/super/userdata. |

---

## 6. Hardware data to capture for the next RE iteration

Store privately outside the repo; no serial/IMEI/MEID/tokens.

1. **Boot/lifecycle:** full dmesg from probe through each step
   (`/tmp/npu-dmesg-boot.txt`, after T2/T3/T5), `/sys/fs/pstore` after any
   reset/panic, `/proc/cmdline`, `/proc/bootconfig`, active slot, UFS probe
   `/run/ufs-probe.txt` and `/sys/block/sd*/ro`.
2. **Device tree / memory:** `/proc/device-tree` dump of root
   `/apusys-rv@190e1000` (and verify our buffer props), `/soc/apusys-rv@190e1000`,
   `/soc/apu-top@1c000000`, `/soc/iommu@19010000`, `/mdla`; all
   `/reserved-memory` children names/compatible/reg (exact mblock start/size,
   disjointness from `/proc/iomem` and System RAM), `/proc/iomem` reserved
   ranges. This resolves LK mblock IOVA/addresses and whether slot-B boot
   loaded `apusys_a` or `apusys_b`.
3. **Debugfs state (before/after T2/T4/T5):**
   `/sys/kernel/debug/apusys/{info,firmware,mem,state}`,
   `/sys/kernel/debug/aputop/status` (only while powered for register reads),
   `/sys/kernel/debug/mdla/{info,timeout_ms}`, any
   `/sys/kernel/debug/iommu/*` entries; `/proc/interrupts` lines 566,
   586, 587, 596, 597–601 before/after; `/proc/misc`; `/dev/apusys`,
   `/dev/apuext`, `/dev/mdlactl` modes/majors; `/sys/bus/platform/devices/*/driver`
   bindings; `/sys/bus/rpmsg/devices/*/{name,src,dst}`.
4. **Protocol observations:** `handshake.json` (version, dev_bitmask,
   mem_bitmask, per-type cores/meta hex, mem regions), `mem.json` (dma-buf
   fd, MAP 32-bit `device_va`, `DMA_BUF_IOCTL_SYNC` errno), `smoke.json`
   (`cmd_ioctl_ret`, `cmd_ret`, `subcmd_ret`, fence status, `cmd_done_usr`,
   `exec_infos` total/driver/ip times, `sc_rets`, executed cores, cmd_id,
   hint), `mdw stats` tx/rx/errors/timeouts/bad, exact `APU_IPI_INIT`
   firmware version string, `APU_IPI_NS_SERVICE` channel names/addrs.
5. **Failure evidence:** any `mdw: handshake failed`, WDT IRQ, CE IRQ,
   `RPC` timeout, `SMMU/IOMMU` fault address/port, SError, or pstore dump;
   debugfs register dumps only via driver/SMC (never raw `devmem` while
   unpowered); if LK asserts, USB/preloader timing and any UART/pstore trace.
6. **Model/NPU evidence:** `run_model` logs (`Loading MediaTek
   NeuronAdapter .so from: ...`, `Neuron api version: 8.2.31`,
   partition/graph stats, `NeuronExecution_compute`), CPU vs NPU `.raw`
   outputs and `summary.json`, `runtime_active_time` deltas, thermal zone
   readings, dmesg error scan. Also `npu-probe --json` from the chroot
   (library load results) and `omamobile-npu-stack status`.

---

## 7. Offline validation evidence [V]

- **DTB build/checks:** DTC 0 warnings; 110/110 labels (`__symbols__` pruned
  263→110); P0 contract assertions pass; stage-3b baseline assertions pass
  (`lanes-per-direction=2`, `apwdt_en=0`, USB peripheral u3p-dis-msk=1 no PD,
  SPMI/MT6363 only, empty reserved-memory); NPU assertions pass (root LK
  trigger status okay + 7 buffer props + no compatible; apu-top 13 windows
  no supplies/PD; apu-iommu 0x5000/1-cell no PD; apusys-rv 8 regs/4 IRQs/16
  children/preload/no auto-boot/no iommus; mdla secure-default no
  boot-method/version/core-num; scpsys disabled; no power-domain@21; no
  `/apusys-apummu`/mem-code/mem-data).
- **Overlay/schema/headers:** `fdtoverlay` + AOSP libufdt `ufdt_test` succeed
  for all 7 stock DTBO entries (14 OK); `dt-validate -m` exit 0 (693
  notices, no validation errors); `mtk-lk.py validate` v4 headers OK;
  `verify_lk_boot_images.py` 0 errors / 0 warnings, 110/110 labels,
  embedded DTB sha/size match; `SHA256SUMS` and `tools/SHA256SUMS` verify.
- **Firmware loader:** `load_apusys_segments.py --selftest` 19 checks PASS
  (including inner container parsing + cfg hash equality); real derived
  owner file `70da4887…` `--check` passes as `inner-0x58901690` exact EOF,
  segments `[0,1,2,3,4,9,10]`, CE bin 3 records; stock outer `a403ca38…`
  still passes as `outer-0x58881688`.
- **Scripts/tests:** `OUT=/tmp/opencode/npu-bringup/build device/oulu/npu/runtime/tests/test-all.sh`
  PASS (`ALL OFFLINE TESTS PASSED`), including updated
  `test-validate-script.sh` (fake root 19 PASS/1 SKIP, non-oulu refusal,
  strict SKIP→FAIL) and new `test-stream-validate.sh` (busybox ash pre-boot
  read-only 16 PASS/4 SKIP, booted opt-in 27 PASS/1 SKIP, plan). Static
  aarch64 tools run under `qemu-aarch64-static` (client selftest 36/36,
  mock handshake, apu_ctl usage, npu-file usage).
- **Owner rootfs firmware:** `step7-oulu4-owner-verify.log` =
  `owner verify OK (222 owner-firmware files, version
  2026.12.19-oulu4-owner)`; `owner-verify.sh` checks
  `/mnt/usr/lib/firmware/updates/mediatek/apusys.img` sha `70da4887…`.
- **Existing artifacts:** `out/oulu-diag-images/stage-int5/stages.sha256`
  still verifies 45/45; `out/oulu-diag-images/npu-stage/` is new and did not
  overwrite any prior stage.

---

## 8. Remaining unknowns and next steps

1. Hardware T0/T1 first boot of `npu-stage`: LK firmware load success,
   mblock addresses, probe-time op29 safety, `/dev/apusys` etc.
2. T2 power on/off: ATF PWR_RCX timing/ACK bits, optional supplies/PMIC
   actual state, `apwdt_en=0` reset-loop effect.
3. T3 RV33 boot: firmware version string, rpmsg channel names/addresses,
   MDW handshake fields; one-shot ATF guard behavior on failure.
4. T4/T5: whether direct 32-bit coherent DMA is accepted by RV33/MDLA
   without SMMU1/APUMMU mapping; then land mtk_iommu 5-region/attach +
   power-before-attach ordering and any APUMMU follow-ups in a later branch.
5. Model path: owner-local LiteRT prebuilts + TinyML compile/staging;
   version pairing 8.2.31 vs v8 bytecode; NPU vs CPU numerical comparison.
6. If probe-time CE SMC hangs or LK APU load fails, produce the respective
   fallback DTB (omit `ce_exp_irq`) or restore stage-3b/1c after capturing
   evidence.

---

## 9. Findings log / worklog

- 2026-12-19 (offline): Read NPU reports, peripheral DTB plan, first-light
  SSH/UFS results, firmware overlay, stage builder and int5 kernel
  source/config/build output. Confirmed APU/MDLA/IOMMU built-in
  (`CONFIG_*=y`, no `.ko` in modules tarball), streaming initramfs has no
  modules/firmware (APU drivers built-in; debugfs not mounted), owner oulu4
  rootfs has `/lib/firmware/updates/mediatek/apusys.img` sha `70da4887…`.
- 2026-12-19 (offline): Audited LK `app_load_apusys_rv` disassembly: path
  order, status-only enable, seven `*-buf-sz` props, mbox/mblock/BL SMC
  flow; root P0 node upgraded as LK trigger with compatible removed; full
  `/soc/apusys-rv@190e1000` enabled for mainline; P0 nodes preserved;
  reserved-memory kept empty.
- 2026-12-19 (offline): Decided minimal safe enable set: apu-top + 1-bank
  apu-iommu + apusys-rv + mdla, auto-boot off; scpsys/APU domain omitted
  (no driver data), iommus/dma-ranges omitted (4-bank SMMU1/APUMMU not
  landed), optional supplies absent; documented probe-time ATF op29
  CE_MASK_INIT and ATF one-shot guards.
- 2026-12-19 (offline): Added DTS + builder + static aarch64 tools + POSIX
  streaming validator + tiny-model script; updated rootfs validator and
  firmware loader for the derived inner container; built
  `out/oulu-diag-images/npu-stage/` (DTB `c8bf3b39…`, vendor_boot
  `25396767…`, boot/init unchanged `839b1f44…`/`2b533625…`), validated
  labels/overlays/schema/headers/verify/SHA256SUMS and offline test suites.

---

# Addendum 1 (2026-12-20): live full-feature-int12 `mdla` deferred probe —
# root cause (malformed GIC interrupt cells) and `full-feature-int12-npufix`

Status: **OFFLINE ONLY** — no phone, USB, adb, fastboot, flash or hardware
register touched. Inspected live evidence from
`out/oulu-fullfeature-run1-20261220-034904/{post-feature.txt,deferred.txt,dt-live.txt}`
and artifact/source files only.

## A1.1 What the live run showed

- Kernel int12 `7.3.0-rc6-omamobile-push1-g5a0548fb9d7a`; slot-B flash of
  `out/oulu-diag-images/full-feature-int12/` (boot `fefbe9b3…`, init
  `631bbf50…`, vendor_boot `5459b9b3…`, DTB `a886a160…`).
- `/sys/kernel/debug/devices_deferred`: `mdla` with empty reason
  (`(reason unknown)`) plus `1401a000.dsi.0` panel `failed to get vio supply`.
- dmesg: `probe of mdla with driver mt6878-mdla returned 517` repeated ~20
  times, then `platform mdla: deferred probe pending: (reason unknown)`.
- `/dev/apusys`, `/dev/apuext`, `/dev/mdlactl` all absent.
- `dt-live.txt` reserved-memory has LK mblocks `mblock-30-apu_apusys-rv_secure`
  and `mblock-31-apu_apusys-rv_aee-coredump`: LK consumed the root
  `/apusys-rv@190e1000` firmware-load trigger and loaded `apusys.img`.
- Evidence capture limitation: `post-feature.txt` `---DMESG` is an 80-line
  filtered tail starting at `0.379606 s` (it drops early probe errors around
  `0.15 s`); `deferred.txt` is similarly filtered; the empty `===APU` section
  in `dt-live.txt` was a capture-path issue. Neither is evidence that the DTB
  nodes were absent.

## A1.2 Full-feature-int12 DTB was NOT missing or disabling APU nodes

Verified directly on `full-feature-int12/full-feature-rootfs.dtb` (and the
embedded vendor_boot DTB, byte-identical `a886a160…`):

| node | actual full-feature-int12 state |
|---|---|
| `/apusys-rv@190e1000` | root LK trigger: `status="okay"`, no `compatible`, reg `0x190e1000/0x1000`, 7 `*-buf-sz` props |
| `/soc/apu-top@1c000000` | `compatible="mediatek,mt6878-apu-top"`, `status="okay"`, 13 reg windows/names |
| `/soc/iommu@19010000` | `compatible="mediatek,mt6878-apu-iommu"`, `status="okay"`, reg `0x19010000/0x5000`, `#iommu-cells=1`, interrupts `<0 597 4 0>` (valid 4-cell) |
| `/soc/apusys-rv@190e1000` | `compatible="mediatek,mt6878-apusys-rv"`, `status="okay"`, 8 regs/names, 4 interrupts/names, `mediatek,apusys-power=<0x9f>` (`/soc/apu-top`), `apu-iommu0=<0xa0>` (`/soc/iommu`), `mediatek,preload-firmware`, no auto-boot, no `iommus`/`dma-ranges` |
| `/mdla` | `compatible="mediatek,mt6878-mdla"`, `status="okay"`, `core-num=1`, `version=0x68780305`, no `boot-method`, `mediatek,apu=<0xac>` (`/soc/apusys-rv`) |

So the full-feature builder **did** enable the nodes; "default disabled in
`mt6878-oulu-apu.dtsi`" was overridden by `&apu_top/&apu_iommu/&apusys_rv/&mdla
{ status = "okay"; }` in the full-feature DTS. This was **not** a DTS
enable/builder bug.

## A1.3 `mtk-mdla.c` -EPROBE_DEFER dependency audit [V]

`mtk_mdla_probe()` has exactly **two** `-EPROBE_DEFER` return paths:

1. `apupdev = of_find_device_by_node(np)` returns NULL for the
   `mediatek,apu` phandle (APU platform device missing).
2. `mdla->apu = platform_get_drvdata(apupdev)` returns NULL (the
   `/soc/apusys-rv@190e1000` platform device exists but its `mtk-apusys-rv`
   driver probe failed or has not bound).

There are **no** clocks, resets, power-domains, regulators, nvmem cells,
interconnect paths, IOMMU attachment, mailbox/rpmsg endpoint lookups or
`devm_*` supplier lookups in `mtk_mdla_probe()` before these checks (and
`mtk_mdla_load_cfg()` defaults to `secure-default` with no firmware request;
debug DMA buffers come after the APU check). The only dependency is the
`mediatek,apu` phandle -> `/soc/apusys-rv@190e1000` device/driver.

`devices_deferred` showing `mdla` with **no reason** is because its
`-EPROBE_DEFER` was a raw `return`, not `dev_err_probe()` (which records the
deferred reason). `apusys-rv` was **not** in `devices_deferred`, meaning its
probe did not return `-EPROBE_DEFER`; it returned a different error (or its
device never probed), so its driver data stayed NULL and `mdla` retried
forever. `/dev/apuext` absent confirms `mtk_apu_probe()` aborted before
`mtk_apu_ipi_init()`/`mtk_apu_mdw_init()` cleanup, and `/dev/apusys` absent
because `misc_register()` was never reached.

## A1.4 Root cause: malformed GIC interrupt cells on `apusys_rv` [V]

MT6878's GIC node has `#interrupt-cells = <4>`; all working nodes use
`<GIC_SPI N IRQ_TYPE_LEVEL_HIGH 0>` (four cells).

The full-feature-int12 DTB (source `mt6878-oulu-apu.dtsi` @ int12) had:

```
interrupts = <GIC_SPI 566 IRQ_TYPE_LEVEL_HIGH>,      /* 3 cells */
             <GIC_SPI 586 IRQ_TYPE_LEVEL_HIGH>,
             <GIC_SPI 587 IRQ_TYPE_LEVEL_HIGH>,
             <GIC_SPI 596 IRQ_TYPE_LEVEL_HIGH>;
```

which compiles to **12 words** (`0 566 4 0 586 4 0 587 4 0 596 4`) instead
of 16 (`4 x 4 cells`). With 3-cell packing parsed as 4-cell GIC specifiers:

- entry 0 = `[0, 566, 4, 0]` happens to parse (SPI 566);
- entry 1 (`mbox0_irq`) begins at `[586, 4, 0, 587]`;
- entry 2/3 read past the property.

`gic_irq_domain_translate()` switches on `param[0]` (SPI=0/PPI=1/ESPI=2/EPPI=3/
LPI) and returns `-EINVAL` for `586`. Thus
`platform_get_irq_byname(pdev, "mbox0_irq")` returns `-EINVAL`, and
`mtk_apu_probe()` hits:

```c
if (apu->mbox0_irq < 0)
    return dev_err_probe(dev, apu->mbox0_irq, "missing mbox0_irq\n");
```

returning `-EINVAL` (non-defer). Driver core clears drvdata and does not list
the device in `devices_deferred`. `mdla` then always sees
`platform_get_drvdata(apupdev) == NULL` -> `-EPROBE_DEFER` (517) with
`(reason unknown)`. This explains every observed symptom: no `/dev/apusys`
(`mtk_apu_probe` fails before `misc_register`), no `/dev/apuext` (before
`mtk_apu_mdw_init`), no `/dev/mdlactl` (`mdla` defers), and `/dev/apusys`-style
nodes absent even though `apu_top`/`apu_iommu` drivers themselves are fine
(their probe messages were simply outside the filtered dmesg excerpts;
`apu_iommu` already had a valid 4-cell interrupt).

The same 3-cell bug existed in the original npu-stage `dtsi`; earlier offline
validation checked `interrupt-names` count 4 but not `interrupts` word count,
and `dt-validate` only emitted schema notices for the unknown compatible.

## A1.5 Fix, new branch and new artifacts [V]

New kernel worktree/branch from verified int12 tip
`5a0548fb9d7a5356be5328e2ab229a965f179a20`:

- worktree `/path/to/linux-omamobile-oulu`
- branch `omamobile-oulu-int12-npufix`
- commits (no push, no `Signed-off-by`):
  - `9dada1a97` `arm64: dts: mediatek: mt6878-oulu: fix APU RV33 GIC interrupt cells`
    — adds the missing trailing `0` cell to all four `apusys_rv` interrupts:
    `<GIC_SPI 566/586/587/596 IRQ_TYPE_LEVEL_HIGH 0>`.
  - `a5a88501a` `soc: mediatek: apu: mdla: report deferred APU supplier reason`
    — optional diagnostic only: the two `-EPROBE_DEFER` returns use
    `dev_err_probe()` so future `devices_deferred` shows
    "APU platform device not ready" / "APU RV33 driver not bound" instead of
    `(reason unknown)`. Behavior/retry semantics unchanged; not in the
    unchanged int12 `boot.img` (`fefbe9b3…`, kernel `g5a0548fb9d7a`).

Validation of fix:
- `mtk-mdla.o` compiled with pinned clang 22.0.2 (`clang-r596125`, savedcmd
  from `out-oulu-int3` rewritten to `wt-oulu-int12-npufix`): PASS, 0
  warnings/errors, 237,456 B aarch64 relocatable
  (`/tmp/opencode/npufix-obj/mtk-mdla.o`).
- checkpatch `--no-tree -` per commit: 0 errors, 0 warnings (14/15 lines);
  `git diff --check` clean for range `5a0548fb9..a5a88501a`.
- Decompiled old vs new full-feature DTB diff is exactly one line:
  `apusys_rv interrupts` gains the four trailing zero cells (+16 B; DTB
  147,242 -> 147,258 B; raw payload 81,722 B + 65,536 B pad).

New image set built with
`KERNEL_INCLUDE_WT=.../wt-oulu-int12-npufix OUT=.../full-feature-int12-npufix
sh device/oulu/diag/tools/full-feature/build-full-feature-int12.sh`
(reproducible wrapper:
`device/oulu/diag/tools/full-feature/build-full-feature-int12-npufix.sh`,
which also asserts 4 x 4-cell GIC specs):

Dir: `out/oulu-diag-images/full-feature-int12-npufix/`

| artifact | bytes | SHA-256 |
|---|---:|---|
| `full-feature-rootfs.dtb` (= `dtb/...pruned.dtb`, embedded in vendor_boot) | 147,258 | `89a092366554aaa576b8aee55b11982099a7700c9f36431b26eeb6fc09bb6a92` |
| `vendor_boot.img` | 159,744 | `ae4759e6f5bcbab9ae523c9b02c81acee7504e1c893e945312f0c3c14cb5bebc` |
| `boot.img` (int12 `g5a0548fb9d7a`, unchanged) | 15,867,904 | `fefbe9b399c94aa212d94807fd49ab78ec354c9e578410d099a6f7efcb0ac113` |
| `init_boot.img` (fixed rootfs init, unchanged) | 6,660,096 | `631bbf50dd99c930eaeeceb7673fab456465ee1766c61408c0aa4702a961e47e` |
| `streaming/full-feature-stream.dtb` | 147,298 | `2aeb391c9996d49e81f0330378b5b7579ee2078ab9f14e7a8e8cfdaca70e3b82` |
| `streaming/vendor_boot.img` | 159,744 | `7f2e1728cb52f8898a679b408d5b1698ee4f0833fd60ae979c693c31c0f277c0` |
| `streaming/init_boot.img` (streaming fbd, unchanged) | 6,672,384 | `2b533625331750f58189b259f4b4cdc3f44623988a736ca052e5b044d82b294e` |
| `HEADERS` / `SHA256SUMS` / `validation/verify-summary.json` | — | `3c131f83…` / `5d084165…` / `5fbe570f…` |

Offline validation on new rootfs DTB: `fdtget` GIC `#interrupt-cells=4`;
`apusys_rv interrupts` = 16 words `[0 566 4 0, 0 586 4 0, 0 587 4 0, 0 596 4 0]`
matching 4 `interrupt-names`; `/soc/apu-top`, `/soc/iommu`, `/soc/apusys-rv`,
`/mdla` statuses/props/phandles confirmed (`/mdla mediatek,apu=<0xac>` ->
`/soc/apusys-rv`; apusys power `<0x9f>` and iommu `<0xa0>` match); root
`/apusys-rv@190e1000` LK trigger status okay/no compatible; no consumer
`iommus`/`dma-ranges`; P0 contract OK; `u3p-dis-msk=1`; UFS
`lanes-per-direction=2`; `ramoops.ftrace_size=0` exactly once; bootargs include
`regulator_ignore_unused`/`clk_ignore_unused`/`pd_ignore_unused`; no
`apwdt_en`; reserved-memory empty; 110 stock-DTBO labels; 65,536 B FDT pad
(magic/totalsize 147,258); dtc 0 warnings/errors; stock DTBO fdtoverlay 7/7 and
libufdt 7/7 OK; `dt-validate -m` exit 0 (only schema notices); verify 0
errors/0 warnings; `SHA256SUMS` 151/151 OK; streaming and overlays SHA sums
OK; embedded vendor_boot DTB byte-identical to `full-feature-rootfs.dtb`.

Note: the unrelated panel supply defect found in the same live run
(`panel-motorola-nt37706: failed to get vio supply`) is unchanged in
`npufix` because this artifact only fixes the NPU DTB; the panel fix lives in
the separate `full-feature-int12-fix` artifact (or combine the two DTS fixes
in a later build).

## A1.6 Expected next hardware test / remaining risks

Gated slot-B test (identity gate XT2519V first; fastboot 34.0.5 only; never
flash preloader/lk/vbmeta/dtbo/misc/super/userdata): use
`out/oulu-diag-images/full-feature-int12-npufix/{boot,init_boot,vendor_boot}.img`
(boot `fefbe9b3…`, init `631bbf50…`, vendor_boot `ae4759e6…`). Expected new
probe lines in **full unfiltered** dmesg (not a tail-80 excerpt):

- `mtk_apusys: MT6878 APU/MDLA stack loaded`
- `APU top mapped (13 windows), left powered off`
- `LK mblock secure: 0x...` and `LK mblock aee-coredump: 0x...`
- `APU RV33 probed (left off; firmware LK-preloaded)`
- `MDLA probed: version 0x68780305 cores 1 boot_method secure-default ...`
- `/dev/apusys`, `/dev/apuext`, `/dev/mdlactl` present; debugfs
  `/sys/kernel/debug/{apusys/{info,firmware,mem,state},mdla/{info,timeout_ms},aputop/status}`;
  `/proc/interrupts` has apu WDT 566, mbox0/1 586/587, CE 596 (counts 0 until
  T3 boot); no `missing mbox0_irq` error and no `mdla` deferred entry.
- APU remains off (auto-boot absent); this is T0/T1 probe-only. Then run the
  existing T2/T3/T4/T5 gates in order; first `boot start` is one-shot.

Stop/follow-up if probe still errors: capture full `dmesg` from boot (no
filter/tail-80), full `/sys/kernel/debug/devices_deferred`, and
`/proc/device-tree/soc/apusys-rv@190e1000/{interrupts,interrupt-names}`; the
`a5a88501a` mdla diagnostic only appears after the next kernel build
(current `boot.img` is int12 without it). Remaining known non-NPU blockers:
panel vio supply (separate artifact), probe-time CE_MASK_INIT SMC risk,
DMA32 allocation of APU/MDLA coherent buffers, and no APU power-before-IOMMU
attach (`iommus` intentionally still off).


---

# Addendum 2 (2026-12-20): rootfs readiness audit, next-boot T0→T5 runner
# and kernel probe-requirement audit

Status: **OFFLINE ONLY** — no phone, USB, adb, fastboot, SSH, flash, reboot
or hardware register touched. Installed rootfs images were read with
`debugfs`/hashes only and were not modified. No vendor blob or identifier was
added to the repository; owner-local copies and the bionic runtime tree are
under `out/oulu-npu-readiness/` (gitignored). `wt-oulu-int3`/`full-feature-
int13` were not modified. Labels: **[V]** verified offline this session,
**[U]** needs hardware.

## A2.1 Rootfs audit [V]

Inputs verified read-only:
- Installed base (streamed to userdata): `/path/to/oulu-install-work/rootfs-install-oulu5.img` sha256 `07fb4393…c96de2` (oulu5, package 0.2.0, int6 modules; matches `stream-oulu5.log`/`.state`). Live in-place upgrade logs show `omamobile-device-oulu 0.2.1-1` + int12 modules `g5a0548fb9d7a` installed.
- Latest prepared oulu6 image: `/path/to/oulu-install-work/rootfs-install.img` sha256 `afa048bd…25439` (rootfs-install-oulu6-owner zst `267a7866…d227c0`; package 0.2.1, int11 modules).
- Device package 0.2.1: `out/oulu/repo/aarch64/omamobile-device-oulu-0.2.1-1-aarch64.pkg.tar.zst` `b6c633fd…a45f7f9`.

Present in the oulu6 image (debugfs): `/usr/bin/apu-mdw-client` (0755,
68,080 B, `bf18f7ce…`), `mdw-proto-tool` (`0d48f0eb…`), `omamobile-npu-{
chroot,exec,stack}`, `/usr/lib/omamobile-npu/runtime/tests/{on-device-validate.sh
4b23a902…, npu-stream-validate.sh 5b753e28…, npu-model-tiny.sh 9833eb2e…}`,
firmware tools (`load_apusys_segments.py`), `/usr/lib/firmware/updates/mediatek/
apusys.img` (1,181,632 B, `70da4887…dd37bb4`), python 3.14.10 and gcc 16.1.1.
The oulu5 base was missing `npu-stream-validate.sh`/newer tests; the 0.2.1
upgrade installs them, so live phone userspace now matches oulu6's NPU files.

Exact missing pieces in the image (all staged under
`out/oulu-npu-readiness/staging/`):
1. udev rule for `/dev/{apusys,apuext,mdlactl}` → `overlay/usr/lib/udev/
   rules.d/80-omamobile-oulu-npu.rules` (`1c63c76d…`; `GROUP="video",
   MODE="0660", TAG+="uaccess"`; `udevadm verify` PASS).
2. `omamobile-npu` user/group + dirs → `overlay/usr/lib/sysusers.d/
   omamobile-npu.conf` (`7ff2fb54…`, systemd-sysusers test created UID/GID
   956) and `overlay/usr/lib/tmpfiles.d/omamobile-npu.conf` (`c36c014b…`).
3. `apu_ctl` binary absent (needed for T2/T3/T4 fw-load) → static aarch64
   `overlay/usr/local/bin/apu_ctl` (`ad94f413…`).
4. static `npu-file` helper absent (source only) → `overlay/usr/local/bin/
   npu-file` (`b222b841…`).
5. No single T0→T5 next-boot runner → new repo script
   `device/oulu/npu/runtime/tests/oulu-npu-nextboot.sh` (`f4ba86d0…`) and
   overlay copy `/usr/local/bin/oulu-npu-nextboot.sh`.
6. `/var/lib/omamobile-npu/chroot` absent (model path only) → owner-local
   `staging/owner-local/runtime-chroot/` (93 MiB, 116 files, manifest
   `e304ba6e…`, `omamobile-npu-chroot check` PASS); optional
   `--with-model-runtime`.
7. `mdla_v3_5_cfg{0,1}.bin` absent **by design** (secure-default); kept
   owner-local under `staging/owner-local/firmware/mediatek/` (`85a75293…`,
   `2ffdd616…`) only for an explicit DT `boot-method` opt-in; not installed
   by default.
8. `/etc/omamobile/npu-enable` absent **by design**; staging never creates
   it. No NPU systemd unit/service is installed (manual opt-in). No missing
   package is required for T0–T5.

Staging installer: `staging/install-staging.sh` (`b43602e9…`) — dry-run
default, verifies overlay/owner hashes+modes, refuses partial writes on
conflict, requires `--root / --apply --confirm XT2519V` on a live root with
the compatible gate, applies `systemd-sysusers`, never touches boot/
partitions/RPMB/NV or `/etc/omamobile/npu-enable`. Offline fake-root
apply/dry-run/conflict logs are in `out/oulu-npu-readiness/validation/`.
Complete report: `out/oulu-npu-readiness/README.md`; evidence:
`out/oulu-npu-readiness/audit/rootfs-audit.txt` + `live-state-from-logs.txt`.

## A2.2 Next-boot T0→T5 runner [V offline]

`device/oulu/npu/runtime/tests/oulu-npu-nextboot.sh` (POSIX/bash; root SSH on
phone; no adb/fastboot):
- Read-only default (T0/T1): identity gate (`motorola,oulu` + `mediatek,mt6878`
  in `/proc/device-tree/compatible`; never reads/prints serial/IMEI/MEID/MAC);
  kernel release; DT statuses for apu-top/iommu/apusys-rv/root LK trigger/mdla;
  `apusys-rv` `interrupts` property size exactly 64 B (4×4 GIC cells);
  `mediatek,auto-boot` absent; LK mblocks secure+aee; `/dev/{apusys,apuext,
  mdlactl}` char nodes + modes/owner/group/major/minor and `/proc/misc`;
  full **unfiltered** dmesg saved and marker/error scan; `devices_deferred`
  no MDLA/APU/IOMMU entry; platform driver binding checks; debugfs
  `apusys/{info,firmware}`, `mdla/info`, `aputop/status`; firmware size/SHA
  + `load_apusys_segments.py --check`; read-only `apu_ctl info/fw/boot
  status` when present; udev/user/runtime-tree info. Never reads
  `/sys/kernel/debug/clk/clk_summary`. All reads/ioctls are timeout-wrapped.
- Opt-in flags in order (stop at first FAIL): `--t2-power`; `--t3-boot`
  (ATF one-shot; writes a non-persistent `/run/omamobile-npu/t3-boot-
  attempted` marker before the SMC and refuses a second attempt this boot);
  `--t4-fw-load` (validates staged image only, no upload); `--t4-handshake`
  (`/dev/apusys` handshake JSON version≥4/MDLA bit2/nr0 ENOTTY + `/dev/apuext`
  HS v4); `--t4-mem` (4 KiB MAIN ALLOC/mmap/MAP 32-bit/pattern/UNMAP);
  `--t5-smoke` (2-cmdbuf MDLA probe JSON ok/stages all true, mdw stats
  errors/timeouts/bad unchanged, no new dmesg errors; optional `--code`).
  `--plan` prints plan/stop/rollback; `--root DIR` is offline-fake-root only.
- Stop/rollback: T0/T1 FAIL blocks all hardware stages; T2 FAIL best-effort
  power off + reboot if hung, no T3; T3 FAIL **never retry boot start** this
  boot → reboot; if assert/reset loop restore previous slot-B boot/
  vendor_boot/init_boot with fastboot 34.0.5 after `verify-device.sh` (never
  preloader/lk/vbmeta/dtbo/misc/super/userdata); T4/T5 FAIL stop, capture
  logs/dmesg/pstore, reboot, no loops.
- Offline tests: fake-root read-only 44 PASS (`validation/fake-root-run.log`),
  missing `/dev/apusys` refusal (`fake-root-missing-dev.log`), mocked full
  T2→T5 77 PASS (`validation/mock/mock-full-run.log`), T3 marker block and
  T4-without-T3 refusal logs under `validation/mock/`.

## A2.3 Kernel probe-requirement audit — no new patch needed [V]

Re-checked `wt-oulu-int12-npufix` (HEAD `a5a88501a` on int12 tip `5a0548fb9`):
`9dada1a97` (4-cell GIC interrupts) + `a5a88501a` (mdla defer diagnostic);
checkpatch on both diffs 0 errors/0 warnings (email form only flags the
intentional no-Signed-off-by + unwrapped message), `git diff --check` clean,
`mtk-mdla.o` pinned-clang build 237,456 B aarch64 relocatable (`cdb165b9…`).
`wt-oulu-int3`/int13 has the same two changes cherry-picked (`c2b236754`,
`398727234`) and was not modified. DTB `full-feature-int12-npufix` verified:
compatible `motorola,oulu mediatek,mt6878`; `/soc/apusys-rv interrupts` =
`0 566 4 0, 0 586 4 0, 0 587 4 0, 0 596 4 0` (4 cells) matching names
apu_wdt/mbox0_irq/mbox1_irq/ce_exp_irq; all five APU/MDLA/IOMMU nodes status
okay; auto-boot absent; preload present; int13 snapshot has the same 4-cell
property. `out-oulu-int12/.config`: `CONFIG_MTK_APUSYS=y`, `RPMSG=y`,
`RPMSG_MTK_APU=y`, `MTK_IOMMU=y`, `ZONE_DMA32=y`, `DMA_SHARED_BUFFER=y`,
`SYNC_FILE=y`, `DEBUG_FS=y`, `ARM_ARCH_TIMER=y`, `OF=y`.

No additional safe missing config/fix is evident for `/dev/apusys`
registration; therefore no new kernel worktree/branch was created:
- **IRQs:** `mtk_apu_probe()` only hard-fails on `mbox0_irq < 0`
  (`mtk-apu-rv.c:932-938`); with 4-cell GIC specs all four map, WDT/CE
  requests get valid IRQs and mbox0 request succeeds.
- **Power domains/clocks/supplies:** no `power-domains`/`clocks`/`resets` are
  parsed by APU drivers; `mtk_apu_top_probe()` uses non-exclusive
  `devm_ioremap()` for 13 windows (`mtk-apu-top.c:348`) and treats absent
  optional supplies as NULL (`:314`); `scpsys` remains disabled. Power is
  runtime-PM→ATF `PWR_RCX` SMC only on T2/T3 (auto-boot absent).
- **ATF/OP-TEE:** only SMC `0x8200051e`; probe calls CE_MASK_INIT (op29)
  whose return is ignored (`mtk-apu-rv.c:998`); no OP-TEE call. Boot SMCs
  are one-shot and only T3 invokes them.
- **Secure/auto-boot:** auto-boot absent; `mediatek,preload-firmware` only
  changes the log string; MDLA no `boot-method` → secure-default (no cfg
  allocations/IPIs, `mtk-mdla.c:768-838`).
- **rpmsg:** CONFIG_RPMSG_MTK_APU=y; `mtk_apu_rpmsg_start()` failure only
  warns (`mtk-apu-mailbox.c:413-416`); `/dev/apuext` registered in
  `mtk_apu_mdw_init()` before `/dev/apusys`; rpmsg drivers registered before
  mdla init; channels appear post-T3.
- **mblocks:** LK appends secure+aee nodes (live dt-live showed mblock-30/31);
  `mtk_apu_fw_parse_mblocks()` only logs/records (`mtk-apu-fw.c:145-184`);
  missing aee is a warning, not probe failure.
- **Order/phandles:** `/soc` is simple-bus, devices exist before
  `mtk_apusys_init`; top→rv→mdw-rpmsg→mdla registration; `mdla`
  `mediatek,apu` resolves to apusys-rv; driver-data non-NULL after rv probe.
- **DMA32/IOMMU:** 32-bit mask always accepted by `dma_direct_supported()`;
  ZONE_DMA32=y and allocations are small (config 0x250, IPI 4 KiB, MDLA
  debug ~20 KiB) [U at boot]. `apu_iommu` probes independently (0x19010000/
  0x5000, IRQ 597) with no `iommus` consumers; APU-type runtime_resume
  returns early with `m4u_dom == NULL` (`mtk_iommu.c:1689-1701`), no MMIO.
Remaining hardware risks: probe-time CE_MASK_INIT op29 SMC, DMA32 allocation,
RV33/MDLA direct-DMA acceptance at T4/T5, and the unrelated int12 panel
`vio supply` deferral (fixed only in panel/int13 DTB).

## A2.4 Exact next-boot steps / expected evidence [U]

1. Flash slot B with `out/oulu-diag-images/full-feature-int12-npufix/`
   (`boot fefbe9b3…`, `init 631bbf50…`, `vendor_boot ae4759e6…`, DTB
   `89a09236…`; SHA256SUMS `5d084165…`) after `device/oulu/verify-device.sh`
   and `sha256sum -c SHA256SUMS`, fastboot 34.0.5 only; never preloader/lk/
   vbmeta/dtbo/misc/super/userdata. Live rootfs already has matching int12
   modules `g5a0548fb9d7a`. If using active int13 instead: re-verify its
   SHA256SUMS (snapshot boot `fa0dda60…`, init `ddcbe9af…`, vendor
   `cdeeaae3…`, DTB `5004641e…`; may change) and install matching int13
   modules first.
2. After Omarchy rootfs boots, copy `out/oulu-npu-readiness/staging/` to the
   phone and run `./install-staging.sh --root / --apply --confirm XT2519V`
   (dry-run default; never creates npu-enable), `udevadm control --reload ||
   true`, then `oulu-npu-nextboot.sh --log-dir /run/omamobile-npu/logs`.
3. Expected T0/T1 PASS: full unfiltered dmesg has `mtk_apusys: MT6878
   APU/MDLA stack loaded`, `APU top mapped (13 windows), left powered off`,
   `LK mblock secure:`/`aee-coredump:`, `APU RV33 probed (left off; firmware
   LK-preloaded)`, `MDLA probed: version 0x68780305 cores 1 boot_method
   secure-default`; no `missing mbox0_irq`/probe error/`mdla … returned 517`;
   `devices_deferred` has no MDLA/APU/IOMMU entry (panel vio may remain);
   `/dev/{apusys,apuext,mdlactl}` exist (`0660 root:video` with staged rule),
   `/proc/misc` lists all 3; `apusys/info` powered=no booted=no, IRQs
   566/586/587/596, mblocks secure+aee yes, mdla version 0x68780305
   rpmsg_ready=no; `mdla/info` secure-default/valid=no/tx+rx absent;
   `aputop/status` powered=no/last_smc_ret=0; firmware size=1181632 sha
   `70da4887…` and loader --check pass.
4. Then in order: `--t2-power` (powered on/last_smc_ret 0/dmesg `APU top
   powered on`, then off/no + `APU top powered off`); `--t3-boot` (`starting
   RV33 via ATF SMC…`, `APU RV33 booted, firmware version: …`, `mdw:
   handshake…`, `mdw: rv_version=4`, `mdw: handshake done`; rpmsg channels
   apu-mdw/mdla-tx/mdla-rx; powered/booted/handshake yes); `--t4-fw-load`
   (`fw size=1181632 magic=0x58901690 segments=7 valid=1`); `--t4-handshake`
   + `--t4-mem`; `--t5-smoke` (JSON ok/stages true, mdw stats unchanged, no
   new WDT/SMMU/SError). Stop on first FAIL; T3 is one-shot and never retried
   this boot; reboot/rollback per A2.2/A2.4 on failure.

Artifacts/checksums: `out/oulu-npu-readiness/README.md`,
`out/oulu-npu-readiness/SHA256SUMS`, `out/oulu-npu-readiness/staging/`
(overlay `ee94ebfd…`, installer `b43602e9…`, owner-local manifest
`e304ba6e…`), `out/oulu-npu-readiness/validation/`, and audit files under
`out/oulu-npu-readiness/audit/` (`kernel-audit.txt`, `rootfs-audit.txt`,
`live-state-from-logs.txt`).
