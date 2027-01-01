<!-- SPDX-License-Identifier: MIT -->
# Oulu (MT6878) NPU userspace reverse engineering — stock Android → /dev/apusys → APU firmware

Status (2026-12-18, updated 2026-12-19 with OSINT cross-check):
**offline analysis only.** No phone, USB, adb, fastboot,
flash, reboot or kernel patch was touched. Extracted vendor files and scratch
work stay under `${HOME}/.cache/omamobile/npu-userspace/` (never committed). No vendor
binary or blob is copied into this repository.

Labels: **[V]** verified in the cited raw artifact (binary, disassembly,
GPL source line, manifest entry); **[I]** inference, to be confirmed on
device; **[U]** unknown / closed.

Companion docs: [`BRINGUP-READY.md`](BRINGUP-READY.md) (offline audit and
evidence), [`HARDWARE-BRINGUP.md`](HARDWARE-BRINGUP.md) (kernel/hardware
bring-up runbook), [`runtime/README.md`](runtime/README.md) (userspace runtime
and validation), and [`firmware-tools/README.md`](firmware-tools/README.md)
(firmware-side tools and segment validation); tools live in `user-tools/`
(`elf-inventory.py`, `apu-mdw-abi.h`).

**License note:** the RE below is static analysis of the owner's own stock
firmware (`vendor_a`/`system_ext_a` from the user's factory image), not of
the downloadable NeuroPilot Express SDK. That SDK archive is proprietary and
its license forbids reverse engineering/standalone redistribution; keep any
user-local host SDK download out of the repo and do not disassemble it — use
its documented compiler/API only.

## Sources and how they were read

- Stock firmware zip (read-only, owner-local):
  `~/firmware/TRAC_cid51_A171VDH.45-24_full.zip`.
  `vendor_a` (1,362,661,376 B) and `system_ext_a` (686,583,808 B) were carved
  from the super sparse chunks with the logic in
  `tools/extract-oulu-firmware` (adapted in scratch) and only the APU /
  MDLA / NeuroPilot files were extracted with `fsck.erofs --path=...`.
  Every extracted file's size/SHA-256 matches the owner-local stock manifest
  (`vendor_a.txt`, `system_ext_a.txt`; not committed).
- GPL-2.0 kernel reference: Motorola Mobility
  `kernel-kernel_device_modules-6.1`, branch `android-16-release-w1vds36h.50-38-10`
  (commit `e247395a…`), checked out read-only at
  `${HOME}/.cache/omamobile/moto-kdm61/drivers/misc/mediatek/apusys/` (see
  [`HARDWARE-BRINGUP.md`](HARDWARE-BRINGUP.md)). File paths below are relative
  to that `apusys/` directory unless stated.
- Stock DTS/DTB: `extracted_REKRN2/src_dts/mt6878.dts` and
  `extracted_REKRN2/stock/stock_dtb_at35319808_0.dts`.

---

## 0. Short version

1. **The stock userspace NPU stack is a bionic/AIDL chain, not a set of
   direct kernel ioctl wrappers in each app:** NNAPI/TFLite → NeuroPilot
   adapter/compiler/runtime (`libneuron_*`) → `libapu_mdw.so` (or AIDL server
   `APUWareApusysAidlServer`) → `ioctl()` on **`/dev/apusys`** (4 commands:
   handshake, memory, command, util; magic `'A'`, nr 32–35) plus an optional
   **`/dev/apuext`** (magic `'E'`, nr 1–2) fast-trigger path.
2. **`/dev/mdlactl` is not the active oulu path and is absent on the split
   board by default.** The stock DT binds MDLA as `"mediatek, mdla-rv"` with
   `version = <0x68780305>` (MDLA v3.5, microP). The mainline port uses the
   `mediatek,mt6878-mdla` compatible and registers `/dev/mdlactl` when the
   MDLA DT node is enabled; the split board deliberately leaves `&mdla`
   disabled until its IOMMU path is enabled, so `/dev/mdlactl` is not created
   there (and validators treat missing `mdla/info` / `mdla: not probed` as the
   expected disabled state). The GPL `mdla_cmd_data_v2_0` / `/dev/mdlactl`
   ioctl ABI is the legacy non-microP MDLA v2.0 interface (mt6877/mt8195) and
   the kernel also exposes it as a forwarding/validation path when MDLA is
   enabled; it is not how the oulu stack drives MDLA.
3. **The active MDLA command path is kernel `mdw` over rpmsg to the APU RV33
   firmware:** `/dev/apusys` command ioctl → `midware/2.0/rv/` builds a
   v4 command buffer in kernel DMA memory and sends an rpmsg message on
   channel **`apu-mdw-rpmsg`**; the RV33 firmware (`apusys.img`, LK-loaded)
   parses the buffer, runs the MDLA sub-command, and replies on the same
   endpoint. Synchronisation is a `sync_file` (dma-fence) fd returned by the
   command ioctl, polled by userspace; the firmware also sets a `cmd_done`
   word in the shared command buffer (v4).
4. **The complete `/dev/apusys` ioctl struct layouts are recovered and
   cross-checked** between GPL headers and `libapu_mdw.so` disassembly
   (`0xc0284120` handshake, `0xc0304121` mem, `0xc0984122` cmd v4,
   `0xc0204123` util; legacy cmd sizes `0xc0604122`/`0xc0784122` for older
   uapi versions). They are written in
   `packages/omamobile-device-oulu/npu/user-tools/apu-mdw-abi.h` with compile-time size checks.
5. **The closed piece is the MDLA v3.5 command/ISA stream itself.** The
   NeuroPilot adapter (`libneuron_adapter_mgvi.so`, 8.3 MB, and
   `libneuronusdk_adapter.mtk.so`, 13.7 MB) contains an MLIR-based compiler
   (`neuron::compiler`, `mlir::mdla::V3_0::*`) that turns NN models into
   compiled network/cmd buffers. GPL headers only cover the MDW/MDLA wrapper
   metadata, not the v3.5 task encoding. Capturing a compiled network buffer
   from the vendor compiler (or RE'ing the compiler output) is the critical
   path to a native Linux runtime.
6. **Nothing vendor runs unmodified on Omarchy/glibc today:** all key libs
   are Android ELF64 aarch64, API-34-note, `DT_RELR`, bionic `libc.so`/
   `libc++.so` ABI, with Android-only imports (`libbase`, `liblog`,
   `libcutils`, `libdmabufheap`, `libbinder_ndk`, `libion`, `libnativewindow`
   AHardwareBuffer) and `dlopen()` of the rest. The kernel `apusys` stack
   (power, IOMMU/APUMMU, MDW rpmsg, firmware handshake) is the other
   prerequisite; see [`HARDWARE-BRINGUP.md`](HARDWARE-BRINGUP.md) T0–T5.
7. **Public evidence agrees with the reverse-engineered chain** (public-source
   references include): Google LiteRT's
   MediaTek backend supports MT6878 (Dimensity 7300); `El-HOOT/MT6878-NPU-Pipeline`
   (MIT) AOT-compiles MobileNetV2 for MT6878 using public LiteRT +
   `ai-edge-litert-sdk-mediatek` and runs it on a rooted MT6878 phone with
   `libneuronusdk_adapter.mtk.so` (v7.2.22, older than oulu's 8.2.31);
   `Peterc3-dev/mdla-cnn-engine` drives the on-device
   `libneuron_adapter_mgvi.so` compiler from an ordinary rooted Android
   process; `KatayR/mediatek-npu-bridge` patches MIT `tflite-neuron-delegate`.
   A confined bionic chroot carrying owner-extracted vendor libs (modeled on
   the package's `runtime/omamobile-npu-chroot`) is a realistic way to run the
   vendor compiler/runtime on top of the ported mainline kernel; public Genio
   Ubuntu
   packages (`mediatek-libneuron`/`mediatek-neuron-utils` 6.0, glibc aarch64)
   provide `mdla3_player`, `apu_mdw_test`, `neuronrt`, `ncc-tflite` but target
   Genio 510/700/1200 (MDLA 2.0/3.0), not MT6878 MDLA 3.5 — useful as a
   test-harness reference only [OSINT].

---

## 1. Inventory (verified in extracted stock files)

All paths are relative to the stock partition roots (`/vendor`, `/system_ext`)
and were extracted from `vendor_a` / `system_ext_a`. `API` is the
`.note.android.ident` value (all 34); all have `DT_RELR=1`, `ANDROID_REL=0`.
`exp/imp` are dynamic-symbol counts from `user-tools/elf-inventory.py`.
Full manifests live in the extracted-stock manifests; the SHA-256 values
below are full-length.

### 1.1 `/vendor` (vendor_a)

| File | Bytes | SHA-256 | SONAME / key DT_NEEDED | exp/imp | Role |
|---|---:|---|---|---:|---|
| `bin/hw/android.hardware.neuralnetworks-shim-service-mtk` (+ `-lazy` twin) | 881056 | `0561df8e827c9bf05a7d84ea5209c38c3fb087bab318a0dcaa7fb59c815c49ed` | links `libbinder_ndk`, `libhidlbase`, `libhidlmemory`, `libnativewindow`, `libneuralnetworks_sl_driver_mtk_prebuilt.so` | 468/207 | AIDL NNAPI shim service; serves `IDevice/mtk-mdla_shim` and `IDevice/mtk-neuron_shim` (VINTF AIDL v4) |
| `lib64/APUWareApusysAidlServer.so` | 86872 | `e3f0b12eb29339632383361ab76e99fa682d863a15042ea3f75751cbd0209c4b` | links `libapu_mdw.so`, `libbinder_ndk`, `libion`, `libfmq`, `libdmabufheap`, `vendor...apuware.apusys-V3-ndk` | 90/105 | AIDL server `INeuronApusys` v3: wraps `apusysSession_*`/`apusysCmd_*` for clients without `/dev/apusys` access |
| `lib64/APUWareUtilsAidlServer.so` | 122344 | `3d4d901f9b8f168823090e0c8ff85822998457c2e230212d865f7bee67af368f` | links `libion`, `libion_mtk`, `libdmabufheap`, `libbinder_ndk`, `libgralloc_extra`, `libnativewindow` | 118/141 | AIDL `IApuwareUtils` v1: AHWB/ION sync+flush, perf locks, hw config |
| `lib64/libapusys.so` | 19464 | `0db23ebf03522aacd17529f4913d2677e8ef08509dc5c91d26f34b1625cf2375` | `libbase/liblog/libcutils/libc++/libc` | 93/5 | **stub/mort**: constructors log “LD 2.0 not support libapusys” and `abort()`; functions are stubs [V disasm at 0x3030, strings] |
| `lib64/libapu_mdw.so` | 141432 | `d8fe55bf9f1e90f576b2101613eb389e5cd514884df4ab12d85d99677fe51fa7` | `libbase/libdmabufheap/liblog/libcutils/libc++` | 319/58 | **middleware**: exports `apusysSession_*`, `apusysCmd_*`, `apusysSubCmd_*`; opens `/dev/apusys`, does ioctl/mmap/poll directly |
| `lib64/libapu_mdw_batch.so` | 10440 | `79e65684d0b6ccac3798989f9ab13520399f16a95a1950a1c7957d27feb6a49d` | needs `libapu_mdw.so` | 2/3 | adds `apusysCmd_setParams` / `apusysSubCmd_setParams` batch commands |
| `lib64/mt6878/libapudcutils.so` (symlink `lib64/libapudcutils.so`) | 112568 | `9d5b657f090733d198fc80b7107a950720b0479822e4eb7cc35e52603bf32ae4` | `libapu_mdw`, `libsync`, `libutils` | 157/102 | dlopens `libapu_mdw.so` + `libneuron_runtime.7.so`; builds `--apusys-config "{ \"p_pSession_decStr\": …"` helper (dual-session/deep-coupling use, not the main MDLA path) |
| `lib64/mt6878/libneuron_runtime.so` / `.7.so` (symlinks in `lib64/`) | 1651992 / 1579592 | `69213a5615511eee4bbba8baf8103380bb4f274b2f41359f94bfb0a12b7096f3` / `db6753f19e69648bc8a447f36878bbe36a9e894e6ea7f7dbf690c57c27b0ba72` | only `libm/libdl/libz/liblog/libc`; dlopens `libapu_mdw.so`, `libapu_mdw_batch.so` | 98/146 | **NeuroPilot runtime**: `NeuronRuntime_{create,loadNetworkFromBuffer/File,setInput,setOutput,inference,inferenceEnqueue,inferenceFenced,inferenceTrigger}` and `NeuronDLAMuxer_*`; APUSysEngine builds `apusysCmd`/`apusysCmdBuf`, calls the session API |
| `lib64/mt6878/libneuron_adapter_mgvi.so` (symlink `lib64/libneuron_adapter_mgvi.so`) | 8304752 | `db33d04f36447f4f0ac07e7895872ab08014ec8b0a69e67b838f2e15c3663b86` | only `liblog/libnativewindow/libc++/libc/libm/libdl`; dlopens `libapu_mdw.so` (+batch) and optional `libarmnn.so`/`libcmdl.so`/`libnir_neon_driver.so` | 83/346 | **NeuroPilot adapter + compiler** (MT6878 vendor build): NNAPI-style `NeuronModel_*`/`NeuronCompilation_*`/`NeuronExecution_*`; strings show MLIR `neuron::compiler`, `mlir::mdla::V3_0::*`, LLVM/clang version strings `3.8.275480`, `7.2.4`, `7.74`; GNO fusion/slicing, DW conv, DCAgent, APUSysRewritePass |
| `lib64/mt6878/libneuron_wrapper.so` (symlinks in `lib64/`) | 134528 | `275f733389aecb89cc13a3e821b806f9c213baa1f426bd6f55041ab387ce14d3` | `libapu_mdw`; dlopens newest `libneuron_runtime.so[.5/.6/.7]` | 271/25 | API version shim; forwards `NeuronRuntime_*` symbols by dlsym |
| `lib64/mt6878/libneuralnetworks_sl_driver_mtk_prebuilt.so` (symlinks in `lib64/`) | 2199584 | `0ea62b3ffe10e99c7ee038e3e1a875df70f2b74c9be574d38c1bd163ce1d1799` | links `libnativewindow`; dlopens `libneuron_adapter_mgvi.so` and/or `libneuronusdk_adapter.mtk.so` | 2174/248 | **NNAPI Support Library driver** behind the shim service: exports full `ANeuralNetworks*` + `SL_ANeuralNetworks*` API, device names `mtk-mdla`, `mtk-neuron`, `mtk-dsp`, `mtk-gpu`; env `debug.nn.enabled-devices`; maps NNAPI model to NeuronModel/Compilation/Execution; supports compiled-network cache fds |
| `lib64/mt6878/libneuron_platform.so` | 194488 | `32a1a6ebef9582de191204d89cfeb43512fc1f3aa76f0cac384f9ec3ade1bb9e` | links `libion`, `libion_mtk`, `libvpu` | 235/85 | legacy XRP / `vpu_kernel_driver` `xrp-linux-native/2.0` helpers (XrpIntrinsicExecutor, MemPool, src paths `vendor/mediatek/proprietary/ncc/neuron/proprietary/external/vpu_kernel_driver/...`); not the main MDLA path |
| `lib64/libneuron_graph_delegate.mtk.so` | 317792 | `ab6169d889bb26e9f4d4d95fa40821cfed752717cdd05cacccd6b9b400b5c48f` | `libhidlbase`, `vendor...apuware.utils@2.0`, dlopens `libneuron_adapter_mgvi.so`/`libneuron_adapter.so`/`libneuronusdk_adapter.mtk.so`, mvpu op libs | 654/118 | `ANeuroPilotGraph_*` (createFromJson, setInput/OutputDatas, run/invoke, cacheGraph) and TFLite/Graph JSON bridge (`convertJson2Graph`, `handleTFLite`) |
| `lib64/libtflite_mtk.so` / `lib64/libtflite.so` | 6262832 / 4432016 | `48040a5626608ec7db146dc25828df2138b3f4e3650b36f5e01d450e6ea66a53` / `6245be4eecf68471288dcf0d0e73cb494049e0ad332a16a1e0f34d0eba6709fc` | `libEGL/libGLESv2/libnativewindow/libdl` / TFLite deps | many | TFLite C API + NeuroPilot TFLite delegate: `ANeuroPilotTFLite_create`, `ANeuroPilotTFLiteOptions_setAccelerationMode/Name`, `setUseIon/UseAhwb/GenerateDla/...`, `ANeuroPilotTFLite_invoke`; debug props `debug.tflite.neuron.redirect_nnapi`, `debug.mtk_tflite.*` |
| `lib64/libext_tflite_c.so` | 3347512 | `520fe6198f53dc3f5d5ae0101b8a370ead2e6bc83415f5a3f68b44dd21c18b10` | API note 29, RELR=0 | 76/137 | external TFLite C shim (old API 29), separate from NPU core |
| `lib64/vendor.mediatek.hardware.apuware.apusys-V3-ndk.so` | 122920 | `ab99ca9afddb0d509d846bf4eb8166ee5e8f4ef34aed66f754a7bc6cdcf5203f` | `libbinder_ndk`, `android.hardware.common-V2-ndk` | 205/74 | AIDL NDK interface `vendor.mediatek.hardware.apuware.apusys.INeuronApusys` v3 + parcelables `APUSYS_MEMINFO_HD`, `APUSYS_CMDBUF_INFO_HD`, `APUSYS_CMD_PARAMS_HD`, `APUSYS_SUBCMD_PARAMS_HD`, runinfo structs |
| `lib64/vendor.mediatek.hardware.apuware.utils-V1-ndk.so` (+ `@2.0.so`) | 46272 (+114288) | `610350c611faa0e7adf63ad919e1d1cf67fa2adf3dc586a79c32e1411aceffa8` (+`73e11522…`) | `libbinder_ndk`, `libhidlbase`/`libutils` | — | AIDL utils interface v1 / HIDL 2.0 legacy |
| `lib64/vendor.mediatek.hardware.neuropilot.agent-V1-ndk.so` / `@1.0/@1.1/@1.2.so` | 54800 / 143208 / 97712 / 111152 | `c9db6b86…`, `1775261b…`, `25cca5f7…`, `19322b87…` | `libbinder_ndk` / `libhidlbase` | — | NeuroPilot agent interfaces (older agent service path; no agent service binary in vendor_a manifest) |
| `lib64/libneuroeara.so` | 57120 | `06897a250149c93352a684d9864fbe9e2fd8bc3dc2ae050235684a76ecd0837c` | `libbase/libcutils/liblog/libutils` | 55/46 | EARA (Energy-Aware Resource Arbiter) hints: `ANeuroEara_suggestOffload`, notify begin/end, QoS |
| `lib64/libneuropilot_hal_utils.so` | 10424 | `812494dae85fba49d72d66c66bb01c341ec865d5d3b712fe34e6e60d76169925` | `libc++` | 2/3 | tiny HAL helper |
| `etc/init/android.hardware.neuralnetworks-shim-service-mtk.rc` | 462 | `6c24a5b4cabe39d4bf847b46e564c94706f5b331be38a63f39757acd0d30a795` | — | — | starts shim service when `ro.vendor.mtk_nn_baseline_support=1`; creates `/data/vendor/nn{,/debug_plus}` |
| `etc/vintf/manifest/android.hardware.neuralnetworks-shim-service-mtk.xml` | 264 | `c7b83155f24bb6c3d23a70d9501230c7abb41fee8b35067475fd9defcd17f46a` | — | — | declares AIDL v4 `IDevice/mtk-mdla_shim` + `IDevice/mtk-neuron_shim` |
| `etc/vintf/manifest/manifest_apuware_apusys_aidl.xml` / `...utils...` | 307 / 296 | `ceb15122…` / `c0fd1c9b…` | — | — | declares `INeuronApusys/default` v3 and `IApuwareUtils/default` v1 |
| `etc/nnapi_powerhal.json` | 6115 | `ebc77a7b03388b3ae92f839a6514546bd854e8f3fcf5d91212c9ed3f9e3140ce` | — | — | MTK perf-resource boost IDs used by `libneuralnetworks_sl_driver_mtk_prebuilt` / perf HAL |
| `etc/gpuserv-default.rc` + `bin/hw/vendor.mediatek.hardware.gpuserv-service` (+ `lib64/libmtkgpuserv.so`) | 235 / 11032 / 149248 | `f7572970…` / `71485db3…` / `8e56feef…` | — | — | GPU service; present, not NPU core |

### 1.2 `/system_ext` (system_ext_a)

| File | Bytes | SHA-256 | SONAME / key DT_NEEDED | exp/imp | Role |
|---|---:|---|---|---:|---|
| `lib64/libapu_mdw_ext.mtk.so` | 51560 | `690f9fa3db5c67f40aad15b1087ffdb1404c84c2e916b8385aaae641245ea958` | `libapu_mdw_ext.mtk.so`; `libdmabufheap`, `libbase` | 13/22 | `/dev/apuext` fast-command trigger: `apuFastCmd_init/deinit/runWithId`, `mdwExtExecutor`; properties `debug.apusys.extid.enable`, `debug.apusys.loglevel` |
| `lib64/libapuwareapusys_v2.mtk.so` | 168304 | `e37138ac2e6025a2ad97d98f560f0ca4490177c5187308797f6d2581f83b0858` | `libbinder_ndk`, `libfmq`, `libdmabufheap`, `libhidlbase`, HIDL `apuware.apusys@2.0/@2.1`, NDK `apusys-V5-ndk`, `android.hidl.allocator/memory` | 202/140 | **AIDL client** exporting the same `apusysSession_*`/`apusysCmd_*`/`apusysSubCmd_*` API: gets `INeuronApusys`, creates session ids, marshals cmd/mem requests to `APUWareApusysAidlServer` over binder; `--apusys-config` cache helpers; strings show `AidlNeuronClient`, callback registration |
| `lib64/libneuronusdk_adapter.mtk.so` (SONAME `libneuronusdk_adapter.mtk.so.8`), `.9.mtk.so`, `.10.mtk.so` | 13698400 (14.7M/14.1M variants) | `6625f9acf9afea6550d6d54ea8548c1dacfcafb8bc28d8beaf83987505b2c427` | only `libnativewindow/liblog/libdl/libm/libc`; dlopens many (below) | 107/271 | **newer NeuroPilot SDK adapter/compiler** (strings: clang 17.0.2, version `8.2.31`, MLIR `neuron::compiler`/`mlir::mdla::V3_0::*`); dlopens `libapuwareapusys_v2.mtk.so`, `libapuwareutils_v2.mtk.so`, `libapuwarexrp_v2.mtk.so`, `libapuwareaiste/hmp`, `libmvpu_*`, `libtflite_mtk.so`, `libmdla_standalone*.so`, `libarmnn_ndk.mtk.so`, `libcmdl_ndk.mtk.so`, `libnir_neon_driver_ndk.mtk.so`, `libGLES_mali.so`, custom op libs `/libneuropilot_apu_custom_op_*.so` |
| `lib64/libneuronservice_adapter.mtk.so` | 266528 | `e898feef6745b12394f9d567e4ad9b181c9a271533153d2c79080840380af18b` | `libbinder_ndk`, `libhardware`, `libdmabufheap`, `vendor...neuropilot.neuronservice-V1-ndk`, `libnativewindow` | 293/124 | client for an AIDL NeuronService (interface V1-ndk; service not in vendor_a manifest): model/compilation/execution forwarding, compiled-network cache, `*libapu_mdw_ext.mtk.so` string |
| `lib64/libneuron_sys_util.mtk.so` | 52056 | `80849f238e0195d7812503a3e46d99dab29443db1059371b155056fcf34fc5bc` | `libbinder_ndk`, `...neuronservice-V1-ndk` | 12/47 | `NeuronService_getNeuronLibraryType/NeuroPilotMagicNumber/Version/queryExtension` |
| `lib64/libneuropilot_scheduling_client.mtk.so` | 68896 | `1690bb79f51beeef1a464b3a3b072164c73b1fffc3b7f68eb9fd5eb20509255f` | `libbinder_ndk`, `...neuropilot.scheduling-V1-ndk` | 6/73 | `NpuSchedulingAcquireSession/ReleaseSession/GetEffectivePriority` (global NPU scheduler client) |
| `lib64/libtflite_mtk.so` / `libtflite_mtk.mtk.so` | 7402216 / 7402280 | `3e13c000589dfcd3cda52b9595abca297291d660c696d10b58298c69ee944a7a` / `…` | `libEGL`, `libGLESv2`, `libnativewindow`, `libdl` | — | system_ext copy of NeuroPilot TFLite delegate (slightly different build; links libneuron adapters by dlopen, can redirect TFLite's NNAPI delegate) |
| `lib64/vendor.mediatek.hardware.apuware.apusys-V5-ndk.so`, `@2.0.so`, `@2.1.so` | 135272, 251824, 152096 | `d60b741c…`, `2dc8f955…`, `99bb9133…` | `libbinder_ndk` / `libhidlbase` | — | newer AIDL V5 + legacy HIDL interfaces (for `libapuwareapusys_v2`) |
| `lib64/vendor.mediatek.hardware.apuware.utils-V1-ndk.so`, `utils@2.0.so`, `xrp-V1-ndk.so`, `xrp@2.0.so`, `aiste-V1-ndk.so`, `hmp@1.0.so` | 68–202 KB | in manifest | binder/hidl | — | AIDL/HIDL utility interfaces (perf lock, AHWB sync, XRP, AISTE QoS, HMP) |
| `lib64/vendor.mediatek.hardware.neuropilot.neuronservice-V1-ndk.so`, `...scheduling-V1-ndk.so` | 135328 / 85400 | `e48b45bb…` / `ba6e4d43…` | `libbinder_ndk` | — | NeuroPilot service/scheduling AIDL interfaces |

### 1.3 Stock model/config files (metadata only; not copied)

- `vendor_a` contains **no** `.dlc`, `.tflite` or `.onnx` model; only 158
  `.bin` firmware/tuning files (26.8 MB total) outside the AI stack.
- `system_a`: 1 `.tflite` (`/system/etc/motion_predictor_model.tflite`,
  179,532 B) and 5 `.pb`; `system_ext_a`: 2 `.pb`; `product_a`: **53 `.onnx`**
  (1.82 GB total), 21 `.model` and 3,370 `.pb`. The ONNX files live under
  `/product/etc/motorola/aicore/bundles/**` and
  `/product/etc/motorola/quantum/bundles/**` (e.g.
  `globalsearchberttypejp+0.0.1.5/gsc_base_embedding_model.onnx` 142 MB,
  `quantum/bundles/latc_android_cliptext+.../latc_android_cliptext_row_text_v1.6.1.0.onnx`
  282 MB, `ms_stt_speechmodel.*` encoder/decoder/joint/lid ONNX, TTS
  `.bin` vocoders) [V manifests]. These are Motorola AiCore/Quantum app
  model bundles; whether they run on MDLA via the NNAPI shim or on CPU/GPU
  is not visible from filenames (no delegate config in the bundle JSON
  inspected).
- No NeuroPilot/Neuron APK is listed in `vendor_a`; `product_a` has
  `/product/priv-app/AiCore/AiCore.apk` (346 MB) and `AiServices`,
  `CreateWithAI`, `MotorolaIgnite` [V manifests]. The Android framework NNAPI
  runtime is in `/system/apex/com.google.android.neuralnetworks_compressed.apex`
  (5.1 MB) [V manifest]. `ro.vendor.mtk_nn_support=1`,
  `ro.vendor.mtk_nn_baseline_support=1`, `ro.vendor.mtk_nn_quant_preferred=1`,
  `ro.vendor.mtk_mvpu_support=0` [V vendor build.prop].

---

## 2. Full call chain (stock Android)

```
App / TFLite / NNAPI client
  │  NNAPI AIDL (IDevice mtk-mdla_shim / mtk-neuron_shim, AIDL v4)
  ▼
android.hardware.neuralnetworks-shim-service-mtk  (vendor/bin/hw, AIDL shim)
  │  links libneuralnetworks_sl_driver_mtk_prebuilt.so (Support Library impl)
  ▼
libneuralnetworks_sl_driver_mtk_prebuilt.so        (ANeuralNetworks* / SL_* API)
  │  dlopen: libneuron_adapter_mgvi.so  and/or  libneuronusdk_adapter.mtk.so
  │            (device names mtk-mdla, mtk-neuron, mtk-dsp, mtk-gpu)
  ├── TFLite delegate path (apps): libtflite_mtk.so (ANeuroPilotTFLite_*)
  │        or libneuron_graph_delegate.mtk.so (ANeuroPilotGraph_* / JSON/TFLite)
  ▼
NeuroPilot adapter/compiler (libneuron_adapter_mgvi.so or libneuronusdk_adapter.mtk.so)
  │  NeuronModel_* / NeuronCompilation_* / NeuronExecution_*
  │  compiler: NIR/MLIR ("neuron::compiler", mlir::mdla::V3_0) → compiled network
  │  (libneuronusdk_adapter uses AIDL client libapuwareapusys_v2.mtk.so)
  ▼
libneuron_runtime.so (.7)                          (NeuronRuntime_* / NeuronDLAMuxer_*)
  │  dlopen libapu_mdw.so (+ libapu_mdw_batch.so): APUSysEngine builds
  │  apusysCmd → apusysSubCmd (type=APUSYS_DEVICE_MDLA=2) → cmdbufs
  ├── in-process/vendor-domain: libapu_mdw.so directly
  └── app/AIDL-domain: libapuwareapusys_v2.mtk.so → binder INeuronApusys
        → APUWareApusysAidlServer.so (links libapu_mdw.so)
  ▼
libapu_mdw.so   (apusysSession_* / apusysCmd_* / apusysSubCmd_*)
  │  open("/dev/apusys", 0x101002) + ioctl/mmap/poll
  │  optional libapu_mdw_ext.mtk.so: open("/dev/apuext") fast trigger
  ▼
Kernel: apusys.ko — core/apusys_core.c, midware/2.0 (mdw_ioctl.c, mdw_hs.c,
        mdw_mem.c, mdw_mem_dma.c, mdw_cmd.c) + midware/2.0/rv/*
  │  /dev/apusys ioctls (nr 32–35), /dev/apuext (nr 1–2)
  │  MDW driver mode on this SoC: MDW_DRIVER_TYPE_RPMSG (mdw_rv_set_func, uapi_ver=4)
  ▼
rpmsg channel "apu-mdw-rpmsg"  (DT child of apusys-rv@190e1000; firmware announces)
  │  kernel ↔ RV33 APU firmware (apusys.img, LK-loaded; FreeRTOS)
  ▼
APU RV33 firmware: MDW server + task scheduler → MDLA v3.5 (microP) hardware
  (mdla-rv kernel driver exposes only debugfs/IPI helpers, no command path)
```

Notes:

- `libapusys.so` is a dead stub for this platform ('LD 2.0 not support
  libapusys'); the real API is `libapu_mdw.so`'s `apusysSession_*` and
  `apusysCmd_*` [V: strings + constructors at 0x3030/0x32b0 log and abort].
- `libneuron_platform.so` (`xrp-linux-native/2.0`, `libion`, `libvpu`,
  `XrpVpuStream`, `XrpIntrinsicExecutor`) is the old XRP/VPU/ION path, not
  used by MDLA v3.5 on oulu (MVPU is disabled at framework level) [V strings].
- `libapudcutils.so` is an auxiliary helper (`libapu_mdw` + `libneuron_runtime.7`,
  strings `--apusys-config "{ \"p_pSession_decStr\": "` and
  `apusys-config` JSON schema in `libneuron_runtime`, DLB config); exact
  caller not found in stock services, treat as optional DC/dual-session path [U].

---

## 3. Kernel UAPI: `/dev/apusys` and `/dev/apuext`

The kernel side is GPL-2.0 (`midware/2.0/mdw_ioctl.c`, `mdw_ioctl.h`,
`mdw_hs.c`, `mdw_mem.c`, `mdw_mem_dma.c`, `mdw_cmd.c`, `mdw_util.c`,
`ext/mdw_ext_*.c`). `libapu_mdw.so` disassembly matches these layouts.

### 3.1 Device nodes and ioctl words

`mdw_ioctl()` checks `_IOC_NR(cmd)` in 32..35 for the fast reject, then
**switches on the full 32-bit `cmd` word** (including the size field), so
the userspace and kernel headers must agree on struct size [V
`midware/2.0/mdw_ioctl.c:13-67`]. On oulu the kernel MDW is the RPMSG driver
(`mdw_rv_set_func` sets `mdev->uapi_ver = 4`, `midware/2.0/rv/mdw_rv.c:191`).

| Node | ioctl word | `_IOWR` type/nr/size | Handler | libapu_mdw call site (disasm) |
|---|---|---|---|---|
| `/dev/apusys` | `0xc0284120` | `'A'`(0x41), 32, 40 (0x28) | handshake | `apusysExecutor::getVersion` 0x1565c/0x1567c; queries |
| `/dev/apusys` | `0xc0304121` | `'A'`, 33, 48 (0x30) | memory (alloc/map/unmap) | v4 `memAlloc` 0x1f140, `memMapDeviceVa` 0x1f3f4, `memImportWithFlag` 0x1f700 |
| `/dev/apusys` | `0xc0984122` | `'A'`, 34, 152 (0x98) | command (uapi v4) | v4 `apusysCmd_v4::submit` 0x1daf8 |
| `/dev/apusys` | `0xc0604122` / `0xc0784122` | `'A'`, 34, 0x60 / 0x78 | command v2 / v3 (older uapi) | `apusysCmd_v2::submit` 0x17638 (0x60, 96 B); `apusysCmd_v3::submit` 0x1b67c (0x78, 120 B) |
| `/dev/apusys` | `0xc0204123` | `'A'`, 35, 32 (0x20) | util (set_power / ucmd / info) | v4 `submit` 0x1cc48, `sendUserCmd` via util; other sites 0x1b67c? no, util at 0x1e? [V multiple call sites] |
| `/dev/apusys` | `0xc0284100` | `'A'`, 0, 40 | **not implemented** in current GPL mdw (returns `-ENOTTY`) | `getVersion` probes it first at 0x1565c; falls back to `0xc0284120` at 0x1567c [V] |
| `/dev/apuext` | `0xc0204501` | `'E'`(0x45), 1, 32 | `mdw_ext_hs_ioctl` (version) | `libapu_mdw_ext` HS path (ioctl 1; code opens `/dev/apuext`) |
| `/dev/apuext` | `0xc0204502` | `'E'`, 2, 32 | `mdw_ext_cmd_ioctl` (trigger ext_id) | `mdwExtExecutor::runWithId` 0x4148 |

`open("/dev/apusys", 0x101002)` is seen in `apusysSession_createInstance`
(0x12b10; flags include `O_RDWR|O_CLOEXEC` plus sync/largefile bits on
Android). `libapu_mdw_ext.mtk.so` opens `/dev/apuext` in `apuFastCmd_init`
(0x44d0, 0x10001000) and checks `debug.apusys.extid.enable`.

`getVersion()` probe: the first ioctl `0xc0284100` writes a 0x28-byte struct
with dword at offset 0x0c = 1; on success it reads dword at 0x1c and returns
1 if bit0 set else 0 (or logs); on failure (expected on this kernel) it
calls `0xc0284120` with `op=MDW_HS_BASIC(0)`, reads `out.basic.version`
(offset 0), and returns `version < 3 ? 2 : version` [V 0x15610–0x15790].
The session then dispatches an executor object by version: base v0
(0x48 bytes), v1 (0x110), v2/v3/v4 (0xc8 each); v4 is selected for uapi 4
(alloc at 0xf3b8, ctor `apusysExecutor_v4` 0x1ee30).

### 3.2 Handshake (ioctl 32, 40-byte union) — [V GPL `mdw_hs.c` + lib offsets]

| Field | Offset | Size | Meaning |
|---|---:|---:|---|
| `in.op` | 0x00 | 4 | 0 BASIC, 1 DEV, 2 MEM |
| `in.flags` | 0x08 | 8 | currently 0 |
| `in.dev.type` / `in.mem.type` | 0x10 | 4 | input type for op 1/2 |
| `out.basic.version` | 0x00 | 8 | kernel MDW uapi version (`4` for RPMSG/RV driver) |
| `out.basic.dev_bitmask` | 0x08 | 8 | firmware-reported device mask (bit 2 = MDLA, 6 = MVPU, 3/4 = VPU/EDMA, ...) |
| `out.basic.mem_bitmask` | 0x10 | 8 | firmware-reported memory types |
| `out.basic.flags` | 0x18 | 8 | 0 |
| `out.basic.meta_size` | 0x20 | 4 | 32 |
| `out.dev.type` | 0x00 | 4 | echoed type |
| `out.dev.num` | 0x04 | 4 | number of cores for that device |
| `out.dev.meta[32]` | 0x08 | 32 | opaque device metadata |
| `out.mem.type` | 0x00 | 4 | echoed type |
| `out.mem.start` | 0x08 | 8 | only VLM has a device-side VA |
| `out.mem.size` | 0x10 | 4 | size of that memory region |

`APUSYS_DEVICE_*` enum (`include/apusys_device.h`): NONE=0, SAMPLE=1,
MDLA=2, VPU=3, EDMA=4, EDMA_LITE=5, MVPU=6, UP=7, APS=8; RT aliases start 32.
`MDW_MEM_TYPE_*`: MAIN=0, VLM=1, LOCAL=2, SYSTEM=3, SYSTEM_ISP=4,
SYSTEM_APU=5.

### 3.3 Memory (ioctl 33, union 0x30) — [V GPL `mdw_mem.c`, `mdw_mem_dma.c` + disasm]

| Op | Input fields (after op@0, flags@8) | Output (same buffer @0) |
|---|---|---|
| 0 ALLOC | `alloc.type`@0x10, `size`@0x14, `align`@0x18, `flags`@0x20 | `out.alloc.handle`@0 = **dma-buf fd** (u64) |
| 1 FREE | vendor stock: unsupported (`-EINVAL`); paired mainline kernel: implemented, returns 0 (close the dma-buf fd to release) | — |
| 2 MAP | `map.handle`@0x10 (dma-buf fd), `map.size`@0x18, `map.flags`@0x20, `reserved`@0x28 | `out.map.type`@0, `out.map.device_va`@0x08 (firmware IOVA) |
| 3 UNMAP | `unmap.handle`@0x10 (fd) | — |
| 4/5 FLUSH/INVALIDATE | vendor stock: unsupported by mdw ioctl (`-EINVAL`); paired mainline kernel: implemented (flush/invalidate ioctl, 0). Lib does `DMA_BUF_IOCTL_SYNC` (`0x40086200`) itself | — |

- Flags: bit0 `CACHEABLE`, bit1 `32BIT`, bit2 `HIGHADDR`.
- Kernel `mdw_mem_alloc()` (for `alloc`) allocates an internal dma-buf via
  `mdw_mem_dma_allocate()` (coherent/vmap sg table exported as dma-buf,
  `mdw_mem_dma.c`), returns its fd in `out.alloc.handle`. For `map`, it does
  `dma_buf_get(fd)` and maps the sg table into the APU device (IOMMU or
  direct 32/34-bit DMA), returning the device VA (`mdw_mem.c:738-812`).
- `libapu_mdw` v4 `memAlloc(size w1, align w2, type w3, flags x4)` at
  0x1f0b0: fills `alloc.type=w3, size=w1, align=w2, flags=x4`, calls
  `0xc0304121`; reads returned fd at arg+0; for type 0 (MAIN) `mmap(NULL,
  size, PROT_READ|PROT_WRITE, MAP_SHARED, fd, 0)` (0x1f254); for non-MAIN
  (VLM) it allocates only a 0x20-byte info object and relies on
  `HS MEM` to get the VLM start VA. Stores `{fd, size, align, type, flags}`
  in the 0x28-byte `apusysMem` object.
- `memImportWithFlag(fd w1, size w2, flags x3, reserved x4)` at 0x1f670:
  `dup(fd)`, sets fdsan tag, calls `MAP` (op 2, handle=dup fd, size, flags,
  reserved). On failure calls `UNMAP` (op 3) with the dup fd. On success
  builds `apusysMem` with `fd=dup`, `device_va=out.map.device_va`,
  `type=out.map.type` and mmaps when type==0. On unimport, it calls `UNMAP`
  and closes the dup fd. `memMapDeviceVa` at 0x1f350 passes map.flags 2 or 4
  depending on the saved memory flag (`32BIT` vs `HIGHADDR`).
- `free` (userspace): `memFree` calls kernel `UNMAP` (for imported) or
  `FREE`/close for allocated? The vendor GPL snapshot `mdw_mem_ioctl`
  explicitly returns `-EINVAL` for `MDW_MEM_IOCTL_FREE`, while the paired
  mainline kernel implements FREE (returns 0) and FLUSH/INVALIDATE.
  `mdw_mem_mpriv_release` releases the invokes on close, and userspace closes
  the dma-buf fd (lib calls `munmap`/close + `MEM UNMAP`). **Kernel memory
  lifetime ends when the session fd closes.**
- Cache coherency: userspace issues `DMA_BUF_IOCTL_SYNC` (`0x40086200`,
  `_IOW('b',0,struct dma_buf_sync)` size 8; `0x40086201` is
  `DMA_BUF_IOCTL_SET_NAME`) in `namingBuffer`/flush paths
  (0x102d4); kernel MDW flushes/invalidates its own RV command buffer with
  `dma_buf_end_cpu_access`/`begin_cpu_access` (`mdw_mem.c:665-700`). No ION
  in this path; ION/AHardwareBuffer are used in the upper Android layers
  (`APUWareUtilsAidlServer` `/dev/ion`, `libion_mtk`, `libdmabufheap`,
  `libnativewindow`), which ultimately hand a **dma-buf fd** down to
  `memImport`/`MAP`.

### 3.4 Command (ioctl 34, union 0x98 for v4) — [V GPL `mdw_ioctl.h`, `mdw_cmd.c` + disasm]

`libapu_mdw` v4 `apusysCmd_v4::submit(fence_fd, op)` at 0x1d6e0 builds the
argument block at `sp+0xa0` (verified offsets in `apu-mdw-abi.h`):

| Field | Offset | Notes |
|---|---:|---|
| `in.op` | 0x00 | 0 RUN, 1 RUN_STALE, 2 DEL, 3 ENQ (lib arg2) |
| `in.reserved` | 0x08 | 0 |
| `in.id` | 0x10 | input for STALE/DEL; output command id for RUN/ENQ |
| `exec.uid` | 0x18 | lib passes the `apusysCmd` object pointer (history key) |
| `exec.priority`..`exec.hardlimit` | 0x20/0x24 | from cmd params |
| `exec.softlimit`..`exec.power_etime` | 0x28..0x3c | power policy/dtime/etime values |
| `exec.app_type`, `exec.flags` | 0x40, 0x44 | flags=0 in lib |
| `exec.num_subcmds` | 0x48 | ≤ 64 (`MDW_SUBCMD_MAX`) |
| `exec.subcmd_infos` | 0x50 | **userspace pointer** to `mdw_subcmd_info[]` (kernel `copy_from_user`) |
| `exec.adj_matrix` | 0x58 | userspace pointer to `uint8_t[num_subcmds²]` |
| `exec.fence` | 0x60 | input wait `sync_file` fd (lib arg1, `-1` = none) |
| `exec.exec_infos` | 0x68 | MDW **memory handle** for `mdw_cmd_exec_info`/per-subcmd results (lib calls `memGetInfoFromHostPtr(..., type=2)`) |
| `exec.num_links` | 0x70 | links count |
| `exec.links` | 0x78 | userspace pointer to `mdw_subcmd_link_v1[]` |
| `exec.inference_ms`, `tolerance_ms` | 0x80, 0x84 | history/scheduling |
| `exec.is_dtime_set` | 0x88 | u64 |
| `exec.u_pid` | 0x90 | u32 process id (for `/dev/apuext` owner check) |
| `out.id` | 0x00 | assigned command id (1..64) |
| `out.fence` | 0x08 | **returned sync_file fd** (dma-fence) signalling completion |
| `out.cmd_done_usr` | 0x10 | `cmd_state` (0 init, 1 done) |
| `out.ext_id` | 0x18 | 64-bit ext id for `/dev/apuext` fast trigger |

Sub-structs: `mdw_subcmd_info` 0x50 B (type @0, 16 u32 params through
`trigger_type`@0x3c, `num_cmdbufs`@0x40, `cmdbufs` pointer@0x48);
`mdw_subcmd_cmdbuf` 0x18 B (`handle` u64@0, `size`@8, `align`@0xc,
`direction`@0x10: 0 bidirectional, 1 IN, 2 OUT); `mdw_subcmd_link_v1` 0x28 B;
`mdw_subcmd_exec_info` 0x2c B; `mdw_cmd_exec_info` 0x20 B (`sc_rets`,
`ret`, `total_us`, `inference_id`). `libapu_mdw_batch.so` only adds
`apusysCmd_setParams`/`apusysSubCmd_setParams` batching of `setParam`.

Kernel behavior (`mdw_cmd_ioctl_run`, `mdw_cmd.c:1645-1820`):

- RUN creates (or reuses stale) `struct mdw_cmd`, copies subcmds/adj
  matrix/links from userspace, validates buffers via the registered device
  (`APUSYS_CMD_VALIDATE`, not used by mdw_rv which registers no devices),
  allocates a dma-fence `sync_file`, and either waits on the input fence
  (`sync_file_get_fence(exec.fence)`) in a workqueue or runs immediately.
- Returns `out.fence` (fd) immediately for async; `out.id`; `out.ext_id`.
- ENQ creates the cmd, returns `id` and echoes the input fence without
  running (used with `/dev/apuext` or cached-run flows).
- DEL removes by `in.id`.
- Completion: firmware reply → `mdw_rv_ipi_cmplt_cmd` maps status to
  `-EBUSY`/`-EREMOTEIO`/`-ETIME`, `mdw_cmd_complete` signals the fence and
  sets `cmd_state=MDW_PERF_CMD_DONE(1)`.
- `mdw_util_ioctl` (nr 35): SETPOWER → `dev_funcs->set_power` (mdw_rv
  returns `-EINVAL`), UCMD → `dev_funcs->ucmd` (mdw_rv returns `-EINVAL`),
  INFO → power policy query (only PERFORMANCE triggers `pb_get`).
- `libapu_mdw` wait path (`apusysCmd_v4::wait` 0x1e360 / `run` 0x1e720):
  takes the returned fence fd, `poll()`s it with 30,000 ms timeout
  (0x7530, seen at 0x1e458), then closes the fd. `runFence` (0x1ed00)
  calls submit with a caller-provided wait fence and waits.

### 3.5 `/dev/apuext` (fast trigger) — [V GPL `ext/mdw_ext_*.c`, disasm]

- Misc device name `apuext`, fops: ioctl nr 1/2, `_IOWR('E',1,0x20)`,
  `_IOWR('E',2,0x20)`; `mdw_ext_ioctl` also switches on the full `cmd`.
- HS (nr 1): `in.op` is `MDW_EXT_HS_TYPE_VERSION(0)`, returns `out0`.
- CMD (nr 2): `in.ext_id` is the `out.ext_id` returned by the normal
  `/dev/apusys` cmd ioctl. Kernel looks up the remembered cmd, checks
  `c->u_pid == task_tgid_nr(current)`, re-runs it as `RUN_STALE`, and
  returns `out.fence` + `out.u_done` (`cmd_done_usr`).
- Userspace `libapu_mdw_ext.mtk.so`: `apuFastCmd_init(&handle)` opens
  `/dev/apuext`; `apuFastCmd_runWithId(handle, ext_id, wait_ms, ...)`
  issues `0xc0204502`, logs `extId(0x%llx) reserve(...) wait(.../...)
  userDone(...) fence(...)`, then `poll()`s the fence. Controlled by
  `debug.apusys.extid.enable`; used by the AIDL/ext fast-command path
  (`cmd_cachedAndRunWithTypeExt` in the AIDL interface).

### 3.6 `/dev/mdlactl` (legacy; only probed when the MDLA DT node is enabled)

- GPL `mdla/common/mdla_ioctl.h` defines `IOC_MDLA 0x1d`: `IOCTL_MALLOC(0)`,
  `FREE(1)`, `RUN_CMD_SYNC(2)`, `RUN_CMD_ASYNC(3)`, `WAIT_CMD(4)`,
  PERF 5–14, ION_KMAP/KUNMAP 15/16, SET_POWER 17, EARA/POWER_HAL lock 18–21,
  `IOCTL_CONFIG(64)`. Structs `ioctl_run_cmd` (contains dmabuf/ION fd,
  MVA, offset/count), `ioctl_wait_cmd`, `ioctl_run_cmd_sync`.
- On non-microP MDLA v2.0 platforms (`mediatek,mt6877-mdla`, `mt8195-mdla`)
  this ioctl drives `mdla_cmd_run_sync_v2_0` which reads the command buffer
  via `mdla_run_cmd {offset_code_buf, size, mva, offset, count, id}` and
  programs MDLA HW registers (`mdla_v2_0.c`).
- On stock oulu's `"mediatek, mdla-rv"` (`mdla_plat_driver.c` `rv_drv` has
  `CFG_MICRO_P_SUPPORT`), `mdla_util_plat_init()` returns 1 when
  `mdla_plat_micro_p_support()` is true (`mdla_util.c:43-57`) and
  `mdla_probe()` returns without registering an `apusys_device`. The mainline
  oulu driver instead registers `/dev/mdlactl` for its
  `mediatek,mt6878-mdla` node when enabled; the split board leaves the MDLA
  node disabled, so `/dev/mdlactl` is absent by default. The verified active
  oulu execution path is `/dev/apusys` + `/dev/apuext` (MDW over rpmsg);
  `/dev/mdlactl` is legacy/forwarding only.
- oulu MDLA is driven through MDW: `mdw` dispatches subcmd type
  `APUSYS_DEVICE_MDLA=2` in the firmware command buffer over
  `apu-mdw-rpmsg` (the kernel MDLA driver also provides `mdla-tx-rpmsg` /
  `mdla-rx-rpmsg` debug/IPI channels; see §5).

---

## 4. Kernel ↔ APU RV33 firmware: MDW rpmsg protocol (uapi v4)

GPL source: `midware/2.0/rv/{mdw_rv.c,mdw_rv_dev.c,mdw_rv_cmd_v4.c,mdw_rv_msg.h}`.
Stock DT: `apusys-rv@190e1000` has child `apu-mdw-rpmsg`
(`compatible = "mediatek,apu-mdw-rpmsg"`, `mtk,rpmsg-name =
"apu-mdw-rpmsg"`) and firmware announces it via the tinysys rpmsg NS
mechanism. `mdw_rpmsg_probe` sets `MDW_DRIVER_TYPE_RPMSG`; `mdw_rv_set_func`
installs `mdw_rv_func` and **`uapi_ver = 4`**; `mdw_rv_dev_init()` creates an
endpoint on `apu-mdw-rpmsg`, allocates `struct mdw_stat` coherent buffer
(32-bit `dma_alloc_coherent`) and runs the handshake workqueue.

### 4.1 `mdw_ipi_msg` wire format

`struct mdw_ipi_msg` is `__attribute__((packed))`, size **0x48 (72 bytes)**
on aarch64 (checked in `apu-mdw-abi.h`): `u64 sync_id` @0, `u32 id` @8,
`i32 ret` @12, union @16 (largest = `mdw_ipi_handshake` 0x38 B).

| id | Name | Union | Direction |
|---:|---|---|---|
| 0 | `MDW_IPI_NONE` | — | — |
| 1 | `MDW_IPI_APU_CMD` | `mdw_ipi_apu_cmd {u64 start_ts_ns; u64 iova; u32 size;}` (0x14 packed) | kernel → FW; FW replies with same `sync_id`, `ret` |
| 2 | `MDW_IPI_HANDSHAKE` | `mdw_ipi_handshake` (0x38, see below) | kernel → FW request, FW reply |
| 3 | `MDW_IPI_PARAM` | `{u32 type; u32 dir; u32 value;}` | get/set firmware params |
| 4..0x1f | reserved (`MDW_IPI_MAX=0x20`) | — | — |

Status codes (`ret` in reply): 0 OK, 1 BUSY → `-EBUSY`, 2 ERR →
`-EREMOTEIO`, 3 TIMEOUT → `-ETIME`, 4 ABORT → (other). Unknown errors are
logged; timeout waiting for a response is 10 s
(`MDW_CMD_IPI_TIMEOUT = 10*1000 ms`); send retries on `-EBUSY/-EAGAIN` with
backoff up to 100 attempts.

`sync_id` is simply the kernel virtual address of the pending `s_msg`
(`(uint64_t)s_msg`) used as a correlation cookie.

### 4.2 Handshake (`id=2`, `h_id` 0..3)

Kernel `mdw_rv_dev_handshake()` runs once on probe (`mdw_rv_dev.c:520-620`):

1. **BASIC_INFO** (`h_id=0`): request carries `stat_iova` (32-bit coherent
   stat buffer) and `stat_size = sizeof(struct mdw_stat)`; reply fills
   `magic`, `version` (rv_version), `dev_bmp`, `mem_bmp`,
   `stat_iova`, `stat_size`, `power_gain_time`. Kernel copies
   `dev_bmp`/`mem_bmp` and sets `mdev->power_gain_time_us`.
2. **DEV_NUM** (`h_id=1`) for each set bit in `dev_bmp`: `h.dev.type = type`;
   reply gives `num` (cores) and 32-byte `meta[]` (stored in
   `mrdev->meta_data[type]`).
3. **MEM_INFO** (`h_id=3`) for each set bit in `mem_bmp`: `h.mem.type = type`;
   reply gives `start` + `size` (only VLM's `start` is stored as
   `minfos[VLM].device_va`).
4. Chooses cmd codec by `rv_version`: `<2` → v2, `==3` → v3, else **v4**
   (also `mdw.h: MDW_POLL_TIMEOUT=4000 us`, poll interval 1 us).

`struct mdw_stat`: `u32 task_num[APUSYS_DEVICE_LAST][MDW_QUEUE_MAX]` +
`u32 task_loading[...][MDW_QUEUE_MAX][2]` — firmware writes it into the
kernel DMA buffer for `get_param` queries. (The exact `magic` value and
`power_gain_time` value come from firmware; not in the GPL tree [U].)

### 4.3 Per-command buffer (v4) built by the kernel

`mdw_rv_cmd_create()` (`rv/mdw_rv_cmd_v4.c`) allocates a command buffer from
`mpriv->cmd_buf_pool` (`MDW_MEM_TYPE_MAIN`, 4 MiB chunks, 32-bit) and packs:

| Region | Offset / size | Notes |
|---|---|---|
| `mdw_rv_msg_cmd_v4` | 0x00, **0x70 B packed** (112) | see fields below |
| alignment | align 16 | `MDW_DEFAULT_ALIGN=16` |
| adjacency matrix | `num_subcmds * num_subcmds` bytes | copied from `exec.adj_matrix` |
| align 16 | | |
| `mdw_rv_msg_sc_v4[]` | `num_subcmds * 0x4c` (76) | subcmd types/params |
| align 16 | | |
| `mdw_rv_msg_cb_v4[]` | `num_cmdbufs * 0x0c` (12) | `{u64 device_va; u32 size}` per cmdbuf |
| align 16 | | |
| `mdw_rv_msg_ammu_v4` | 12 B | `{u32 cb_head_device_va; u32 table_head_device_va; u32 table_size}` |
| exec infos | `exec_infos.size` | copied/cleared; firmware writes results |
| links (if any) | `num_links * 0x24` (36) | `{producer_idx,consumer_idx,vid,va,x,y}` packed |

`mdw_rv_msg_cmd_v4` (`0x70` bytes, packed; offsets):
`session_id`@0x00 (kernel `mpriv` pointer), `cmd_id`@0x08 (kernel cmd pointer
`c->kid`), `inference_id`@0x10, `pid`@0x18, `tgid`@0x1c, `priority`@0x20,
`hardlimit`@0x24, `softlimit`@0x28, `fastmem_ms`@0x2c, `power_plcy`@0x30,
`power_dtime`@0x34, `power_etime`@0x38, `app_type`@0x3c, `num_subcmds`@0x40,
`subcmds_offset`@0x44, `num_cmdbufs`@0x48, `cmdbuf_infos_offset`@0x4c,
`apummu_tbl_infos_offset`@0x50, `adj_matrix_offset`@0x54,
`exec_infos_offset`@0x58, `num_links`@0x5c, `link_offset`@0x60,
`inference_ms`@0x64, `tolerance_ms`@0x68, **`cmd_done`@0x6c** (kernel zeroes
it; firmware sets non-zero when finished).

`mdw_rv_msg_sc_v4` (0x4c B): `type`@0x00, `suggest_time`@0x04,
`vlm_usage`@0x08, `vlm_ctx_id`@0x0c, `vlm_force`@0x10, `boost`@0x14,
`turbo_boost`@0x18, `min_boost`@0x1c, `max_boost`@0x20, `hse_en`@0x24,
`driver_time`@0x28, `ip_time`@0x2c, `bw`@0x30, `pack_id`@0x34,
`affinity`@0x38, `trigger_type`@0x3c, `cmdbuf_start_idx`@0x40,
`num_cmdbufs`@0x44, `history_ip_time`@0x48. (v3 lacks `power_etime`,
`inference_id`, `apummu_tbl_infos_offset`, `trigger_type`,
`history_ip_time`, `cmd_done`; v2 is older still — 0xc060 cmd size.)

### 4.4 Run and completion

1. Kernel fills the buffer, flushes cache, sets `s_msg.msg.id=1`,
   `iova = rc->cb->device_va`, `size = rc->cb->size`, `start_ts_ns`,
   `sync_id`. It calls `mdw_rv_dev_power_onoff(ON)` (rpmsg_sendto with
   `len=1, dst=0`) then `rpmsg_send(ept, &msg, sizeof(msg)=0x48)`.
2. Firmware processes MDW command (`APUSYS_DEVICE_MDLA=2` subcmd for MDLA),
   replies on `apu-mdw-rpmsg` with the same `sync_id` and `ret` status;
   `mdw_rv_callback` matches the pending msg, copies reply, completes.
3. On reply, `mdw_rv_ipi_cmplt_cmd` maps status, and `mdw_cmd_complete`
   signals the sync_file fence, decrements power budget and sets
   `cmd_state=DONE`. The v4 path also polls `rmc->cmd_done` (1 µs steps,
   4000 µs budget) for completion; kernel checks
   `rmc->exec_infos_offset + c->exec_infos->size` or link end matches
   `rc->cb->size`, invalidates the cache and copies exec infos back to user
   memory (`mdw_rv_cmd_cp_execinfo`).
4. Power: fast power on/off uses `rpmsg_sendto(endpoint, NULL, len, dst)`
   with `len=1,dst=0` (on) and `len=0,dst=1` (off); `-EOPNOTSUPP` means the
   firmware doesn't support the fast path (kernel falls back to normal).
   A delayed power-off workqueue/timer uses `power_dtime`/`power_gain`.
5. If the firmware reports a timeout (`type1=MDLA_IPI_MICROP_MSG_TIMEOUT`
   on the MDLA rpmsg channels), kernel logs an AEE warning.

---

## 5. `mdla-rv` microP driver and MDLA v3.5 specifics

- Stock DT (`mt6878.dts:3461-3469`, DTB identical at 3074-3082):
  `compatible = "mediatek, mdla-rv"` (note the space after the comma is
  part of both DT and GPL match table), `core-num=<1>`,
  `version=<0x68780305>`, `iommus=<&apu_iommu0 M4U_L42_APU_CODE>`, 4 GB
  dma-ranges. **No `boot-method` property** (also absent from stock DTB).
- `mdla_probe()` checks `mdla_pwr_apusys_disabled()` then
  `mdla_util_plat_init()`; `mdla_plat_init` selects `rv_drv` with
  `sw_cfg = BIT(CFG_MICRO_P_SUPPORT)`, `profile_ver = PROF_NONE`, and calls
  `mdla_rv_init`. `mdla_util_plat_init` returns 1 when `micro_p_en` is set,
  so the stock microP probe returns before the legacy command setup. In the
  mainline split port the MDLA node uses `mediatek,mt6878-mdla` and is left
  disabled on the board; when enabled it registers `/dev/mdlactl`, but the
  active command path remains `/dev/apusys` MDW over rpmsg [V GPL
  `mdla_platform.c`, `mdla_util.c`, `mdla_driver.c`].
- `mdla_rv_init` allocates coherent cfg0 (0x400)/cfg1 (0xFF00), calls
  `mdla_plat_load_data()`; with no `boot-method` DT property it returns
  -1 and leaves `cfg0=cfg1=0`, so `mdla_plat_send_addr_info()` never sends
  address IPIs (`if (cfg0 && cfg1)`). The firmware arrays in
  `platform/rv/mdla_cfg_data.h` (`cfg_init` is RISC-V code; `cfg_main_section`
  maps sections e.g. `cfg_19000000`) are GPL-embedded microP firmware, but
  the stock DT path does not load them [V source]. Flag to verify on a
  real stock device whether a bootloader fixup adds `boot-method` or whether
  this driver is intentionally a stub on this DT [U].
- `mdla-tx-rpmsg` / `mdla-rx-rpmsg` drivers (`utilities/mdla_ipi.c`) exchange
  16-byte `struct mdla_ipi_data { u32 type0; u16 type1; u16 dir; u64 data; }`
  messages. `type0` enum: PWR_TIME=0, TIMEOUT=1, ULOG=2, TRACE_ENABLE=3,
  CMD_CHECK=4, PREEMPT_CNT=5, PMU_COUNT=6, ADDR=7, PROFILE_EN=8,
  FORCE_PWR_ON=9, DUMP_CMDBUF_EN=10, INFO=11, MICROP_MSG=12 (uP→kernel:
  type1 0=TIMEOUT, 1=DBG_INFO), PLAT=13, HALT_STA=14. `type1` for ADDR:
  BOOT=0, MAIN=1, DBG_DATA=2, BACKUP_DATA=3, RV_DATA=4, *_SZ=5..9.
  `dir`: 0 READ, 1 WRITE. The driver only uses this for debugfs knobs;
  command execution is not here.
- **Conclusion [I, high confidence]:** on oulu the MDLA v3.5 task execution
  is performed by the APU RV33 firmware's MDW server (the same `apusys.img`
  image that hosts the `apu-mdw-rpmsg` channel). The GPL tree's
  `interface/mdla_cmd_data_v2_0.h` describes only the older v2.0
  `mdla_run_cmd` metadata (`offset_code_buf, reserved, size, mva, offset,
  count, id`) and the per-instruction MDLA command buffer encoding is not in
  GPL headers (only register headers `mdla_hw_reg_v2_0.h`, `mdla_hw_cmde_v2_0.h`,
  `mdla_hw_apu_dla_v2_0.h` exist for the old register-driven MDLA; v3.5
  microP opcodes are closed [U]). A real MDLA test therefore needs either a
  vendor-compiled command buffer or RE of the v3.5 ISA/firmware.

---

## 6. AIDL/HIDL wrappers and upper layers

- **AIDL server** `APUWareApusysAidlServer.so` (`vendor/lib64`) registers
  `vendor.mediatek.hardware.apuware.apusys.INeuronApusys/default` (v3,
  manifest `manifest_apuware_apusys_aidl.xml`). It links `libapu_mdw.so`
  directly and exposes per-client id translation: `generateApusysId`,
  `generateApusysMemId`, `generateApusysCmdId`, `generateApusysSubCmdId`,
  `getApusysSession/Mem/Cmd/SubCmd`, `erase*`, plus `setCallback`,
  `session_createInstance/deleteInstance/queryInfo/queryDeviceNum/memAlloc/
  memAllocWithName/memFree/memImport/memImportWithFlag/memUnImport/memFlush/
  memInvalidate/memGetInfoFromHostPtr/memSetParamViaHostPtr/
  memGetFdFromHostPtr/queryDeviceMetaData`, `cmdBufAlloc/Free/WithName`,
  `cmd_createSubcmd`, `cmd_setParam(s)`, `cmd_build/run/runAsync/runFence/
  runWithType/wait`, `cmd_cachedAndRun(WithType/Ext)`, dependency setters,
  `cmd_getRunInfo(s)`/`subCmd_getRunInfo(s)`. `APUWARE` fd/handle lifetime is
  tracked per calling PID; on binder death it releases the session.
- **AIDL client** `libapuwareapusys_v2.mtk.so` (`system_ext/lib64`) exports the
  same C API names as `libapu_mdw.so` (`apusysSession_*`, `apusysCmd_*`,
  `apusysSubCmd_*`, plus V1 variants `memAllocV1/memImportV1`) and translates
  each call into an `INeuronApusys` binder transaction; it binds HIDL
  `@2.0/@2.1` and AIDL V5 interfaces depending on service version
  (`AidlNeuronClient` log strings, `get aidl version`, `INeuronApusys
  getService fail`). This is how apps/servers without `/dev/apusys` access
  use the NPU. `libneuronusdk_adapter.mtk.so` lists
  `libapuwareapusys_v2.mtk.so` among its dlopen targets.
- **Utils AIDL** `vendor.mediatek.hardware.apuware.utils.IApuwareUtils`
  (v1, default instance) → `APUWareUtilsAidlServer.so` provides
  `syncAHardwareBuffer`/`flushAHardwareBuffer` (taking a native handle /
  AHardwareBuffer), `queryHwConfig`, `queryMVPUHWconfig(Size)`,
  `acquirePerfParamsLock`, `acquirePerformanceLock`/`releasePerformanceLock`.
  It is the bridge for `ANeuralNetworksMemory_createFromAHardwareBuffer`,
  gralloc/AHardwareBuffer/ION and MTK perf HAL (`nnapi_powerhal.json`
  boost IDs, `libmtkperf_client_vendor` loaded by SL driver).
- **NeuroPilot service/scheduling**: AIDL interfaces
  `vendor.mediatek.hardware.neuropilot.neuronservice-V1-ndk` and
  `...scheduling-V1-ndk` + clients `libneuronservice_adapter.mtk.so`,
  `libneuron_sys_util.mtk.so`, `libneuropilot_scheduling_client.mtk.so`
  exist; no `neuronservice` server binary is listed in `vendor_a` or
  `system_ext_a` manifests, so the server may live in an APK/system image
  outside the extracted partitions [U]. `libneuronusdk_adapter.mtk.so` can
  use it for compiled-model caching/version queries (`NeuronService_getVersion`,
  `getNeuroPilotMagicNumber`, etc.).

---

## 7. Model compilation and runtime formats

- **NNAPI shim path**: `android.hardware.neuralnetworks-shim-service-mtk`
  loads `libneuralnetworks_sl_driver_mtk_prebuilt.so` as an NNAPI Support
  Library driver (`ANeuralNetworks_getSLDriverImpl`). Its `NeuronDelegate`
  converts NNAPI models/operations to `NeuronModel_*` and calls
  `NeuronCompilation_*`/`NeuronExecution_*` exported by the NeuroPilot
  adapter it dlopens. Strings list both `libneuronusdk_adapter.mtk.so` and
  `libneuron_adapter_mgvi.so`; it reports devices `mtk-mdla`, `mtk-neuron`,
  `mtk-dsp`, `mtk-gpu` and supports cache fds
  (`SL_ANeuralNetworksDevice_getNumberOfCacheFilesNeeded`,
  `NeuronCompilation_storeCompiledNetwork`/restore). The exact dlopen
  selection order wasn't fully disassembled; both candidates are present
  [U exact branch, V presence].
- **NeuroPilot runtime API** (`libneuron_runtime.so`): `NeuronRuntime_
  create/create_with_options/clone`, `loadNetworkFromFile`/`FromBuffer`,
  `setInput`/`setOutput`/`setSingleInput/Output`/`setOffseted*`,
  `inference`, `inferenceEnqueue`, `inferenceFenced`,
  `inferenceTrigger(Fenced)`, `isFenceSupported`,
  `isEnqueueTriggerSupported`, `getInput/OutputNumber`, padded dims/sizes,
  metadata, `getVersion`, plus `NeuronRuntimeV2_*` and `NeuronDLAMuxer_*`.
  Its APUSysEngine builds `apusysCmd` with subcmds of type APUSYS_DEVICE_MDLA
  (`APUSYS 2.0 Target` strings), allocates cmd/data/main-static/pmu buffers
  and VLM via `apusysSession_memAlloc`, imports AHardwareBuffer/ION fds via
  `memImportWithFlag`, flushes/invalidates, and runs `apusysCmd_run`/`runFence`.
  JSON schema strings describe DLB (Deep Learning Bundled) config
  (`dlb_config.json`, `dla_info.json`, `--apusys-config`, MDLA read/write
  pipeline config, `externalStaticDataConfig`, `shareTemporaryBufferConfig`).
- **Compiler** (`libneuron_adapter_mgvi.so` and `libneuronusdk_adapter.mtk.so`):
  contains an LLVM/MLIR compiler (`neuron::compiler`, NIR, `mlir::mdla::V3_0::`
  ops for Conv/Cbld/Shape/DynamicShape/Buffer, GNO fusion/slicing, DCAgent,
  DW conv, `APUSysRewritePass`). It emits the compiled network
  (`NeuronCompilation_getCompiledNetworkSize`,
  `NeuronCompilation_storeCompiledNetwork`, `NeuronModel_restoreFromCompiledNetwork`)
  and at execution time fills cmdbufs consumed by APUSysEngine. TFLite
  delegate options (`libtflite_mtk.so`) expose `setGenerateDla`,
  `setAccelerationMode`, `setAccelerationName`, `setUseIon/UseAhwb`,
  `setCacheDir`, `setCompileOptionByString`, `setOptimizationString`, etc.
- **Compiled network/file formats**: no `.dlc` extension appears anywhere
  in the stock manifests; no model file from the vendor stack is present in
  `vendor_a`. The compiled-network container/header inside the adapter and
  the MDLA v3.5 cmdbuf encoding are closed [U]. **The most valuable next
  offline artifact is a captured output of `NeuronCompilation_storeCompiledNetwork`
  / a `libneuron_runtime` cmdbuf from a tiny model compiled on stock
  Android (or a vendor chroot)** — then the MDLA task stream can be
  dissected statically against the APU firmware/MDLA headers.

---

## 8. Feasibility on native Linux/Omarchy

### 8.1 Can vendor libs run directly? (bionic / Android dependencies)

- All key libs are **ELF64 aarch64, Android API-34 note, `DT_RELR`,
  bionic `libc.so`/`libc++.so` ABI**. They are not loadable by glibc as-is:
  undefined imports use bionic symbol versions (`@LIBC`, `@LIBLOG`,
  `@LIBBINDER_NDK`, `@LIBNATIVEWINDOW`) and Android-only symbols
  (`__android_log_print`, `atrace_*`, `android_fdsan_*`, `property_get`,
  `AHardwareBuffer_*`, `AIBinder_*`, `AServiceManager_*`, `ion_*`,
  `DmabufHeapAlloc`).
- Minimal subset dependency chain for direct `/dev/apusys` use:
  `libneuron_runtime.so` needs only `libc/libm/libz/liblog/libdl` and
  dlopens `libapu_mdw.so`; `libapu_mdw.so` needs bionic libc/libm/libdl +
  `liblog`, `libbase`, `libcutils`, `libc++`, `libdmabufheap` (the last is
  only a DT_NEEDED; the actual imports of libapu_mdw are libc functions,
  `ioctl`, `mmap`, `poll`, `__android_log_print`, `atrace_*`,
  `android_fdsan_*`, `property_get`, `pthread_getname_np` — 58 imports
  total). It does **not** use binder/gralloc/AHardwareBuffer/ION for the
  core session API.
- Higher layers add: `libneuron_adapter_mgvi.so` (`lognativewindow`, libc++,
  optional `libarmnn`/`libcmdl`/`libnir_neon_driver`), SL driver
  (`libnativewindow` + NNAPI/AIDL shim), TFLite delegate (`libEGL`,
  `libGLESv2`, TFLite runtime), AIDL path (`libbinder_ndk`, `libhidlbase`,
  `libfmq`, `libhidlmemory`, `libion`, `libion_mtk`, `libdmabufheap`,
  `libgralloc_extra`, `libutilscallstack`), NeuroPilot service
  (`libhardware`, `neuronservice` AIDL).
- **Chroot/container route (c):** possible only with Android userland
  (bionic `linker64` + bionic libc/libm/libdl/libc++/libbase/liblog/
  libcutils/libdmabufheap + optionally system_ext libs, `/vendor` layout,
  properties, `/dev/apusys`, binder for AIDL). Those system libs are **not**
  in `vendor_a`/`system_ext_a` (they live in `system_a`/APEX); extracting
  them on the user's machine is allowed for personal use but they must never
  be committed. Direct `libapu_mdw` + `libneuron_runtime` would need far
  fewer system libs than the AIDL/NNAPI path, but still requires bionic
  libc/libc++ and liblog/libbase/libcutils/libdmabufheap shims (or real
  bionic loader), plus a kernel that implements `/dev/apusys` and the
  rpmsg MDW protocol. Running vendor binaries is therefore **not a shortcut
  around the kernel port**; at best it preserves the closed compiler.

### 8.2 Minimal native Linux client (b): fully specified at UAPI level

- The `/dev/apusys` UAPI is completely recovered (§3) and small:
  `open("/dev/apusys")`, `HANDSHAKE` (BASIC/DEV/MEM), `MEM ALLOC/MAP/UNMAP`,
  `CMD RUN/ENQ/RUN_STALE/DEL`, optional `UTIL`, `poll()` on the returned
  sync_file fd. A glibc client needs the kernel to provide `/dev/apusys`
  with the mdw RPMSG backend, `/dev/apuext`, the `apu-mdw-rpmsg` endpoint,
  and the apusys power/boot/IOMMU/APUMMU stack (HARDWARE-BRINGUP.md T0–T5).
  Deferred work in the kernel port: the GPL `apusys` tree must be ported
  with stubs for vendor helpers (`mtk_slbc`, `mtk_qos`, `mtk_peak_power_budget`,
  `mrdump`, `aee_aed`, `iommu_debug`), plus the MDW RPMSG driver and
  firmware handshake. Userspace memory can use standard Linux dma-buf
  (kernel `mdw_mem_dma.c` allocates its own dma-buf, so `/dev/dma_heap` is
  not required for `memAlloc`; importing existing dmabufs via `memImport`
  works with any dma-buf fd, e.g. udmabuf or DRM).
- **Limitation:** without the NeuroPilot compiler, the client can do
  handshake, memory, device queries, and (if the MDW firmware accepts a
  trivial MDLA subcmd) a handcrafted MDLA test; it cannot compile real
  models. To run real models natively one needs either:
  1. a captured vendor-compiled network + a native reimplementation of the
     runtime that patches/loads it into `apusysSubCmd` cmdbufs (needs RE of
     compiled-network layout and cmdbuf layout), or
  2. a bionic/vendor-stack chroot that runs the closed compiler/runtime
     on top of the mainline kernel's `/dev/apusys` (Linux-ABI-compatible
     ioctl, so the same libapu_mdw works if bionic deps are satisfied), or
  3. a clean-room MDLA v3.5 compiler/ISA (largest effort; firmware `apusys.img`
     is LK-loaded, transformed segments; MDLA microcode/opcodes are closed).

### 8.3 What can be done without the NPU runtime

- Native `apu_ctl`-style validation: open `/dev/apusys`, handshake BASIC/DEV(2)/MEM,
  allocate/map one buffer, submit a minimal subcmd, poll fence. This proves
  kernel ↔ RV33 MDW ↔ MDLA silicon independent of Android.
- Capture-first workflow on stock Android (gated, offline/owner phone):
  enable `debug.neuron.*`/`debug.mtk_tflite.*` properties and
  `/d/mdla/dump_cmdbuf_en` (if mdla driver creates it), run a tiny TFLite
  model through the shim service or `libtflite_mtk`, dump compiled network
  with `NeuronCompilation_storeCompiledNetwork` (or NNAPI cache fds via
  `ANeuralNetworksCompilation_setCaching`), and trace `/dev/apusys` cmd
  buffers with ftrace/fprobe. That gives the exact v4 cmd buffer and MDLA
  task bytes for static RE.
- TFLite model compilation: this offline RE found no open MT6878 compiler;
  public sources document two practical routes:
  1. **Public LiteRT MediaTek AOT**: `ai-edge-litert` + Apache-2.0 MediaTek
     plugin + `ai-edge-litert-sdk-mediatek` (wrapper downloads MediaTek's
     proprietary x86_64 host `libneuron_adapter.so` v8.0.x/v9.0.x from a
     public S3 URL; license forbids RE/standalone redistribution, so it must
     stay user-local and unmodified). `Target(SocModel.MT6878)` is supported;
     `El-HOOT/MT6878-NPU-Pipeline` (MIT) AOT-compiled MobileNetV2 for
     MT6878 and ran it on a rooted MT6878 phone with
     `libneuronusdk_adapter.mtk.so` 7.2.22 (66/66 ops on NPU, NPU≈CPU);
     LiteRT issue #6462 documents an earlier AOT mismatch fixed in 2.4.x.
  2. **On-device adapter compile** (no host SDK): `Peterc3-dev/mdla-cnn-engine`
     (no license file / GitHub "Other" — verify before reusing code) drives
     the on-device `libneuron_adapter_mgvi.so` compiler from an ordinary
     rooted Android process on MT6886 (MDLA 3.5, same generation); a tiny
     bionic harness modeled on it can compile models on oulu itself.
- Public Genio Ubuntu packages (`mediatek-libneuron` /
  `mediatek-neuron-utils` 6.0, glibc aarch64, MEDIATEK-IOT-SLA) ship
  `mdla3_player`, `apu_mdw_test`, `neuronrt`, `ncc-tflite` and sample models,
  but their SoC support is Genio 510/700/1200 (MDLA 2.0/3.0), not MT6878
  MDLA 3.5 [OSINT]. They are useful as a reference/test-harness shape; a
  glibc `libneuronusdk_adapter` for NP7/MDLA 3.5 is not publicly available.

### 8.4 Assessment after OSINT cross-check

- The independently found public projects confirm the chain in this report:
  the real inference path is `libneuron_*` → `libapu_mdw.so` (or the AIDL
  wrapper) → `/dev/apusys` midware + rpmsg `apu-mdw` v4, **not**
  `/dev/mdlactl`. Some public references generically mention `libapusys.so`/
  `/dev/mdlactl`; on this stock build `libapusys.so` is a dead stub and
  `mdla-rv` is microP/MDW-driven, with mainline MDLA kept disabled on the
  split board (see §0.2, §3.6, §5) [V].
- On-device compilation with the stock `libneuron_adapter_mgvi.so` is
  publicly demonstrated on the same MDLA 3.5 generation, which de-risks
  P4/P5 without the proprietary host SDK: a root/vendor-domain harness on
  stock Android can compile a small model and dump the compiled network +
  cmdbuf, and/or a confined bionic chroot on the ported mainline kernel can
  host the vendor libs + a small server (like the package's
  `runtime/omamobile-npu-chroot`, with namespace, empty netns, read-only
  `/proc`/`/sys`, tmpfs `/dev` with
  only `/dev/apusys` and `/dev/apuext`). Avoid depending on binder/AIDL or
  Android services initially: the direct `libapu_mdw.so` path needs only
  bionic libc/libc++/liblog/libbase/libcutils/libdmabufheap (+ libz,
  libnativewindow for the adapter), not gralloc/SELinux/binder, and can run
  as a bionic server exposing a Unix-socket/CLI API to a small glibc client.
- License compliance: stock vendor blobs come from the owner's own phone
  (kept outside the repo, checksum-manifested, as `extract-vendor-chroot`
  does); the downloadable NeuroPilot Express SDK is proprietary, forbids
  reverse engineering, and must not be decompiled or committed. AOT model
  artifacts and build scripts must not vendor the MediaTek binaries.
- Kernel dependency is unchanged: none of (native client), (bionic chroot),
  or (LiteRT dispatch) works until HARDWARE-BRINGUP.md T0–T5 delivers APU
  power/boot, `apu-mdw-rpmsg` handshake, APUMMU/IOMMU and the `/dev/apusys`
  mdw ioctls. The kernel agent can compare the Genio `mtk-apusys-driver`
  `android15` branch (GPL-2.0, `midware/2.0`, `mdw_rv_cmd_v2..v5`) with the
  Motorola tree for missing pieces.

---

## 9. Staged PoC plan for a native MDLA test on Omarchy

All phone steps gated by HARDWARE-BRINGUP.md T0–T5 and repo safety rules; none
run in this offline task. The 55–75 min offline scope ended after the UAPI
RE; P0–P6 below are the concrete continuation, including the OSINT routes.

| Stage | Work | Pass / stop | Notes |
|---|---|---|---|
| P0 (offline, now — done) | Keep `user-tools/apu-mdw-abi.h` as the ABI source of truth; struct sizes/ioctls compile-checked with `gcc -std=c11 -Wall -Wextra -Werror`; `elf-inventory.py` reproduces §1. | Header compiles, static asserts pass, inventory matches manifests. | Sources in repo; extracted files only in `${HOME}/.cache/omamobile/npu-userspace`. |
| P0b (offline, chroot prep) | Extract from the owner's own `system_a` / `system_ext_a` / `vendor_a` (never commit): `linker64`, bionic `libc/libm/libdl/libc++/libz`, `liblog/libbase/libcutils/libdmabufheap/libnativewindow/libutils/libsync` (add `libbinder_ndk/libhidlbase/libhidlmemory/libfmq` only if AIDL is needed), `libapu_mdw*.so`, `libapu_mdw_ext.mtk.so`, `libapusys.so`, `libneuron_runtime*.so`, `libneuron_adapter_mgvi.so` or `libneuronusdk_adapter.mtk.so`, `libneuron_wrapper.so`, `libtflite_mtk.so`; record SHA-256 in owner-local manifest. Build a confined bionic chroot skeleton like `runtime/omamobile-npu-chroot` (empty netns, tmpfs `/dev` exposing only `/dev/apusys`, `/dev/apuext`, optional binderfs, read-only `/proc`/`/sys`). | A trivial bionic `linker64 /bin/true` (or `libc` smoke) runs in the chroot with no vendor services; nothing in repo. | No phone/USB needed; all local extraction. Use `strace` later on device to discover property/config opens. |
| P1 (offline, static kernel) | Kernel port prerequisites from HARDWARE-BRINGUP.md: `/dev/apusys` mdw misc device + `mdw_rv` rpmsg driver on `apu-mdw-rpmsg`, handshake workqueue, `apu-mdw` message packing (§4), `/dev/apuext`. Port APU power/boot + APUMMU/IOMMU (T2–T4); compare Genio `mtk-apusys-driver` `android15` GPL middleware. | Kernel builds with `W=1`; handshake logs `rv infos(version=4…)`; `/dev/apusys` handshake ioctl works. | Biggest risk: APU firmware boot (LK-preloaded `apusys.img`, ATF SMC ops, IOMMU mappings). Until firmware channel `apu-mdw-rpmsg` appears, native client can only open device. |
| P2 (native handshake/mem test) | Small glibc C tool on Omarchy: `open("/dev/apusys")`; ioctl `0xc0284120` BASIC → assert `version==4`, print dev/mem masks; `HS DEV type=2` → core count; `HS MEM`; `MEM ALLOC size=4096 align=0x1000 type=MAIN flags=0` → `mmap(fd)`; `MEM MAP` with flags 2 → device_va; `UNMAP`/close; test `/dev/apuext` HS. | Handshake/mem ops return 0 with sane values; no SError. | No MDLA execution yet; proves UAPI + firmware handshake + buffer map. Stop on any SMC/IOMMU/WDT fault. |
| P3 (command metadata / fence test) | Allocate exec_infos and a cmdbuf via `MEM ALLOC/MAP`; fill `mdw_subcmd_info` (type=APUSYS_DEVICE_MDLA=2) with one cmdbuf; submit `CMD RUN` op=0 fence=-1; expect fence fd and poll/close; DEL cmd. Start with a minimal/invalid MDLA buffer to observe firmware error vs timeout safely (one attempt, bounded timeout). | ioctl returns 0 + fence; firmware reply status observed; no hang. | If firmware rejects unknown MDLA task, use error status/trace only; capture kernel/firmware logs. |
| P4 (compiled command capture, vendor side) | On stock Android (slot A, owner-attended) or the bionic chroot (P0b) on the mainline kernel: compile a tiny model (e.g. 1×16×16 matmul / MobileNetV2) through `libtflite_mtk.so`/`NeuronRuntime` or an on-device adapter harness (Peterc3-dev style, no host SDK needed) or public LiteRT AOT output (`Target(SocModel.MT6878)`, user-local proprietary host SDK kept out of repo). Dump `NeuronCompilation_storeCompiledNetwork` output and/or trace cmdbuf via debugfs/ftrace. | A compiled network buffer + exact MDLA subcmd cmdbuf recorded locally (owner-only, never committed). | Highest-value RE artifact; determines whether compiled buffer is portable/replayable. Public evidence: El-HOOT pipeline works on MT6878 with runtime 7.2.22; Peterc3-dev compiles via `libneuron_adapter_mgvi.so` on MDLA 3.5. |
| P4b (bionic chroot bring-up, optional parallel) | Inside P0b chroot (with only `/dev/apusys`/`/dev/apuext` exposed), run a minimal bionic Neuron Adapter harness (NeuronAdapter.h API from public headers / small dtype/op test) with `strace`; log which libs/properties/nodes it opens; add `debug.neuron.*`/property shim files and `/vendor/etc/nnapi_powerhal.json` as needed; keep `/data/vendor/nn` writable tmpfs. | Harness creates Neuron model/compilation/execution and runs P4/P5 through vendor compiler/runtime; no binder/service dependency if direct libapu_mdw path works. | Confined, no blob in repo; if runtime requires binder/AIDL, add binderfs + `APUWareApusysAidlServer`/`APUWareUtilsAidlServer` only then. |
| P5 (native execution) | Native tool reconstructs the APUSys subcmd from P4 capture (or uses captured command bytes), runs through `/dev/apusys`, compares output to CPU reference, checks PMU/fence/timing. | Output matches reference; IRQ/WDT clean; suspend/idle clean afterwards. | Full model runtime still needs generic buffer patching/metadata; otherwise only captured model replay. |
| P6 (runtime/compiler choice) | Decide: (a) port/reimplement minimal glibc runtime for compiled networks (possibly using Genio glibc `apu_mdw`/`neuronrt` only as harness reference), (b) bionic chroot + small server exposing model/run over Unix socket to a glibc CLI (LiteRT/ORT/ExecuTorch or TFLite clients inside chroot initially), or (c) RE MDLA v3.5 compiler/ISA. Integrate with LiteRT/TFLite/ONNX Runtime EP if feasible. | Working model end-to-end on Omarchy with acceptable power/thermal; no vendor binary in repo. | Depends on P4/P5 outcomes and public-source references (El-HOOT, LiteRT MediaTek backend, ONNX RT NeuroPilot EP, ExecuTorch MediaTek backend). |

---

## 10. Open questions / closed pieces

1. **MDLA v3.5 (microP) command/ISA encoding [U]**: not in GPL headers; the
   closed NeuroPilot compiler emits it. Needed for any real model, unless
   vendor runtime is run in a bionic chroot or compiled artifacts are
   replayed through a minimal native shim.
2. **Compiled-network container format [U]**: `NeuronCompilation_storeCompiledNetwork`
   output format, buffer metadata/dependency layout (`mdw_subcmd_link_v1`,
   APUMMU tables) and how runtime patches DMABUF addresses into it. Public
   LiteRT AOT for MT6878 and on-device
   `libneuron_adapter_mgvi.so` compile (El-HOOT/Peterc3-dev) define the two
   ways to obtain a real artifact for this RE.
3. **Kernel `mdla-rv` on stock [U]**: whether stock LK/DT fixup adds
   `boot-method` or whether `mdla-tx/rx-rpmsg` are used by APU firmware; GPL
   stock DT has no `boot-method`, so GPL `mdla_plat_load_data` fails and
   `cfg0/cfg1` stay zero. Confirm with stock dmesg/`/d/mdla` if a phone is
   available (gated).
4. **Firmware handshake magic / stat layout / device meta [U]**: response
   values from `apu-mdw-rpmsg` are runtime data from `apusys.img`; capture
   them once the kernel/T3 path works.
5. **Exact adapter selection in SL driver [U]**: both
   `libneuron_adapter_mgvi.so` and `libneuronusdk_adapter.mtk.so` are
   referenced; which is chosen for `mtk-mdla` vs `mtk-neuron` (and whether
   V5 AIDL client is used in-process) needs a short disassembly/formatter or
   on-device log capture.
6. **AIDL `neuronservice` server location [U]**: interfaces and clients
   exist in vendor_a/system_ext_a but no server binary in the extracted
   partitions; may be in system/product APEX/APK.
7. **APUMMU / IOVA details [U]**: kernel mdw accepts `APUMMU table info` in
   the v4 command buffer (`cb_head_device_va`, `table_head_device_va`,
   `table_size`); the IOVA allocation policy and APUMMU page-table format
   are in GPL `apummu/` source (not read in depth here) and must be ported
   for real buffers.
8. **`libneuron_platform`/XRP path**: present but not used for MDLA v3.5 on
   oulu; MVPU disabled (`ro.vendor.mtk_mvpu_support=0`) so MVPU libs are
   dead weight for this plan.
9. **Cross-check with public runtime evidence [OSINT]**: public sources
   documents LiteRT MediaTek backend support for MT6878, El-HOOT's
   AOT+on-device run (runtime 7.2.22), Peterc3-dev's on-device adapter
   compile on MDLA 3.5, Genio 6.0 glibc tools (`mdla3_player`, `apu_mdw_test`,
   `neuronrt`, `ncc-tflite`; Genio 510/700/1200 only) and the
   `ai-edge-litert-sdk-mediatek` license boundary. Open items: does public
   LiteRT AOT output (`Target(SocModel.MT6878)`, host SDK v8/v9) load on
   oulu's stock `libneuronusdk_adapter.mtk.so` 8.2.31; can the Genio glibc
   `libapu_mdw.so.2.0.0`/`mdla3_player` help as a test harness; and does the
   bionic chroot work without binder/AIDL once `/dev/apusys` exists.
   License: proprietary host SDK archive is user-local only, no RE, no
   commit; stock vendor blobs owner-local only, no commit.

---

## 11. Evidence index (quick lookup)

- `libapu_mdw.so`:
  - `apusysSession_createInstance` 0x12b10: `open("/dev/apusys", 0x101002)`.
  - `apusysExecutor::getVersion` 0x15610: nr0 probe 0xc0284100 @0x1565c;
    fallback 0xc0284120 @0x1567c; version read/return @0x156c4-0x15710.
  - `apusysSession` ctor 0xf030: property_get debug.apusys.*, executor
    dispatch @0xf37c-0xf428 (v4 alloc @0xf3b8).
  - `apusysExecutor_v4::memAlloc` 0x1f0b0: ioctl 0xc0304121 @0x1f140,
    handle=*(u32*)arg @0x1f1b8, mmap @0x1f254.
  - `apusysExecutor_v4::memMapDeviceVa` 0x1f350: ioctl @0x1f3f4, va @+8.
  - `apusysExecutor_v4::memImportWithFlag` 0x1f670: dup @0x1f6b4, ioctl
    @0x1f700, unmap @0x1f9d0.
  - `apusysCmd_v4::submit` 0x1d6e0: arg block @sp+0xa0; ioctl 0xc0984122
    @0x1daf8; fence input arg1 → +0x60 @0x1daa8; exec_infos handle → +0x68
    @0x1dac8.
  - `apusysCmd_v4::wait` 0x1e360: `poll()` 30000 ms @0x1e608.
- `libapu_mdw_ext.mtk.so`:
  - `apuFastCmd_init` 0x44d0: open `/dev/apuext`; `mdwExtExecutor::runWithId`
    @0x4120: ioctl 0xc0204502 @0x4148.
- `libapusys.so`: stub strings `LD 2.0 not support libapusys`; ctors
  0x3030/0x32b0 log and `abort()`.
- `libneuron_adapter_mgvi.so`: exports 83 (NeuronModel/Compilation/Execution);
  strings `vendor/mediatek/proprietary/ncc/neuron/...`, MLIR
  `mlir::mdla::V3_0::*`, `APUSysEngine::*`, `libapu_mdw.so`/`libapu_mdw_batch.so`,
  version strings `3.8.275480`, `7.2.4`, `7.74`.
- `libneuronusdk_adapter.mtk.so`: SONAME `libneuronusdk_adapter.mtk.so.8`,
  strings `8.2.31`, clang 17.0.2, `libapuwareapusys_v2.mtk.so`,
  `libmvpu_*`, `libtflite_mtk.so`, `/libneuropilot_apu_custom_op_*.so`.
- `libneuron_runtime.so`: 98 exports (`NeuronRuntime_*`, `NeuronDLAMuxer_*`,
  `NeuronRuntimeV2_*`), strings `libapu_mdw.so`, `libapu_mdw_batch.so`,
  DLB JSON schema, `APUSysEngine::*`.
- `libneuralnetworks_sl_driver_mtk_prebuilt.so`: exports full
  `ANeuralNetworks*` + `SL_ANeuralNetworks*`, device names `mtk-mdla`,
  `mtk-neuron`, `mtk-dsp`, `mtk-gpu`, strings `libneuron_adapter_mgvi.so`,
  `libneuronusdk_adapter.mtk.so`, `debug.nn.enabled-devices`.
- Kernel GPL paths: `midware/2.0/mdw_ioctl.h`, `mdw_ioctl.c`, `mdw_hs.c`,
  `mdw_mem.c`, `mdw_mem_dma.c`, `mdw_cmd.c`, `mdw_util.c`, `mdw_drv.c`,
  `rv/mdw_rv.c`, `rv/mdw_rv_dev.c`, `rv/mdw_rv_cmd_v4.c`, `rv/mdw_rv_msg.h`,
  `ext/mdw_ext_ioctl.h`, `ext/mdw_ext_cmd.c`, `core/apusys_core.h`,
  `mdla/common/mdla_ioctl.h`, `mdla/common/mdla_driver.c`,
  `mdla/utilities/mdla_util.c`, `mdla/platform/mdla_plat_driver.c`,
  `mdla/platform/rv/mdla_rv.c`, `mdla/utilities/mdla_ipi.{c,h}`.
- Stock DT: `mt6878.dts:3461-3469` (`mdla`), `mt6878.dts:7957-8068`
  (`apusys-rv@190e1000` + rpmsg children), stock DTB
  `stock_dtb_at35319808_0.dts:3074-3082,8075-8113`.
- `user-tools/elf-inventory.py`: pure-python ELF64 inventory used for the
  §1 table (size, sha256, SONAME, DT_NEEDED, exports/imports, API note,
  RELR/ANDROID_REL).
- `user-tools/apu-mdw-abi.h`: clean-room ABI definitions and compile-time
  size assertions for every structure in §3–§4.
- Public/OSINT cross-check: public sources (LiteRT MediaTek backend,
  El-HOOT/MT6878-NPU-Pipeline `e3f69276…`, Peterc3-dev/mdla-cnn-engine
  `b79c8a96…`, KatayR/mediatek-npu-bridge, NeuroPilot Express host SDK
  license/contents, Genio 6.0 packages, `mtk-apusys-driver` GPL branch
  `855c4ff5…`).
