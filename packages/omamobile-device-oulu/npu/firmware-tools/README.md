<!-- SPDX-License-Identifier: MIT -->
# oulu NPU firmware tools (`firmware-tools/`)

Host-side, offline-only analyzers and the owner-local segment loader for the
stock Moto Edge 2025 (`oulu`, MT6878) `apusys.img` (tinysys APU RV33 + MDLA
v3.5 firmware).

**No firmware or binary blob is stored here.** Point the scripts at an image
the user extracted from their own phone (`apusys_a` / `apusys.img`); scratch
output goes to a caller-provided directory outside the repository (default
`${HOME}/.cache/omamobile/npu-fw`). `load_apusys_segments.py` refuses `--out`/
`--json` paths inside any git checkout (including this repository, both from a
checkout and from the installed tool). `--check` is validate-only and rejects
`--out`/`--json`/`--extract-segments`.

Requirements: Python 3; `capstone` (5.x) only for `disasm_rv32.py`. Optional:
`${HOME}/.cache/omamobile/moto-kdm61` GPL checkout for `compare_mdla_cfg.py`.

| Script | Purpose |
|---|---|
| `load_apusys_segments.py IMG [--check] [--out DIR] [--json FILE]` | Validates outer `0x58881688` part_hdr, inner `0x58901690` chain (exact EOF), required segs id0 (RV33), id2 (MDLA boot), id3 (MDLA main), id9 (CE bin records), id1 codebook split; stages owner-local `mdla_v3_5_cfg0.bin` (0x400 = id2 padded) and `mdla_v3_5_cfg1.bin` (0xFF00 = id3 at offset 0 padded) plus `manifest.json` (hashes/sizes only). Enforces kernel limits (<=8 segments, `hdr_len <= 0x10000`); `--kernel-staged` additionally requires the inner `0x58901690` container at offset 0 (rejects the outer stock wrapper, matching `mtk-apu-fw.c`; used by `on-device-validate.sh --fw-image`). `--selftest` runs 31 checks on synthetic images without any vendor firmware; `--extract-segments` also writes all segment bodies. |
| `parse_apusys.py IMG [--out DIR] [--json FILE]` | Parses the MTK `part_hdr` wrapper, inner container, all 7 segments (offset/size/align/id/field5, entropy, SHA-256), optionally extracts bodies. |
| `disasm_rv32.py IMG --seg ID [--start A --len L] [--out FILE]` | RVC-aware RV32 disassembler; handles Andes custom-3 words without desynchronising (emits `.word`). Also `--raw FILE`. |
| `parse_cebin.py IMG [--json FILE]` | Parses segment id9 CE bin header/records/dest/bitfields. |
| `parse_codebook.py IMG [--json FILE] [--module NAME]` | Parses the plaintext codebook table at the end of segment id1. |
| `compare_mdla_cfg.py IMG CFG_DATA_H` | Diffs GPL `mdla_cfg_data.h` arrays against the stock image's id2/id3 segments. |
| `parse_rpmsg_table.py IMG` | Dumps the RV33 rpmsg/IPI service table in segment id0. |

## Firmware segment loader (owner-local, never committed)

`--check` validates the stock outer image or inner container; add
`--kernel-staged` to validate exactly what the kernel `mtk-apu-fw.c` accepts
(inner `0x58901690` at offset 0, <=8 segments, `hdr_len <= 0x10000`).

```sh
IMG=~/android/reference/oulu-fw/apusys.img
# 1. Validate + print summary (no files written)
python3 firmware-tools/load_apusys_segments.py "$IMG" --check

# 2. Stage owner-local MDLA cfg0/cfg1 outside the repo (only if hardware
#    shows MDLA cfg missing / boot-method=array needs them)
OUT=~/android/reference/oulu-npu-fw
python3 firmware-tools/load_apusys_segments.py "$IMG" --out "$OUT"
# copy to the device's /lib/firmware/mediatek/ ONLY as an explicit bring-up
# step (never commit): mdla_v3_5_cfg0.bin, mdla_v3_5_cfg1.bin
```

Stock `apusys.img` validation result (owner image SHA-256
`a403ca38…b2762`, 1,185,936 B): all 7 segments parse, chain end == payload
length 1,181,632; cfg0 1024 B SHA-256 `85a75293…f378c`; cfg1 65,280 B SHA-256
`2ffdd616…bcc74c`; CE bin 3× `RCX_MDLA` records 528/608/432 B at
`0x190a4400/0x190a4610/0x190a4870` (see [`../BRINGUP-READY.md`](../BRINGUP-READY.md)).

```sh
python3 firmware-tools/load_apusys_segments.py --selftest
python3 firmware-tools/parse_apusys.py "$IMG" --out ${HOME}/.cache/omamobile/npu-fw/seg
python3 firmware-tools/parse_cebin.py "$IMG"
python3 firmware-tools/parse_codebook.py "$IMG"
python3 firmware-tools/disasm_rv32.py "$IMG" --seg 2
```

See [`../BRINGUP-READY.md`](../BRINGUP-READY.md) for findings, offsets and
confidence labels.
