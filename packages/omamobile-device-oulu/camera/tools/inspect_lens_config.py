#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Decode the oulu VCM/OIS configuration table inside a user's vendored
libcameracustom.lens.so (never commit the library or its decoded data).

This is a clean-room description of the exported table layout and the
I2CSettingForMovePos() per-sensor formatting, recovered statically from the
vendor library of the owner's firmware.  Pass the library path; the script
reads it, never writes it, and prints the four oulu VCM entries and the OIS
entry.  Proprietary data stays on the owner's machine.
"""
import argparse
import struct
import sys

# ELF64 section header type SHT_DYNSYM
SHT_DYNSYM = 11


class Elf:
    def __init__(self, path):
        self.d = open(path, "rb").read()
        if self.d[:4] != b"\x7fELF" or self.d[4] != 2:
            sys.exit("not an ELF64 file")
        self.shoff = struct.unpack_from("<Q", self.d, 0x28)[0]
        self.shentsize = struct.unpack_from("<H", self.d, 0x3A)[0]
        self.shnum = struct.unpack_from("<H", self.d, 0x3C)[0]
        self.sections = []
        for i in range(self.shnum):
            o = self.shoff + i * self.shentsize
            name, typ, flags, addr, off, size, link, info, align, entsz = \
                struct.unpack_from("<IIQQQQIIQQ", self.d, o)
            self.sections.append(dict(name=name, type=typ, addr=addr,
                                      off=off, size=size, link=link,
                                      entsize=entsz))
        self.syms = {}
        for s in self.sections:
            if s["type"] != SHT_DYNSYM:
                continue
            strtab = self.sections[s["link"]]
            for o in range(s["off"], s["off"] + s["size"], s["entsize"]):
                st_name, st_info, st_other, st_shndx, st_value, st_size = \
                    struct.unpack_from("<IBBHQQ", self.d, o)
                end = self.d.index(b"\0", strtab["off"] + st_name)
                name = self.d[strtab["off"] + st_name:end].decode()
                self.syms[name] = (st_value, st_size)

    def va_to_off(self, va):
        for s in self.sections:
            if s["addr"] and s["addr"] <= va < s["addr"] + s["size"]:
                return s["off"] + (va - s["addr"])
        sys.exit("no section for vaddr 0x%x" % va)


# Reverse-engineered constants from the oulu libcameracustom.lens.so.
OIS_ENTRY_SIZE = 44
VCM_ENTRY_SIZE = 264
VCM_LIST_SIZE = 16 * VCM_ENTRY_SIZE
OIS_LIST_SIZE = 16 * OIS_ENTRY_SIZE
VCM_SIDS = {
    0x7377: "AK7377-family (main_vcm)",
    0x9764: "GT9764-family (sub_vcm)",
    0x9800: "DW9800W-family (main2_vcm)",
    0x9784: "DW9784 (main3_vcm / tele OIS+AF)",
}


def emulate_i2c_setting(buf, sid):
    """Apply I2CSettingForMovePos(sid) field stores to an entry copy."""
    def sh(off, val):
        struct.pack_into("<H", buf, off, val & 0xFFFF)

    def sb(off, val):
        buf[off] = val & 0xFF

    if sid in (0x7377, 0x7316, 0x7375, 0x9825):
        sh(0x8A, 0x0101); sh(0x70, 2); struct.pack_into("<H", buf, 0x75, 1)
        sb(0x7A, 2); sb(0x7E, 0xFF); sb(0x82, 0); sb(0x86, 0xFF)
        struct.pack_into("<H", buf, 0x8F, 1); sb(0xA4, 1); sb(0x94, 0)
        sb(0x98, 0xFF); sb(0x9C, 6); sb(0xA0, 0xFF)
    elif sid in (0x9764, 0x9772, 0x9773, 0x9800):
        sh(0x70, 0x0302); sh(0x8A, 0x0401)
        struct.pack_into("<H", buf, 0x75, 1)
        sb(0x7A, 8); sb(0x7E, 0xFF); sb(0x82, 0); sb(0x86, 0xFF)
        struct.pack_into("<H", buf, 0x8F, 1); sb(0xA4, 1); sb(0x94, 0)
        sb(0x98, 0xFF); sb(0x9C, 0); sb(0xA0, 0xFF)
    elif sid == 0x9784:
        sh(0x70, 0xD002); sh(0x8A, 0x1301)
        struct.pack_into("<H", buf, 0x75, 1)
        sb(0x7A, 8); sb(0x7E, 0xFF); sb(0x82, 0); sb(0x86, 0xFF)
        struct.pack_into("<H", buf, 0x8F, 1); sb(0xA4, 1); sb(0x94, 0)
        sb(0x98, 0xFF); sb(0x9C, 0); sb(0xA0, 0xFF)
    elif sid in (0x8501, 0x8402):
        sh(0x70, 0x8402); sh(0x8A, 0x8501)
        struct.pack_into("<H", buf, 0x75, 1)
        sb(0x7A, 8); sb(0x7E, 0xFF); sb(0x82, 0); sb(0x86, 0xFF)
        struct.pack_into("<H", buf, 0x8F, 1); sb(0xA4, 1); sb(0x94, 0)
        sb(0x98, 0xFF); sb(0x9C, 0); sb(0xA0, 0xFF)


def decode_vcm(entry):
    w1, w2, sid = struct.unpack_from("<III", entry, 0)
    name = entry[12:44].split(b"\0")[0].decode("ascii", "replace")
    buf = bytearray(entry)
    emulate_i2c_setting(buf, sid)
    cfg = buf[0x38:0x38 + 208]
    ctrl_delay = struct.unpack_from("<I", cfg, 0)[0]
    wr = [list(cfg[4 + i * 3:7 + i * 3]) for i in range(16)]
    slave = struct.unpack_from("<I", cfg, 52)[0]
    sendnum = cfg[56]

    def fmt(k):
        o = 57 + k * 26
        return {
            "addrn": cfg[o + 4], "addr": list(cfg[o:o + 4]),
            "datan": cfg[o + 25], "ctrl": list(cfg[o + 5:o + 9]),
            "bitr": list(cfg[o + 9:o + 13]), "mask1": list(cfg[o + 13:o + 17]),
            "bitl": list(cfg[o + 17:o + 21]), "mask2": list(cfg[o + 21:o + 25]),
        }
    origin = struct.unpack_from("<I", cfg, 164)[0]
    steps = struct.unpack_from("<I", cfg, 168)[0]
    delay = struct.unpack_from("<I", cfg, 172)[0]
    rls = [list(cfg[176 + i * 3:179 + i * 3]) for i in range(8)]
    bits = struct.unpack_from("<ii", cfg, 200)
    return {
        "name": name, "sensor_id": w1, "sensor_id_hex": "0x%04x" % w1,
        "vcm_sid": "0x%04x" % sid, "vcm_family": VCM_SIDS.get(sid, "?"),
        "ctrl_delay_us": ctrl_delay, "slave_addr_8bit": "0x%02x" % slave,
        "slave_addr_7bit": "0x%02x" % (slave >> 1),
        "wr_table": [x for x in wr if any(x)],
        "wr_rls_table": [x for x in rls if any(x)],
        "send_num": sendnum, "fmt0": fmt(0), "fmt1": fmt(1),
        "origin_focus_pos": "0x%x" % origin, "move_steps": steps,
        "move_delay_us": delay, "vcm_bits": bits[0],
        "af_calib_bits": bits[1],
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("library", help="user's libcameracustom.lens.so")
    args = ap.parse_args()
    elf = Elf(args.library)

    def sym_addr(name):
        if name not in elf.syms:
            sys.exit("symbol %s missing" % name)
        return elf.syms[name][0]

    print("== VCM table (vcm_list_0) ==")
    base = sym_addr("vcm_list_0")
    found = 0
    for i in range(16):
        va = base + i * VCM_ENTRY_SIZE
        off = elf.va_to_off(va)
        entry = elf.d[off:off + VCM_ENTRY_SIZE]
        w1 = struct.unpack_from("<I", entry, 0)[0]
        name = entry[12:44].split(b"\0")[0].decode("ascii", "replace")
        if w1 in (0, 0xFFFF) and name in ("", "Dummy"):
            continue
        found += 1
        cfg = decode_vcm(entry)
        print("entry %d:" % i)
        for k, v in cfg.items():
            print("  %-20s %s" % (k + ":", v))
    print("total VCM entries: %d" % found)

    if "ois_list_0" in elf.syms:
        print("== OIS table (ois_list_0) ==")
        base = sym_addr("ois_list_0")
        for i in range(16):
            va = base + i * OIS_ENTRY_SIZE
            off = elf.va_to_off(va)
            w1, w2, sid = struct.unpack_from("<III", elf.d, off)
            name = elf.d[off + 12:off + 44].split(b"\0")[0].decode(
                "ascii", "replace")
            if w1 in (0, 0xFFFF) and name in ("", "Dummy"):
                continue
            print("entry %d: sensor_id=0x%04x ois_sid=0x%04x name=%s" %
                  (i, w1, sid, name))


if __name__ == "__main__":
    main()
