#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Inspect Trustonic Kinibi MCLF files (mcRegistry .tabin/.tlbin/.drbin).

Prints container metadata only: UUID, type, driver id, load/entry addresses,
segment sizes, format checks, SHA-256 digests and a hex dump of the fixed
59-byte signature-footer prefix.  It never needs the vendor files to be
committed and never writes them anywhere.

The offset layout below is the one observed on the Moto Edge 2025 (oulu,
MT6878) stock mcRegistry (MCLF version word 0x00020005, 24 unique files).
Fields whose meaning is not established are named `word_XX`.

Usage:
  mclf_inspect.py REGISTRY_DIR_OR_FILES...
  mclf_inspect.py --json REGISTRY_DIR
"""
import argparse
import glob
import hashlib
import json
import os
import struct
import sys

TAIL_LEN = 315
TAIL_HEADER_LEN = 59
SIG_LEN = 256
MCLF_HEADER_LEN = 0xD0


def u16(b, off):
    return struct.unpack_from("<H", b, off)[0]


def u32(b, off):
    return struct.unpack_from("<I", b, off)[0]


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def parse_mclf(path):
    with open(path, "rb") as f:
        data = f.read()
    info = {
        "file": os.path.basename(path),
        "size": len(data),
        "sha256": sha256(data),
    }
    if len(data) < MCLF_HEADER_LEN + TAIL_LEN or data[:4] != b"MCLF":
        info["error"] = "not an MCLF file or too short"
        return info

    info.update({
        "magic": data[:4].decode("ascii", "replace"),
        "version_minor": u16(data, 0x04),
        "version_major": u16(data, 0x06),
        "word_08": u32(data, 0x08),
        "word_0c": u32(data, 0x0C),
        "type": u32(data, 0x10),          # 1 = driver, 3 = trustlet
        "flags_14": u32(data, 0x14),
        "uuid_raw": data[0x18:0x28].hex(),
        "driver_id": u32(data, 0x28),
        "word_2c": u32(data, 0x2C),
        "load_addr": u32(data, 0x30),
        "code_size": u32(data, 0x34),
        "mem_size": u32(data, 0x38),
        "seg2_size": u32(data, 0x3C),
        "word_40": u32(data, 0x40),
        "entry_addr": u32(data, 0x44),
        "word_48": u32(data, 0x48),
        "word_4c": u32(data, 0x4C),
        "word_50": u32(data, 0x50),
        "word_60": u32(data, 0x60),
        "inner_hdr_84": u32(data, 0x84),
        "inner_pool_90": u32(data, 0x90),
        "inner_pool_94": u32(data, 0x94),
        "inner_9c": u32(data, 0x9C),
        "inner_a0": u32(data, 0xA0),
        "inner_a4": u32(data, 0xA4),
    })
    info["entry_fileoff"] = info["entry_addr"] - info["load_addr"]
    # All 24 observed files start their code/seg2 image at 0xd0; the file
    # size is exactly 0xd0 + code_size + seg2_size + 315 (DxHdcp's entry
    # simply lies inside the code segment at 0x484 rather than at 0xd0).
    code_off = 0xD0
    expected = code_off + info["code_size"] + info["seg2_size"] + TAIL_LEN
    info["code_fileoff"] = code_off
    info["size_check"] = (expected == info["size"])
    info["expected_size"] = expected

    tail = data[-TAIL_LEN:]
    sig = tail[TAIL_HEADER_LEN:]
    info["tail_header_hex"] = tail[:TAIL_HEADER_LEN].hex()
    info["tail_header_sha256"] = sha256(tail[:TAIL_HEADER_LEN])
    info["signature_len"] = len(sig)
    info["signature_sha256"] = sha256(sig)
    return info


def collect(paths):
    files = []
    for p in paths:
        if os.path.isdir(p):
            files.extend(sorted(glob.glob(os.path.join(p, "*"))))
        else:
            files.append(p)
    return [p for p in files if os.path.isfile(p)]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", nargs="+", help="mcRegistry directory or MCLF files")
    ap.add_argument("--json", action="store_true", help="emit JSON")
    ap.add_argument("--summary", action="store_true",
                    help="print container-count/digest summary only")
    args = ap.parse_args(argv)

    rows = [parse_mclf(p) for p in collect(args.paths)]
    if args.summary:
        bad = [r["file"] for r in rows if "error" in r]
        size_bad = [r["file"] for r in rows
                    if "error" not in r and not r.get("size_check")]
        unique = {}
        for r in rows:
            if "error" not in r:
                unique.setdefault(r["sha256"], r)
        types = {}
        for r in unique.values():
            types[r["type"]] = types.get(r["type"], 0) + 1
        summary = {
            "files": len(rows),
            "unique_files": len(unique),
            "duplicate_files": len(rows) - len(unique),
            "parse_errors": len(bad),
            "size_check_failures": len(size_bad),
            "unique_types": {str(k): v for k, v in sorted(types.items())},
            "unique_by_extension": {},
        }
        for r in unique.values():
            ext = os.path.splitext(r["file"])[1]
            summary["unique_by_extension"][ext] = \
                summary["unique_by_extension"].get(ext, 0) + 1
        if args.json:
            json.dump(summary, sys.stdout, indent=2)
            sys.stdout.write("\n")
        else:
            print("files=%(files)d unique=%(unique_files)d "
                  "duplicates=%(duplicate_files)d "
                  "parse_errors=%(parse_errors)d "
                  "size_check_failures=%(size_check_failures)d" % summary)
            print("unique_types=%r unique_by_extension=%r" %
                  (summary["unique_types"],
                   summary["unique_by_extension"]))
        return 0 if not bad and not size_bad else 1
    if args.json:
        json.dump(rows, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 0

    for r in rows:
        if "error" in r:
            print(f"{r['file']}: {r['error']}")
            continue
        typ = {1: "drv", 3: "TA"}.get(r["type"], f"t{r['type']}")
        print(f"{r['file']}")
        print(f"  size={r['size']} sha256={r['sha256']} type={typ} "
              f"uuid={r['uuid_raw']} driver_id=0x{r['driver_id']:x}")
        print(f"  load=0x{r['load_addr']:x} entry=0x{r['entry_addr']:x} "
              f"(fileoff 0x{r['entry_fileoff']:x}) code=0x{r['code_size']:x} "
              f"seg2=0x{r['seg2_size']:x} mem=0x{r['mem_size']:x} "
              f"size_ok={r['size_check']}")
        print(f"  footer: {TAIL_HEADER_LEN}B common + {r['signature_len']}B sig; "
              f"header_sha256={r['tail_header_sha256'][:16]} "
              f"sig_sha256={r['signature_sha256'][:16]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
