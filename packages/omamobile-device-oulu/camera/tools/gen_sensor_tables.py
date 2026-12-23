#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Extract oulu sensor register tables from Motorola's GPL mtkcam sources.

The register data comes from the user's own checkout of the GPL-2.0
vendor-mediatek-kernel_modules-mtkcam tree (commit 581e4356...), path
imgsensor/src-v4l2/common/mot_oulu_*_mipi_raw/*_Sensor_setting.h.
Nothing proprietary is stored here: point --src at that checkout and the
script parses the setting headers and prints a summary, JSON or a C header
with the same register pairs for the kernel or userspace agent.

Usage:
  gen_sensor_tables.py --src /path/to/mtkcam/imgsensor/src-v4l2/common
  gen_sensor_tables.py --src ... --sensor imx896 --format summary
  gen_sensor_tables.py --src ... --sensor s5k3k1 --format c
"""
import argparse
import json
import os
import re
import sys

SENSORS = {
    "imx896": {
        "dir": "mot_oulu_imx896_mipi_raw",
        "setting": "mot_imx896Sensor_setting.h",
        "modes": [
            ("preview", "imx896_preview_setting", "4096x3072@30.1 RAW10 C-PHY 3-lane"),
            ("capture", "imx896_capture_setting", "4096x3072@30.1 RAW10 C-PHY 3-lane"),
            ("normal_video", "imx896_normal_video_setting", "4096x3072@30.1 RAW10 C-PHY 3-lane"),
            ("hs_video", "imx896_hs_video_setting", "2048x1152@120 RAW10 C-PHY 3-lane"),
            ("slim_video", "imx896_slim_video_setting", "4096x3072@30.1 RAW10 C-PHY 3-lane"),
            ("custom1", "addr_data_pair_custom1", "4096x3072@30.0 RAW10 C-PHY 3-lane"),
            ("custom2", "addr_data_pair_custom2", "4096x2304@60.0 RAW10 C-PHY 3-lane"),
            ("custom3", "addr_data_pair_custom3", "2048x1152@240 RAW10 C-PHY 3-lane"),
            ("custom4", "addr_data_pair_custom4", "8192x6144@15.0 RAW10 C-PHY 3-lane"),
            ("custom5", "addr_data_pair_custom5", "2048x1536@30.0 RAW10 C-PHY 3-lane"),
        ],
        "init": ["imx896_init_setting"],
        "seamless": ["imx896_seamless_preview", "imx896_seamless_custom1"],
    },
    "s5k3k1": {
        "dir": "mot_oulu_s5k3k1_mipi_raw",
        "setting": "mot_s5k3k1_Sensor_setting.h",
        "modes": [
            ("preview", "preview_setting_array", "3648x2736@30 RAW10 D-PHY 4-lane"),
            ("capture", "preview_setting_array", "3648x2736@30 RAW10 D-PHY 4-lane"),
            ("normal_video", "preview_setting_array", "3648x2736@30 RAW10 D-PHY 4-lane"),
            ("hs_video", "preview_setting_array", "3648x2736@30 RAW10 D-PHY 4-lane"),
            ("slim_video", "preview_setting_array", "3648x2736@30 RAW10 D-PHY 4-lane"),
        ],
        "init": [
            "sensor_init_setting_array1",
            "sensor_init_setting_array2",
            "sensor_init_setting_array3_burst",
            "sensor_init_setting_array4",
        ],
        "burst_regs": {"sensor_init_setting_array3_burst": 0x6F12},
        "seamless": [],
    },
    "s5kjns": {
        "dir": "mot_oulu_s5kjns_mipi_raw",
        "setting": "mot_oulu_s5kjns_Sensor_setting.h",
        "modes": [
            ("preview", "addr_data_pair_preview_mot_oulu_s5kjns", "4080x3060@30 RAW10 D-PHY 4-lane"),
            ("capture", "addr_data_pair_preview_mot_oulu_s5kjns", "4080x3060@30 RAW10 D-PHY 4-lane"),
            ("normal_video", "addr_data_pair_preview_mot_oulu_s5kjns", "4080x3060@30 RAW10 D-PHY 4-lane"),
            ("hs_video", "addr_data_pair_preview_mot_oulu_s5kjns", "4080x3060@30 RAW10 D-PHY 4-lane"),
            ("slim_video", "addr_data_pair_preview_mot_oulu_s5kjns", "4080x3060@30 RAW10 D-PHY 4-lane"),
            ("custom1", "addr_data_pair_custom1_s5kjns", "2040x1528@30 RAW10 D-PHY 4-lane"),
        ],
        "init": ["addr_data_pair_init_mot_oulu_s5kjns"],
        "seamless": [],
    },
    "s5kjns_uw": {
        "dir": "mot_oulu_s5kjns_uw_mipi_raw",
        "setting": "mot_oulu_s5kjns_uw_Sensor_setting.h",
        "modes": [
            ("preview", "addr_data_pair_preview_mot_oulu_s5kjns_uw", "3840x2880@30 RAW10 D-PHY 4-lane"),
            ("capture", "addr_data_pair_preview_mot_oulu_s5kjns_uw", "3840x2880@30 RAW10 D-PHY 4-lane"),
            ("normal_video", "addr_data_pair_preview_mot_oulu_s5kjns_uw", "3840x2880@30 RAW10 D-PHY 4-lane"),
            ("hs_video", "addr_data_pair_preview_mot_oulu_s5kjns_uw", "3840x2880@30 RAW10 D-PHY 4-lane"),
            ("slim_video", "addr_data_pair_preview_mot_oulu_s5kjns_uw", "3840x2880@30 RAW10 D-PHY 4-lane"),
            ("custom1", "addr_data_pair_preview_mot_oulu_s5kjns_uw", "3840x2880@30 RAW10 D-PHY 4-lane"),
            ("custom2", "addr_data_pair_preview_mot_oulu_s5kjns_uw", "3840x2880@30 RAW10 D-PHY 4-lane"),
        ],
        "init": ["addr_data_pair_init_mot_oulu_s5kjns_uw"],
        "seamless": [],
    },
}

KEY_REGS = [
    0x0100, 0x0101, 0x0104, 0x0106, 0x0112, 0x0114, 0x0116, 0x0118,
    0x011C, 0x0301, 0x0306, 0x0307, 0x0310, 0x0340, 0x0342, 0x0702,
    0x0202, 0x0204, 0x020E, 0x0600, 0x0601, 0x3160, 0x3010, 0x0900,
]


def parse_header(path):
    """Return {array_name: [(addr, val), ...]} in source order."""
    text = open(path, encoding="utf-8", errors="replace").read()
    arrays = {}
    pat = re.compile(r"static\s+u16\s+(\w+)\s*\[\]\s*=\s*\{(.*?)\};", re.S)
    for m in pat.finditer(text):
        body = re.sub(r"//.*", "", m.group(2))
        body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
        nums = [int(x, 0) for x in re.findall(r"0x[0-9A-Fa-f]+|\b\d+\b", body)]
        arrays[m.group(1)] = list(zip(nums[0::2], nums[1::2]))
    return arrays


def key_summary(pairs, is_imx):
    """Summarise selected control registers (last write wins)."""
    regs = {}
    for addr, val in pairs:
        regs[addr] = val
    out = {}
    if is_imx:
        for r in (0x0342, 0x0340, 0x0114, 0x0601):
            if r in regs:
                out["0x%04x" % r] = "0x%02x" % regs[r]
        for hi in (0x0342, 0x0340, 0x034C, 0x034E):
            if hi in regs and hi + 1 in regs:
                out["0x%04x16" % hi] = (regs[hi] << 8) | regs[hi + 1]
    else:
        for r in (0x0114, 0x0116, 0x0340, 0x0342, 0x034C, 0x034E, 0x0900, 0x6028):
            if r in regs:
                out["0x%04x" % r] = "0x%04x" % regs[r]
    return out


def emit_summary(name, arrays, is_imx):
    print("=== %s ===" % name)
    for label, arr, desc in SENSORS[name]["modes"]:
        if arr not in arrays:
            print("  MISSING mode %s (%s)" % (label, arr))
            continue
        pairs = arrays[arr]
        ks = " ".join("%s=%s" % kv for kv in key_summary(pairs, is_imx).items())
        print("  mode %-13s %-10s %-39s pairs=%3d %s" %
              (label, arr, desc, len(pairs), ks))
    for arr in SENSORS[name]["init"]:
        if arr not in arrays:
            print("  MISSING init %s" % arr)
            continue
        print("  init %-35s pairs=%3d" % (arr, len(arrays[arr])))


def emit_c(name, arrays):
    print("/* SPDX-License-Identifier: GPL-2.0 */")
    print("/* Generated from Motorola GPL-2.0 mtkcam setting headers. */")
    print("#ifndef __%s_REGS_H__" % name.upper())
    print("#define __%s_REGS_H__" % name.upper())
    seen = set()
    order = list(SENSORS[name]["init"])
    order += [arr for _, arr, _ in SENSORS[name]["modes"]]
    order += SENSORS[name]["seamless"]
    for arr in order:
        if arr in seen or arr not in arrays:
            continue
        seen.add(arr)
        pairs = arrays[arr]
        print("\nstatic const u16 %s_%s[][2] = {" % (name, arr))
        for i, (a, v) in enumerate(pairs):
            end = "\n" if (i + 1) % 6 == 0 or i + 1 == len(pairs) else " "
            print("\t{ 0x%04x, 0x%04x },%s" % (a, v, end), end="")
        print("};")
    print("\n#endif")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--src", required=True,
                    help="path to mtkcam imgsensor/src-v4l2/common")
    ap.add_argument("--sensor", choices=sorted(SENSORS) + ["all"], default="all")
    ap.add_argument("--format", choices=("summary", "json", "c"), default="summary")
    args = ap.parse_args()

    names = sorted(SENSORS) if args.sensor == "all" else [args.sensor]
    result = {}
    for name in names:
        spec = SENSORS[name]
        path = os.path.join(args.src, spec["dir"], spec["setting"])
        if not os.path.exists(path):
            sys.exit("missing GPL source file: %s" % path)
        arrays = parse_header(path)
        result[name] = {
            "source": path,
            "arrays": {k: [[a, v] for a, v in pairs] for k, pairs in arrays.items()},
        }
        if args.format == "summary":
            emit_summary(name, arrays, name == "imx896")
        elif args.format == "c":
            emit_c(name, arrays)
    if args.format == "json":
        json.dump(result, sys.stdout, indent=1, sort_keys=True)
        print()


if __name__ == "__main__":
    main()
