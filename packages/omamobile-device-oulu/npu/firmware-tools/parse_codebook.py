#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Parse the plaintext log codebook ("codebook = [...]") stored at the end of
# APUSYS segment id1 (field5 bytes into the segment body).
import argparse, json, struct, sys

MAGIC_TINY = 0x58901690


def load_seg(data, sid):
    off = data.find(struct.pack("<I", MAGIC_TINY))
    while off + 24 <= len(data):
        magic, hl, pl, al, i, f5 = struct.unpack_from("<6I", data, off)
        if magic != MAGIC_TINY:
            break
        if i == sid:
            return data[off + hl:off + hl + pl], f5
        off += hl + pl
    raise ValueError("segment not found")


def parse(text):
    """Return list of entries; each is a list of lines in the python-like list."""
    lines = text.split("\n")
    assert lines[0].startswith("codebook = [")
    entries = []
    cur = None
    for ln in lines[1:]:
        if ln == "[":
            cur = []
        elif ln in ("]", "],"):
            if cur is not None:
                entries.append(cur)
            cur = None
        elif cur is not None:
            cur.append(ln)
    return entries


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--json")
    ap.add_argument("--module", help="print format strings for one module (e.g. MDLA_V35)")
    a = ap.parse_args()
    data = open(a.image, "rb").read()
    body, f5 = load_seg(data, 1)
    if not f5:
        sys.exit("segment id1 field5 is 0 (no codebook split?)")
    suffix = body[f5:]
    text = suffix.decode("latin1")
    entries = parse(text)
    modules = [e for e in entries if len(e) > 1]
    print("segment id1: body=%#x field5=%#x suffix=%#x entries=%d nonempty=%d"
          % (len(body), f5, len(suffix), len(entries), len(modules)))
    print("non-empty tables: id/name/fmt_strings")
    out = []
    for e in modules:
        mod = e[1] if len(e) > 1 else ""
        fmts = e[2:]
        out.append({"id": int(e[0]), "module": mod, "formats": fmts})
    # aggregate duplicate module names (APU_TOP3 appears multiple times)
    agg = {}
    for m in out:
        agg.setdefault(m["module"], 0)
        agg[m["module"]] += len(m["formats"])
    for name, n in sorted(agg.items(), key=lambda kv: kv[0]):
        print("  %-16s %4d" % (name, n))
    if a.module:
        for m in out:
            if m["module"] == a.module:
                print("--- %s (id %d) ---" % (m["module"], m["id"]))
                for f in m["formats"]:
                    print(f)
    if a.json:
        json.dump({"field5": f5, "tables": out}, open(a.json, "w"), indent=2)
        print("wrote", a.json)


if __name__ == "__main__":
    main()
