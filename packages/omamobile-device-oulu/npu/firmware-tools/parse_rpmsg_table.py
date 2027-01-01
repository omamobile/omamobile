#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Locate and dump the APU RV33 rpmsg/IPI service table in apusys.img segment 0:
# 23 packed {u32 name_ptr; u32 flags} entries indexed by APU IPI id 0..22
# (found at body offset 0x124e0 in the stock AULU image; scanner is generic).
import argparse, struct, sys

MAGIC_TINY = 0x58901690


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


def cstr(buf, off, maxlen=48):
    if not (0 <= off < len(buf)):
        return None
    end = buf.find(b"\0", off, min(len(buf), off + maxlen))
    if end < 0:
        return None
    s = buf[off:end]
    if not s or any(c < 0x20 or c > 0x7e for c in s):
        return None
    return s.decode("ascii")


def find_table(s0):
    """Best contiguous run of >=20 entries {ptr->printable string, small flags}."""
    best = []
    n = len(s0)
    i = 0
    while i + 8 <= n:
        w, f = struct.unpack_from("<II", s0, i)
        s = cstr(s0, w) if 0 < w < n and f <= 0xffff else None
        if s and len(s) >= 3 and all(32 <= ord(c) < 127 for c in s) and \
           (s.isascii() and (s.replace("-", "").replace("_", "").isalnum() or s == "name-service")):
            # walk run
            run = []
            j = i
            while j + 8 <= n:
                w2, f2 = struct.unpack_from("<II", s0, j)
                s2 = cstr(s0, w2) if 0 < w2 < n and f2 <= 0xffff else None
                if not s2 or len(s2) < 3:
                    break
                if not (s2.isascii() and (s2.replace("-", "").replace("_", "").isalnum() or s2 == "name-service")):
                    break
                run.append((j, w2, f2, s2))
                j += 8
            if len(run) > len(best):
                best = run
            i = j if run else i + 4
        else:
            i += 4
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="apusys.img")
    ap.add_argument("--seg", type=lambda x: int(x, 0), default=0)
    ap.add_argument("--json")
    a = ap.parse_args()
    data = open(a.image, "rb").read()
    s0 = load_seg(data, a.seg)
    run = find_table(s0)
    if not run:
        sys.exit("no rpmsg/IPI service table found")
    print("candidate table: body %#x..%#x entries=%d"
          % (run[0][0], run[-1][0] + 8, len(run)))
    import json
    out = []
    for idx, (off, ptr, flags, name) in enumerate(run):
        print("  id=%-2d @%#07x name_ptr=%#x flags=%#x (%d) name=%s"
              % (idx, off, ptr, flags, flags, name))
        out.append({"id": idx, "offset": off, "name_ptr": ptr,
                    "flags": flags, "name": name})
    if a.json:
        json.dump(out, open(a.json, "w"), indent=2)
        print("wrote", a.json)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, struct.error) as e:
        sys.exit("parse_rpmsg_table: %s" % e)
