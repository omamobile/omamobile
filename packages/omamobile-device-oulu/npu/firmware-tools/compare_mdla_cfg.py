#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Reconstruct MDLA firmware arrays from Motorola GPL mdla_cfg_data.h and compare
# them with the plaintext MDLA boot/main segments (id2/id3) of apusys.img.
# No firmware bytes are written; needs both files on the local machine.
import argparse, hashlib, re, struct, sys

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


def parse_c_header(path):
    s = open(path).read()
    arrs = {}
    for m in re.finditer(r"unsigned char\s+(\w+)\s*\[\s*\]\s*=\s*\{", s):
        name = m.group(1)
        start = m.end()
        end = s.index("};", start)
        body = s[start:end]
        arrs[name] = bytes(int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]{1,2})", body))
    sections = []
    for m in re.finditer(r"\{(\w+),\s*sizeof\(\1\),\s*(0x[0-9a-fA-F]+)\}", s):
        sections.append((m.group(1), int(m.group(2), 16)))
    return arrs, sections


def longest_prefix_equal(a, b):
    n = min(len(a), len(b))
    for i in range(n):
        if a[i] != b[i]:
            return i
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="apusys.img")
    ap.add_argument("cfg_h", help="GPL mdla/platform/rv/mdla_cfg_data.h")
    a = ap.parse_args()
    data = open(a.image, "rb").read()
    seg2 = load_seg(data, 2)
    seg3 = load_seg(data, 3)
    arrs, sections = parse_c_header(a.cfg_h)
    print("stock seg2 (mdla bootcode): len=%#x sha=%s" % (len(seg2), hashlib.sha256(seg2).hexdigest()[:16]))
    print("stock seg3 (mdla maincode): len=%#x sha=%s" % (len(seg3), hashlib.sha256(seg3).hexdigest()[:16]))
    for name, arr in arrs.items():
        print("GPL %-16s len=%#x sha=%s" % (name, len(arr), hashlib.sha256(arr).hexdigest()[:16]))
    eq = longest_prefix_equal(arrs.get("cfg_init", b""), seg2)
    print("cfg_init vs seg2: common prefix %#x bytes (GPL len %#x, stock len %#x)"
          % (eq, len(arrs.get("cfg_init", b"")), len(seg2)))
    # 32-byte anchor diagonal mapping for maincode sections vs seg3
    for name, arr in arrs.items():
        if name == "cfg_init":
            continue
        from collections import Counter
        pos = {}
        for i in range(0, len(seg3) - 32, 4):
            pos.setdefault(seg3[i:i + 32], []).append(i)
        diag = Counter()
        hits = 0
        for i in range(0, len(arr) - 32, 8):
            ch = arr[i:i + 32]
            if ch in pos:
                for j in pos[ch]:
                    diag[j - i] += 1
                    hits += 1
        print("%-16s 32B anchor hits=%d top diagonals(seg3-gpl)=%s"
              % (name, hits, [(hex(d), c) for d, c in diag.most_common(4)]))
    if sections:
        print("cfg_main_section table (GPL):", [(n, hex(o)) for n, o in sections])


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, struct.error) as e:
        sys.exit("compare_mdla_cfg: %s" % e)
