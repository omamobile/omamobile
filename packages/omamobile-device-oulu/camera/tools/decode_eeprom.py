#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Decode an oulu camera EEPROM dump (from the owner's own phone only).

Both the calibration layout and the CRC algorithms are from Motorola's
GPL-2.0 vendor-mediatek-kernel_modules-mtkcam source, commit 581e4356...,
cam_cal/src_v4l2/custom/camera_project/oulu/mot_*_eeprom.c and
cam_cal/src_v4l2/custom/cam_cal_config.c.  The dump itself is per-device
calibration data: never commit it or paste serial numbers.

Read the dump off the user's own device with a read-only interface (for
example an nvmem/i2c dump) and pass the raw 0x0000-based EEPROM bytes here.
"""
import argparse
import struct
import sys

LAYOUTS = {
    "imx896": {
        "mnf": (0x0000, 38, 0x0026),
        "serial_off": 0x0016,
        "af": (0x0028, 24, 0x0040),
        "awb": (0x0042, 43, 0x006D),
        "lsc": (0x0C91, 1868, 0x13DD),
        "pdaf": [(0x13DF, 496, 0x19BB), (0x15CF, 1004, 0x19BD)],
        "pdaf_partial": [(0x2C39, 496, 0x3215), (0x2E29, 1004, 0x3217)],
        "af_sync": (0x19BF, 24, 0x19D7),
        "mtk_necessary": (0x19D9, 19, 0x19EC),
        "qsc": (0x19EE, 3072, 0x25EE),
        "spc": (0x25F0, 384, 0x2770),
        "ggc": None,
        "preload": 0x325B,
        "posture": False,
        "lens_map": {
            0x21: "38134A-400", 0x22: "39411A-400", 0x80: "505265A02",
            0x24: "39374A-400", 0x65: "Sunny39733A-400",
        },
    },
    "s5k3k1": {
        "mnf": (0x0000, 37, 0x0025),
        "serial_off": 0x0015,
        "af": (0x0027, 24, 0x003F),
        "awb": (0x0041, 43, 0x006C),
        "lsc": (0x0BC8, 1868, 0x1314),
        "pdaf": [(0x1316, 496, 0x18F2), (0x1506, 1004, 0x18F4)],
        "af_sync": (0x18F6, 24, 0x190E),
        "mtk_necessary": (0x1910, 18, 0x1922),
        "imx_spc_defined": (0x192A, 126, 0x19A8),
        "qsc": None, "spc": None, "ggc": None,
        "preload": 0x19E6, "posture": True, "lens_map": {},
    },
    "s5kjns": {
        "mnf": (0x0000, 37, 0x0025),
        "serial_off": 0x0015,
        "af": (0x0027, 24, 0x003F),
        "awb": (0x0041, 43, 0x006C),
        "lsc": (0x0BC8, 1868, 0x1314),
        "pdaf": [(0x1316, 496, 0x18F2), (0x1506, 1004, 0x18F4)],
        "af_sync": (0x18F6, 24, 0x190E),
        "mtk_necessary": (0x1910, 18, 0x1922),
        "ggc": (0x1924, 346, 0x1A7E),
        "qsc": None, "spc": None,
        "preload": 0x1A80, "posture": True, "lens_map": {},
    },
    "s5kjns_uw": {
        "mnf": (0x0000, 37, 0x0025),
        "serial_off": 0x0015,
        "af": (0x0027, 24, 0x003F),
        "awb": (0x0041, 43, 0x006C),
        "lsc": (0x0C96, 1868, 0x13E2),
        "pdaf": [(0x13E4, 496, 0x19C0), (0x15D4, 1004, 0x19C2)],
        "af_sync": (0x19C4, 24, 0x19DC),
        "mtk_necessary": (0x19DE, 18, 0x19F0),
        "ggc": (0x19F2, 346, 0x1B4C),
        "qsc": None, "spc": None,
        "preload": 0x1B4E, "posture": True, "lens_map": {},
    },
}


def crc_rev_byte(data):
    return (((data * 0x0802 & 0x22110) | (data * 0x8020 & 0x88440))
            * 0x10101 >> 16) & 0xFF


def crc16_variants(data):
    crc = crc_rev = 0
    for byte in data:
        tmp = byte
        tr = crc_rev_byte(byte)
        for _ in range(8):
            if ((crc & 0x8000) >> 8) ^ (tmp & 0x80):
                crc = ((crc << 1) ^ 0x8005) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
            tmp = (tmp << 1) & 0xFF
            if ((crc_rev & 0x8000) >> 8) ^ (tr & 0x80):
                crc_rev = ((crc_rev << 1) ^ 0x8005) & 0xFFFF
            else:
                crc_rev = (crc_rev << 1) & 0xFFFF
            tr = (tr << 1) & 0xFF
    crc_rev = (crc_rev_byte(crc_rev) << 8) | crc_rev_byte(crc_rev >> 8)
    return crc, crc_rev


def check_block(data, block, label):
    """Check (offset, length, crc_offset) and return (ok, blob)."""
    if block is None:
        return False, None
    off, length, crc_off = block
    if off + length > len(data):
        print("  %-14s MISSING (needs 0x%04x..0x%04x)" %
              (label, off, off + length - 1))
        return False, None
    blob = data[off:off + length]
    if crc_off + 2 > len(data):
        print("  %-14s data present, CRC missing at 0x%04x" %
              (label, crc_off))
        return False, blob
    ref = struct.unpack_from(">H", data, crc_off)[0]
    c1, c2 = crc16_variants(blob)
    ok = ref in (c1, c2)
    print("  %-14s off=0x%04x len=%d crc@0x%04x ref=0x%04x calc=0x%04x/0x%04x %s" %
          (label, off, length, crc_off, ref, c1, c2,
           "OK" if ok else "BAD"))
    return ok, blob


def u16be(data, off):
    return struct.unpack_from(">H", data, off)[0]


def decode(sensor, data, show_serial=False):
    cfg = LAYOUTS[sensor]
    print("sensor=%s dump=%d bytes (full preload=%d)" %
          (sensor, len(data), cfg["preload"]))
    ok, mnf = check_block(data, cfg["mnf"], "mnf")
    if len(data) >= cfg["mnf"][0] + cfg["mnf"][1] + 2:
        b = data
        # imx896 uses the project-specific parser (lens at 13, actuator 12);
        # the Samsung cameras use mot_do_manufacture_info (lens at 12,
        # actuator 11), see cam_cal_config.c.
        if sensor == "imx896":
            act_o, lens_o, mfr_o, fac_o, line_o, date_o = 12, 13, 14, 16, 18, 19
        else:
            act_o, lens_o, mfr_o, fac_o, line_o, date_o = 11, 12, 13, 15, 17, 18
        part = b[3:11].decode("ascii", "replace")
        lens_id = b[lens_o]
        print("  part_number=%r actuator_id=0x%02x lens_id=0x%02x(%s) "
              "manufacturer=%r factory=%r line=0x%02x date=20%02u%02u%02u" % (
                  part, b[act_o], lens_id,
                  cfg["lens_map"].get(lens_id, "unknown"),
                  b[mfr_o:mfr_o + 2].decode("ascii", "replace"),
                  b[fac_o:fac_o + 2].decode("ascii", "replace"),
                  b[line_o],
                  b[date_o], b[date_o + 1], b[date_o + 2]))
        if show_serial:
            so = cfg["serial_off"]
            print("  serial=%s" % b[so:so + 16].hex())
        else:
            print("  serial: <redacted> (use --show-serial)")

    ok, af = check_block(data, cfg["af"], "af")
    if ok:
        print("  AF macro_dist=%dmm macro_dac=%d inf_dist=%dmm inf_dac=%d" % (
            u16be(af, 0), u16be(af, 2) // 64,
            u16be(af, 4), u16be(af, 6) // 64))

    ok, awb = check_block(data, cfg["awb"], "awb")
    if ok:
        print("  AWB deviation=%d unit RG/BG/GrGb=%d/%d/%d gold=%d/%d/%d" % (
            awb[6],
            u16be(awb, 32) * 1000 // 16384,
            u16be(awb, 34) * 1000 // 16384,
            u16be(awb, 36) * 1000 // 16384,
            u16be(awb, 18) * 1000 // 16384,
            u16be(awb, 20) * 1000 // 16384,
            u16be(awb, 22) * 1000 // 16384))
        print("  AWB unit R/Gr/Gb/B=%d/%d/%d/%d gold=%d/%d/%d/%d (x64 codes)" % (
            u16be(awb, 24), u16be(awb, 26), u16be(awb, 28), u16be(awb, 30),
            u16be(awb, 10), u16be(awb, 12), u16be(awb, 14), u16be(awb, 16)))

    check_block(data, cfg["lsc"], "lsc")
    for i, blk in enumerate(cfg["pdaf"]):
        check_block(data, blk, "pdaf%d" % i)
    for i, blk in enumerate(cfg.get("pdaf_partial", [])):
        check_block(data, blk, "pdaf_partial%d" % i)
    check_block(data, cfg["af_sync"], "af_sync")
    ok, nec = check_block(data, cfg["mtk_necessary"], "mtk_necessary")
    if ok and cfg["posture"]:
        print("  AF posture inf=0x%04x macro=0x%04x temp=%dC" % (
            struct.unpack_from("<H", nec, 9)[0],
            struct.unpack_from("<H", nec, 11)[0], nec[17]))
    check_block(data, cfg.get("qsc"), "imx896_qsc")
    check_block(data, cfg.get("spc"), "imx896_spc")
    check_block(data, cfg.get("imx_spc_defined"), "s5k3k1_spc?")
    check_block(data, cfg.get("ggc"), "hw_ggc")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sensor", required=True, choices=sorted(LAYOUTS))
    ap.add_argument("dump", help="raw 0x0000-based EEPROM bytes")
    ap.add_argument("--show-serial", action="store_true",
                    help="print the 16-byte module serial (private data)")
    args = ap.parse_args()
    data = open(args.dump, "rb").read()
    decode(args.sensor, data, args.show_serial)


if __name__ == "__main__":
    main()
