#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# RVC-aware RV32 disassembler for apusys.img segments.
# Works around capstone desync on Andes custom-3 32-bit instructions by
# decoding each instruction individually (16- vs 32-bit by low bits) and
# advancing exactly 2 or 4 bytes, emitting .word/.half for undecodable words.
import argparse, struct, sys

try:
    from capstone import (Cs, CS_ARCH_RISCV, CS_MODE_RISCV32, CS_MODE_RISCVC)
except ImportError:
    sys.exit("capstone is required (pip install capstone)")

MAGIC_TINY = 0x58901690


def decode(buf, base=0):
    """Return list of (address, size, bytes, mnemonic, op_str); mnemonic=None for .word/.half."""
    md = Cs(CS_ARCH_RISCV, CS_MODE_RISCV32 | CS_MODE_RISCVC)
    md32 = Cs(CS_ARCH_RISCV, CS_MODE_RISCV32)
    out = []
    i = 0
    n = len(buf)
    while i + 2 <= n:
        w = struct.unpack_from("<H", buf, i)[0]
        if (w & 3) == 3:
            if i + 4 > n:
                break
            raw = buf[i:i + 4]
            ins = next(iter(md.disasm(raw, base + i)), None)
            if ins is None:
                ins = next(iter(md32.disasm(raw, base + i)), None)
            if ins is not None:
                out.append((base + i, 4, raw, ins.mnemonic, ins.op_str))
            else:
                out.append((base + i, 4, raw, ".word", "%#010x" % struct.unpack("<I", raw)[0]))
            i += 4
        else:
            raw = buf[i:i + 2]
            ins = next(iter(md.disasm(raw, base + i)), None)
            if ins is not None:
                out.append((base + i, 2, raw, ins.mnemonic, ins.op_str))
            else:
                out.append((base + i, 2, raw, ".half", "%#06x" % w))
            i += 2
    return out


def load_segment(img_path, seg_id):
    data = open(img_path, "rb").read()
    tinys = data.find(struct.pack("<I", MAGIC_TINY))
    if tinys < 0:
        raise ValueError("no 0x58901690 container in " + img_path)
    off = tinys
    while off >= 0:
        if off + 24 > len(data):
            raise ValueError("segment header truncated at %#x" % off)
        magic, hdr_len, plen, align, sid, f5 = struct.unpack_from("<6I", data, off)
        if magic != MAGIC_TINY:
            break
        if hdr_len < 24 or plen <= 0 or off + hdr_len + plen > len(data):
            raise ValueError("bad segment header at %#x (hdr_len=%#x plen=%#x)"
                             % (off, hdr_len, plen))
        if sid == seg_id:
            return data[off + hdr_len:off + hdr_len + plen]
        off += hdr_len + plen
    raise ValueError("segment id %d not found" % seg_id)


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--seg", type=lambda x: int(x, 0), help="tinysys segment id (e.g. 0,2,3)")
    g.add_argument("--raw", help="pre-extracted segment body file")
    ap.add_argument("image", nargs="?", help="apusys.img (with --seg)")
    ap.add_argument("--start", type=lambda x: int(x, 0), default=0)
    ap.add_argument("--len", type=lambda x: int(x, 0), default=0)
    ap.add_argument("--out")
    ap.add_argument("--stats", action="store_true")
    a = ap.parse_args()

    if a.raw:
        buf = open(a.raw, "rb").read()
    else:
        if not a.image:
            ap.error("image required with --seg")
        buf = load_segment(a.image, a.seg)
    base = 0
    # Segment body is addressed from 0 in this tool; --start/--len are body offsets.
    insns = decode(buf, 0)
    if a.stats:
        n = len(insns)
        bad = sum(1 for x in insns if x[3].startswith("."))
        print("# %d instructions, %d undecoded" % (n, bad))
    start = a.start
    end = start + a.len if a.len else len(buf)
    lines = []
    for addr, size, raw, mn, ops in insns:
        if addr < start or addr >= end:
            continue
        lines.append("%05x: %-10s %-9s %s" % (addr, raw.hex(), mn, ops))
    text = "\n".join(lines)
    if a.out:
        open(a.out, "w").write(text + "\n")
        print("wrote %s (%d insns)" % (a.out, len(lines)))
    else:
        print(text)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, struct.error) as e:
        sys.exit("disasm_rv32: %s" % e)
