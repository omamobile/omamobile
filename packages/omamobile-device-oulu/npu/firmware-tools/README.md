<!-- SPDX-License-Identifier: MIT -->
# oulu NPU firmware tools (`firmware-tools/`)

Host-side, offline-only analyzers and the owner-local segment loader for the
stock Moto Edge 2025 (`oulu`, MT6878) `apusys.img` (tinysys APU RV33 + MDLA
v3.5 firmware).

**No firmware or binary blob is stored here.** Point the scripts at an image
the user extracted from their own phone (`apusys_a` / `apusys.img`); scratch
output goes to a caller-provided directory outside the repository (default
`/tmp/opencode/npu-fw`). `load_apusys_segments.py` refuses `--out`/`--json`
paths inside the repository.

Requirements: Python 3; `capstone` (5.x) only for `disasm_rv32.py`. Optional:
`/tmp/opencode/moto-kdm61` GPL checkout for `compare_mdla_cfg.py`.

| Script | Purpose |
|---|---|
| `load_apusys_segments.py IMG [--check] [--out DIR] [--json FILE]` | Validates outer `0x58881688` part_hdr, inner `0x58901690` chain (exact EOF), required segs id0 (RV33), id2 (MDLA boot), id3 (MDLA main), id9 (CE bin records), id1 codebook split; stages owner-local `mdla_v3_5_cfg0.bin` (0x400 = id2 padded) and `mdla_v3_5_cfg1.bin` (0xFF00 = id3 at offset 0 padded) plus `manifest.json` (hashes/sizes only). `--selftest` runs 16 checks on synthetic images without any vendor firmware; `--extract-segments` also writes all segment bodies. |
| `parse_apusys.py IMG [--out DIR] [--json FILE]` | Parses the MTK `part_hdr` wrapper, inner container, all 7 segments (offset/size/align/id/field5, entropy, SHA-256), optionally extracts bodies. |
| `disasm_rv32.py IMG --seg ID [--start A --len L] [--out FILE]` | RVC-aware RV32 disassembler; handles Andes custom-3 words without desynchronising (emits `.word`). Also `--raw FILE`. |
| `parse_cebin.py IMG [--json FILE]` | Parses segment id9 CE bin header/records/dest/bitfields. |
| `parse_codebook.py IMG [--json FILE] [--module NAME]` | Parses the plaintext codebook table at the end of segment id1. |
| `compare_mdla_cfg.py SEG2 SEG3 CFG_DATA_H` | Diffs GPL `mdla_cfg_data.h` arrays against stock id2/id3. |
| `parse_rpmsg_table.py IMG` | Dumps the RV33 rpmsg/IPI service table in segment id0. |

## Firmware segment loader (owner-local, never committed)

```sh
# 1. Validate + print summary (no files written)
python3 firmware-tools/load_apusys_segments.py /path/to/apusys.img --check

# 2. Stage owner-local MDLA cfg0/cfg1 outside the repo (only if hardware
#    shows MDLA cfg missing / boot-method=array needs them)
OUT=~/android/reference/oulu-npu-fw
python3 firmware-tools/load_apusys_segments.py /path/to/apusys.img --out "$OUT"
# copy to the device's /lib/firmware/mediatek/ ONLY as an explicit bring-up
# step (never commit): mdla_v3_5_cfg0.bin, mdla_v3_5_cfg1.bin
```

Stock `apusys.img` validation result (owner image SHA-256
`a403ca38…b2762`, 1,185,936 B): all 7 segments parse, chain end == payload
length 1,181,632; cfg0 1024 B SHA-256 `85a75293…f378c`; cfg1 65,280 B SHA-256
`2ffdd616…bcc74c`; CE bin 3× `RCX_MDLA` records 528/608/432 B at
`0x190a4400/0x190a4610/0x190a4870` (see `../BRINGUP-READY.md`).

```sh
python3 firmware-tools/load_apusys_segments.py --selftest
python3 firmware-tools/parse_apusys.py /path/to/apusys.img --out /tmp/opencode/npu-fw/seg
python3 firmware-tools/parse_cebin.py /path/to/apusys.img
python3 firmware-tools/parse_codebook.py /path/to/apusys.img
python3 firmware-tools/disasm_rv32.py /path/to/apusys.img --seg 2
```

See `../FIRMWARE-RE.md` for findings, offsets and confidence labels.
