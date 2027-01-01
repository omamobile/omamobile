#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Offline parser for the MTK apusys.img wrapper and tinysys 0x58901690 container.
# Never copies firmware into the repository: extraction goes to --out (default ${HOME}/.cache/omamobile/npu-fw/seg).
import argparse, hashlib, json, math, os, struct, sys

MAGIC_PART = 0x58881688
MAGIC_TINY = 0x58901690
PART_HDR_SIZE = 0x200


def entropy(b):
    if not b:
        return 0.0
    c = {}
    for x in b:
        c[x] = c.get(x, 0) + 1
    n = len(b)
    return -sum((v / n) * math.log2(v / n) for v in c.values())


def sha(b):
    return hashlib.sha256(b).hexdigest()


def printable_ratio(b):
    return sum(1 for x in b if 32 <= x < 127) / max(1, len(b))


def parse_part_hdr(data):
    """Return dict for the 512-byte MTK part_hdr entry at offset 0."""
    if len(data) < PART_HDR_SIZE:
        raise ValueError("short part_hdr")
    magic, img_off = struct.unpack_from("<I", data, 0)[0], None
    if magic != MAGIC_PART:
        raise ValueError("bad part_hdr magic %#x" % magic)
    name = data[8:8 + 32].split(b"\0", 1)[0].decode("ascii", "replace")
    # Observed layout: magic, u32 0x001207c0 (part_hdr size/dsize field), name[32].
    # Payload always starts at the next 512-byte entry (0x200) here.
    m_img_size = struct.unpack_from("<I", data, 4)[0]
    return {"magic": hex(magic), "field4": hex(m_img_size), "name": name,
            "payload_offset": PART_HDR_SIZE}


def parse_inner(payload, base_off=0):
    """Walk the 0x58901690 segment chain. Returns (segments, end_offset)."""
    segs = []
    off = 0
    while off + 24 <= len(payload):
        magic, hdr_len, payload_len, align, seg_id, field5 = struct.unpack_from("<6I", payload, off)
        if magic != MAGIC_TINY:
            break
        if hdr_len < 24 or off + hdr_len + payload_len > len(payload):
            raise ValueError("segment %d out of bounds at %#x" % (seg_id, off))
        hdr_extra = payload[off + 24:off + hdr_len]
        body = payload[off + hdr_len:off + hdr_len + payload_len]
        segs.append({
            "seg_id": seg_id,
            "offset": off,
            "file_offset": base_off + off,
            "hdr_offset": off,
            "body_offset": off + hdr_len,
            "body_file_offset": base_off + off + hdr_len,
            "hdr_len": hdr_len,
            "payload_len": payload_len,
            "align": align,
            "field5": field5,
            "hdr_extra_hex": hdr_extra.hex(),
            "body_sha256": sha(body),
            "entropy": round(entropy(body), 4),
            "printable": round(printable_ratio(body), 4),
            "body": body,
        })
        off += hdr_len + payload_len
    return segs, off


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    default_out = os.path.expanduser("~/.cache/omamobile/npu-fw/seg")
    ap.add_argument("--out", default=default_out,
                    help="directory for extracted bodies (default ~/.cache/omamobile/npu-fw/seg)")
    ap.add_argument("--no-extract", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args()

    data = open(a.image, "rb").read()
    print("file: %d bytes sha256=%s" % (len(data), sha(data)))
    # Locate the first 0x58901690 (normally right after part_hdr at 0x200).
    tinys = data.find(struct.pack("<I", MAGIC_TINY))
    if tinys < 0:
        sys.exit("no 0x58901690 container found")
    part = parse_part_hdr(data)
    print("part_hdr: name=%r payload_offset=%#x field4=%s"
          % (part["name"], part["payload_offset"], part["field4"]))
    payload_end = data.find(struct.pack("<I", MAGIC_PART), tinys + 4)
    if payload_end < 0:
        payload_end = len(data)
    payload = data[tinys:payload_end]
    print("inner payload: file %#x..%#x (%d bytes) sha256=%s"
          % (tinys, payload_end, len(payload), sha(payload)))
    segs, end = parse_inner(payload, base_off=tinys)
    print("segments: %d, chain end=%#x payload_len=%#x trailing_in_payload=%d"
          % (len(segs), end, len(payload), len(payload) - end))
    for s in segs:
        print("  id=%-2d off=%#07x body_off=%#07x hdr=%#x len=%#x align=%#x field5=%#x "
              "H=%.3f print=%.2f sha=%s"
              % (s["seg_id"], s["offset"], s["body_offset"], s["hdr_len"],
                 s["payload_len"], s["align"], s["field5"], s["entropy"],
                 s["printable"], s["body_sha256"][:16]))
        if s["seg_id"] == 1 and s["field5"]:
            p = s["body"]
            f5 = s["field5"]
            print("    id1 split: prefix=%#x (H=%.3f) suffix=%#x (H=%.3f) suffix[:24]=%r"
                  % (f5, entropy(p[:f5]), len(p) - f5, entropy(p[f5:]),
                     p[f5:f5 + 24]))
    # Trailer after inner chain (part_hdr cert entry etc.).
    trailer = data[payload_end:]
    print("tail after inner container: %d bytes first16=%s"
          % (len(trailer), trailer[:16].hex()))

    if not a.no_extract:
        os.makedirs(a.out, exist_ok=True)
        for s in segs:
            fn = os.path.join(a.out, "seg%02d_off%x_len%x.bin"
                              % (s["seg_id"], s["offset"], s["payload_len"]))
            with open(fn, "wb") as f:
                f.write(s["body"])
        print("extracted segment bodies to", a.out)

    if a.json:
        out = {"file_sha256": sha(data), "part_hdr": part,
               "payload_sha256": sha(payload), "payload_file_offset": tinys,
               "payload_len": len(payload), "chain_end": end,
               "segments": [{k: v for k, v in s.items() if k != "body"} for s in segs]}
        with open(a.json, "w") as f:
            json.dump(out, f, indent=2)
        print("wrote", a.json)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, struct.error) as e:
        sys.exit("parse_apusys: %s" % e)
