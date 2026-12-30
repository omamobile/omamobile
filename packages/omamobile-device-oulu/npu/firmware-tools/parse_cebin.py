#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Parse the CE bin (APUSYS segment id9): 0xcec0de88 header, 3 x 0xcec0de00
# records, matching ATF apusys_setup_ce_bin()'s equal-length word copy to
# APU MMIO (see README.md / BRINGUP-READY.md).
import argparse, struct, sys, json

MAGIC_TINY = 0x58901690
HDR_MAGIC = 0xcec0de88
REC_MAGIC = 0xcec0de00


def load_seg(data, sid):
    off = data.find(struct.pack("<I", MAGIC_TINY))
    while off >= 0:
        if off + 24 > len(data):
            raise ValueError("segment header truncated at %#x" % off)
        magic, hl, pl, al, i, f5 = struct.unpack_from("<6I", data, off)
        if magic != MAGIC_TINY:
            break
        if hl < 24 or pl <= 0 or off + hl + pl > len(data):
            raise ValueError("bad segment header at %#x (hdr_len=%#x plen=%#x)"
                             % (off, hl, pl))
        if i == sid:
            return data[off + hl:off + hl + pl]
        off += hl + pl
    raise ValueError("segment not found")


def parse(ce):
    if len(ce) < 16:
        raise ValueError("CE bin too short: %d" % len(ce))
    magic, rec_off, total, count = struct.unpack_from("<4I", ce, 0)
    if magic != HDR_MAGIC:
        raise ValueError("CE bin bad magic %#x" % magic)
    if count == 0 or count > 16:
        raise ValueError("CE bin implausible record count %d" % count)
    if rec_off < 16 or rec_off + count * 12 > len(ce):
        raise ValueError("CE bin record offset out of range %#x" % rec_off)
    recs = []
    off = rec_off
    for idx in range(count):
        if off + 0x30 > len(ce):
            raise ValueError("CE record %d header out of range" % idx)
        hdr = struct.unpack_from("<12I", ce, off)
        rmagic, doff, size, job = hdr[0:4]
        if rmagic != REC_MAGIC:
            raise ValueError("CE record %d bad magic %#x" % (idx, rmagic))
        name = ce[off + 0x10:off + 0x18].split(b"\0", 1)[0].decode("ascii", "replace")
        dest, patch_addr, shift, mask, val = hdr[6:11]
        if doff < 0x30 or off + doff + size > len(ce):
            raise ValueError("CE record %d body out of range" % idx)
        if size % 4:
            raise ValueError("CE record %d body size %#x not a multiple of 4"
                             % (idx, size))
        body = ce[off + doff:off + doff + size]
        words = list(struct.unpack("<%dI" % (len(body) // 4), body))
        recs.append({"index": idx, "offset": off, "name": name, "job_id": job,
                     "data_off": doff, "size": size, "dest": dest,
                     "patch_addr": patch_addr, "patch_shift": shift,
                     "patch_mask": mask, "patch_val": val,
                     "words": words})
        off += doff + size
    return {"magic": hex(magic), "rec_off": rec_off, "total": total,
            "count": count, "records": recs, "end": off, "bin_len": len(ce)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image", nargs="?", help="apusys.img (uses segment id 9)")
    ap.add_argument("--seg", type=lambda x: int(x, 0), default=9)
    ap.add_argument("--json")
    a = ap.parse_args()
    if not a.image:
        ap.error("image required")
    data = open(a.image, "rb").read()
    ce = load_seg(data, a.seg)
    info = parse(ce)
    print("CE bin seg%d: len=%#x magic=%s rec_off=%#x total=%#x count=%d end=%#x"
          % (a.seg, info["bin_len"], info["magic"], info["rec_off"],
             info["total"], info["count"], info["end"]))
    for r in info["records"]:
        print("rec%d @%#x name=%r job=%d data_off=%#x size=%#x dest=%#x "
              "patch_addr=%#x shift=%#x mask=%#x val=%#x"
              % (r["index"], r["offset"], r["name"], r["job_id"], r["data_off"],
                 r["size"], r["dest"], r["patch_addr"], r["patch_shift"],
                 r["patch_mask"], r["patch_val"]))
        print("   first words:", " ".join("%08x" % w for w in r["words"][:8]))
        print("   last  words:", " ".join("%08x" % w for w in r["words"][-4:]))
    if a.json:
        json.dump(info, open(a.json, "w"), indent=2)
        print("wrote", a.json)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, struct.error) as e:
        sys.exit("parse_cebin: %s" % e)
