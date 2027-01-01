#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""load_apusys_segments.py - offline validator + owner-local firmware segment
loader for the oulu (MT6878) stock `apusys.img`.

It validates the MTK part_hdr (`0x58881688`) outer stock image and also the
derived inner `0x58901690` segment container alone (the form staged at
`/lib/firmware/updates/mediatek/apusys.img` for the kernel `mtk-apu-fw`
diagnostic validator). It checks the `0x58901690` segment chain and required
plaintext APU/MDLA segments (id0 APU RV33, id2 MDLA bootcode, id3 MDLA
maincode, id9 CE bin), and can write owner-local staging files
`mdla_v3_5_cfg0.bin` (0x400) / `mdla_v3_5_cfg1.bin` (0xFF00) for the kernel
driver's optional owner-staged path. No firmware bytes are copied into this
repository; --out must point outside the repository. Run --selftest to
exercise the parser/loader on synthetic data with no vendor image.
"""
import argparse
import hashlib
import json
import os
import struct
import sys
import tempfile

MAGIC_PART = 0x58881688
MAGIC_TINY = 0x58901690
MAGIC_CE = 0xcec0de88
MAGIC_CE_REC = 0xcec0de00
PART_HDR_SIZE = 0x200
CFG0_SIZE = 0x400
CFG1_SIZE = 0xFF00
REQUIRED_SEGS = (0, 2, 3, 9)
SEG_HDR_SIZE = 24
MAX_SEGMENTS = 8
MAX_SEG_HDR_LEN = 0x10000  # kernel mtk-apu-fw.c limit


def sha(b):
    return hashlib.sha256(b).hexdigest()


def align_up(v, a):
    return (v + a - 1) & ~(a - 1)


def repo_root(start=None):
    """Return the git checkout root containing *start*, or None if not in one.

    This works for both source checkouts and the installed tree (where the
    script is under /usr/lib/omamobile-npu/firmware-tools and no .git exists).
    """
    path = os.path.realpath(start or os.path.dirname(__file__))
    if os.path.isfile(path):
        path = os.path.dirname(path)
    while True:
        if os.path.exists(os.path.join(path, ".git")):
            return path
        parent = os.path.dirname(path)
        if parent == path:
            return None
        path = parent


def inside(path, root):
    if root is None:
        return False
    path = os.path.realpath(path)
    root = os.path.realpath(root)
    if root == os.sep:
        return path == root or path.startswith(os.sep)
    return path == root or path.startswith(root + os.sep)


def inside_repo(path):
    """True if *path* is inside any git checkout or this repo checkout."""
    target = os.path.realpath(path)
    root = repo_root(target)
    if root is not None:
        return inside(target, root)
    own = repo_root(__file__)
    return own is not None and inside(target, own)


class ImageError(ValueError):
    pass


def parse_cebin(body, strict=True):
    if len(body) < 0x20:
        raise ImageError("CE bin too short: %d" % len(body))
    magic, rec_off, total, count = struct.unpack_from("<4I", body, 0)
    if magic != MAGIC_CE:
        raise ImageError("CE bin bad magic %#x" % magic)
    if count == 0 or count > 16:
        raise ImageError("CE bin implausible record count %d" % count)
    if rec_off < 16 or rec_off + count * 12 > len(body):
        raise ImageError("CE bin record offset out of range %#x" % rec_off)
    off = rec_off
    recs = []
    for idx in range(count):
        if off + 0x30 > len(body):
            raise ImageError("CE record %d header out of range" % idx)
        hdr = struct.unpack_from("<12I", body, off)
        rmagic, doff, size, job = hdr[0:4]
        if rmagic != MAGIC_CE_REC:
            raise ImageError("CE record %d bad magic %#x" % (idx, rmagic))
        if doff < 0x30 or doff + size > len(body) or off + doff + size > len(body):
            raise ImageError("CE record %d body out of range" % idx)
        name = body[off + 0x10:off + 0x18].split(b"\0", 1)[0]
        try:
            name_s = name.decode("ascii")
        except UnicodeDecodeError:
            name_s = ""
        if strict and (not name_s or any(ord(c) < 0x20 or ord(c) > 0x7e for c in name_s)):
            raise ImageError("CE record %d bad name" % idx)
        recs.append({
            "index": idx,
            "offset": off,
            "name": name_s,
            "job_id": job,
            "data_off": doff,
            "size": size,
            "dest": hdr[6],
            "patch_addr": hdr[7],
            "patch_shift": hdr[8],
            "patch_mask": hdr[9],
            "patch_val": hdr[10],
            "body_sha256": sha(body[off + doff:off + doff + size]),
        })
        off += doff + size
    return {"magic": hex(magic), "rec_off": rec_off, "total": total,
            "count": count, "records": recs, "end": off, "bin_len": len(body)}


def _parse_segments(payload, strict=True, file_base=0):
    """Walk the 0x58901690 segment chain in payload; return segs/off/by_id/ce/cfg."""
    if len(payload) < SEG_HDR_SIZE:
        raise ImageError("payload too short")
    segs = []
    off = 0
    while off + SEG_HDR_SIZE <= len(payload):
        magic, hdr_len, plen, align, seg_id, field5 = struct.unpack_from("<6I", payload, off)
        if magic != MAGIC_TINY:
            break
        if hdr_len < SEG_HDR_SIZE or hdr_len > MAX_SEG_HDR_LEN:
            raise ImageError("segment id%d bad hdr_len %#x" % (seg_id, hdr_len))
        if plen == 0 or off + hdr_len + plen > len(payload):
            raise ImageError("segment id%d out of bounds at %#x" % (seg_id, off))
        if len(segs) >= MAX_SEGMENTS:
            raise ImageError("too many segments (kernel max %d)" % MAX_SEGMENTS)
        body_off = off + hdr_len
        body = payload[body_off:body_off + plen]
        segs.append({
            "seg_id": seg_id,
            "offset": off,
            "file_offset": file_base + off,
            "body_offset": body_off,
            "body_file_offset": file_base + body_off,
            "hdr_len": hdr_len,
            "payload_len": plen,
            "align": align,
            "field5": field5,
            "body_sha256": sha(body),
            "body": body,
        })
        off += hdr_len + plen
    if strict and off != len(payload):
        raise ImageError("segment chain end %#x != payload length %#x" % (off, len(payload)))
    if not segs:
        raise ImageError("no segments parsed")

    ids = [s["seg_id"] for s in segs]
    if len(set(ids)) != len(ids):
        raise ImageError("duplicate segment ids: %s" % ids)
    missing = [i for i in REQUIRED_SEGS if i not in ids]
    if missing:
        raise ImageError("missing required segment ids: %s" % missing)
    by_id = {s["seg_id"]: s for s in segs}

    if strict:
        # Stock segment sanity checks tied to the stock MDLA firmware layout.
        if by_id[2]["payload_len"] > CFG0_SIZE:
            raise ImageError("MDLA bootcode seg2 (%#x) exceeds cfg0 (%#x)"
                             % (by_id[2]["payload_len"], CFG0_SIZE))
        if by_id[3]["payload_len"] > CFG1_SIZE:
            raise ImageError("MDLA maincode seg3 (%#x) exceeds cfg1 (%#x)"
                             % (by_id[3]["payload_len"], CFG1_SIZE))
        if 1 in by_id:
            f5 = by_id[1]["field5"]
            if not (0 < f5 < by_id[1]["payload_len"]):
                raise ImageError("seg1 field5 split %#x invalid for len %#x"
                                 % (f5, by_id[1]["payload_len"]))
            if not by_id[1]["body"][f5:].startswith(b"codebook = ["):
                raise ImageError("seg1 suffix does not start with codebook table")
    ce = parse_cebin(by_id[9]["body"], strict=strict)
    cfg0 = by_id[2]["body"] + b"\0" * (CFG0_SIZE - by_id[2]["payload_len"])
    cfg1 = by_id[3]["body"] + b"\0" * (CFG1_SIZE - by_id[3]["payload_len"])
    return segs, off, ids, by_id, ce, cfg0, cfg1


def _cfg_manifest(cfg0, cfg1):
    return {
        "cfg0_name": "mdla_v3_5_cfg0.bin",
        "cfg0_size": len(cfg0),
        "cfg0_sha256": sha(cfg0),
        "cfg0_source_seg": 2,
        "cfg1_name": "mdla_v3_5_cfg1.bin",
        "cfg1_size": len(cfg1),
        "cfg1_sha256": sha(cfg1),
        "cfg1_source_seg": 3,
    }


def parse_image(data, strict=True):
    """Validate and describe an apusys.img: stock outer part_hdr or the inner
    0x58901690 container alone (the file staged as /lib/firmware/updates/
    mediatek/apusys.img for the mtk-apu-fw diagnostic validator). Returns a
    manifest dict; second element is the cfg/extracted blobs dict."""
    if len(data) < 4:
        raise ImageError("image too short")
    first = struct.unpack_from("<I", data, 0)[0]
    if first == MAGIC_TINY:
        segs, off, ids, by_id, ce, cfg0, cfg1 = _parse_segments(
            data, strict=strict, file_base=0)
        manifest = {
            "ok": True,
            "container": "inner-0x58901690",
            "input_size": len(data),
            "input_sha256": sha(data),
            "part_hdr": None,
            "payload_offset": 0,
            "payload_len": len(data),
            "payload_sha256": sha(data),
            "chain_end": off,
            "trailer": {"size": 0, "part_hdr": False, "name": None},
            "segments": [{k: v for k, v in s.items() if k != "body"} for s in segs],
            "segments_present": sorted(ids),
            "required_present": True,
            "ce_bin": ce,
            "mdla_cfg": _cfg_manifest(cfg0, cfg1),
            "staging_install_dir": "/lib/firmware/updates/mediatek/",
            "notes": [
                "derived inner 0x58901690 container (no outer 0x58881688 part_hdr)",
                "matches mtk-apu-fw.c request_firmware() diagnostic validation",
                "cfg0/cfg1 are owner-derived only; never commit these binaries",
            ],
        }
        return manifest, {"cfg0": cfg0, "cfg1": cfg1, "by_id": by_id}
    if len(data) < 8:
        raise ImageError("image too short for part_hdr (%d bytes)" % len(data))
    pmagic, field4 = struct.unpack_from("<2I", data, 0)
    if pmagic != MAGIC_PART:
        raise ImageError("bad part_hdr magic %#x" % pmagic)
    name_raw = data[8:8 + 32].split(b"\0", 1)[0]
    try:
        part_name = name_raw.decode("ascii")
    except UnicodeDecodeError:
        raise ImageError("non-ascii part_hdr name")
    if not part_name:
        raise ImageError("empty part_hdr name")

    tinys = data.find(struct.pack("<I", MAGIC_TINY), PART_HDR_SIZE)
    if tinys < 0:
        raise ImageError("no 0x58901690 segment container found")
    if tinys != PART_HDR_SIZE:
        # Stock layout has the container immediately after the 512-byte part
        # header; accept odd layouts only if explicitly non-strict.
        if strict:
            raise ImageError("container at %#x, expected %#x" % (tinys, PART_HDR_SIZE))

    payload_end = None
    if field4 > 0 and tinys + field4 <= len(data):
        cand = tinys + field4
        if cand == len(data) or (cand + 4 <= len(data) and
                                 struct.unpack_from("<I", data, cand)[0] == MAGIC_PART):
            payload_end = cand
    if payload_end is None:
        nxt = data.find(struct.pack("<I", MAGIC_PART), tinys + 4)
        payload_end = nxt if nxt >= 0 else len(data)
        if strict and field4 and payload_end != tinys + field4:
            raise ImageError("part_hdr field4=%#x disagrees with payload_end=%#x"
                             % (field4, payload_end - tinys))
    payload = data[tinys:payload_end]
    segs, off, ids, by_id, ce, cfg0, cfg1 = _parse_segments(
        payload, strict=strict, file_base=tinys)

    trailer = data[payload_end:]
    trailer_info = {"size": len(trailer), "part_hdr": False, "name": None}
    if len(trailer) >= PART_HDR_SIZE:
        tmagic = struct.unpack_from("<I", trailer, 0)[0]
        trailer_info["part_hdr"] = (tmagic == MAGIC_PART)
        if tmagic == MAGIC_PART:
            trailer_info["name"] = trailer[8:40].split(b"\0", 1)[0].decode("ascii", "replace")
        elif strict:
            raise ImageError("trailer has no part_hdr magic")
    elif strict:
        raise ImageError("trailer too short (%d bytes)" % len(trailer))

    manifest = {
        "ok": True,
        "container": "outer-0x58881688",
        "input_size": len(data),
        "input_sha256": sha(data),
        "part_hdr": {"magic": hex(pmagic), "field4": field4,
                     "payload_len": field4, "name": part_name},
        "payload_offset": tinys,
        "payload_len": len(payload),
        "payload_sha256": sha(payload),
        "chain_end": off,
        "trailer": trailer_info,
        "segments": [{k: v for k, v in s.items() if k != "body"} for s in segs],
        "segments_present": sorted(ids),
        "required_present": True,
        "ce_bin": ce,
        "mdla_cfg": _cfg_manifest(cfg0, cfg1),
        "staging_install_dir": "/lib/firmware/mediatek/",
        "notes": [
            "cfg0 = seg2 stock bootcode (0x280 B) zero-padded to 0x400",
            "cfg1 = seg3 stock maincode (0xc820 B) at offset 0, zero-padded to 0xFF00",
            "stock DT has no boot-method; owner-stage only if hardware shows MDLA cfg missing",
            "never commit these binaries or this image to a repository",
        ],
    }
    return manifest, {"cfg0": cfg0, "cfg1": cfg1, "by_id": by_id}


def parse_kernel_staged(data, strict=True):
    """Parse a file staged for the kernel mtk-apu-fw validator: it must be
    the inner 0x58901690 container (no outer part_hdr wrapper), with at most
    8 segments and hdr_len <= 0x10000."""
    if len(data) < SEG_HDR_SIZE:
        raise ImageError("kernel staged image too short")
    if struct.unpack_from("<I", data, 0)[0] != MAGIC_TINY:
        raise ImageError("kernel staged image must start with 0x58901690 "
                         "(outer part_hdr wrapper is rejected by mtk-apu-fw.c)")
    return parse_image(data, strict=strict)


def fail(msg):
    print(json.dumps({"ok": False, "error": msg}), file=sys.stdout)
    return 1


def do_selftest():
    checks = 0

    def check(cond, msg):
        nonlocal checks
        checks += 1
        if not cond:
            raise AssertionError(msg)

    def make_image(seg_defs, *, field4=None, part_magic=MAGIC_PART,
                   trailer=True, hdr_lens=None):
        payload = bytearray()
        for sid, body, f5 in seg_defs:
            hdr_len = (hdr_lens or {}).get(
                sid, 0x20 if sid in (0, 2, 3, 9) else 0x18)
            hdr = struct.pack("<6I", MAGIC_TINY, hdr_len, len(body), 0x10,
                              sid, f5)
            hdr += b"\0" * (hdr_len - 24)
            payload += hdr + body
        if field4 is None:
            field4 = len(payload)
        out = bytearray()
        ph = struct.pack("<2I", part_magic, field4) + b"tinysys-apusys-RV33_A".ljust(32, b"\0")
        out += ph.ljust(PART_HDR_SIZE, b"\0")
        out += payload
        if trailer:
            th = struct.pack("<2I", MAGIC_PART, 0x20) + b"cert1".ljust(32, b"\0")
            out += th.ljust(PART_HDR_SIZE, b"\0")
        return bytes(out)

    def make_ce():
        rec_body = b"\x11\x22\x33\x44" * 4
        rec_hdr = struct.pack("<4I", MAGIC_CE_REC, 0x30, len(rec_body), 1)
        rec_hdr += b"RCX_MDLA".ljust(8, b"\0")
        rec_hdr += struct.pack("<6I", 0x190a4400, 0x190a0050, 0x10,
                               0xffff, 0x1100, 0)
        rec = rec_hdr + rec_body
        hdr = struct.pack("<4I", MAGIC_CE, 0x10, 0x10 + len(rec), 1)
        return hdr + rec

    def make_segs():
        s1_suffix = b"codebook = [\n]\n\0"
        s1 = b"\xaa" * 16 + s1_suffix
        return [
            (0, b"\x13\x00\x00\x00" * 64, 0),
            (1, s1, 16),
            (2, b"\x37\x01\x00\x00" * 16, 0),
            (3, b"\xef\x00\x00\x00" * 64, 0),
            (4, b"\x55" * 32, 0),
            (9, make_ce(), 0),
            (10, b"\x66" * 16, 0),
        ]

    tmp = tempfile.mkdtemp(prefix="apusys-loader-selftest-")
    try:
        img = make_image(make_segs())
        m, blobs = parse_image(img)
        check(m["ok"] and m["payload_offset"] == PART_HDR_SIZE, "parse basic")
        # Derived inner 0x58901690 container alone (staged /lib/firmware/updates)
        payload_len = m["part_hdr"]["payload_len"]
        inner = img[PART_HDR_SIZE:PART_HDR_SIZE + payload_len]
        mi, blobs_i = parse_image(inner)
        check(mi["ok"] and mi["container"] == "inner-0x58901690" and
              mi["payload_offset"] == 0 and mi["chain_end"] == len(inner),
              "parse inner container")
        check(mi["mdla_cfg"]["cfg0_sha256"] == m["mdla_cfg"]["cfg0_sha256"] and
              mi["mdla_cfg"]["cfg1_sha256"] == m["mdla_cfg"]["cfg1_sha256"],
              "inner cfg hashes match outer")
        check(blobs_i["by_id"][0]["body"] == blobs["by_id"][0]["body"] and
              blobs_i["by_id"][3]["body"] == blobs["by_id"][3]["body"],
              "inner segment bodies match outer")
        mk, _blobs_k = parse_kernel_staged(inner)
        check(mk["ok"] and mk["container"] == "inner-0x58901690",
              "kernel-staged accepts inner container")
        try:
            parse_kernel_staged(img)
            raise AssertionError("expected kernel-staged outer rejection")
        except ImageError:
            check(True, "kernel-staged rejects outer wrapper")
        check(len(blobs["cfg0"]) == CFG0_SIZE and
              len(blobs["cfg1"]) == CFG1_SIZE, "cfg sizes")
        check(blobs["cfg0"][:64] == b"\x37\x01\x00\x00" * 16, "cfg0 seg2")
        check(blobs["cfg1"][:256] == b"\xef\x00\x00\x00" * 64, "cfg1 seg3")
        check(blobs["cfg1"][256:] == b"\0" * (CFG1_SIZE - 256),
              "cfg1 zero pad")
        check(m["ce_bin"]["count"] == 1 and
              m["ce_bin"]["records"][0]["name"] == "RCX_MDLA", "CE parse")
        check(m["trailer"]["name"] == "cert1", "trailer cert")

        out = os.path.join(tmp, "out")
        os.makedirs(out)
        p0 = os.path.join(out, "mdla_v3_5_cfg0.bin")
        p1 = os.path.join(out, "mdla_v3_5_cfg1.bin")
        open(p0, "wb").write(blobs["cfg0"])
        open(p1, "wb").write(blobs["cfg1"])
        check(os.path.getsize(p0) == CFG0_SIZE and
              os.path.getsize(p1) == CFG1_SIZE, "staged files")

        bad_cases = [
            ("bad part magic", make_image(make_segs(), part_magic=0x12345678)),
            ("missing seg3", make_image([s for s in make_segs() if s[0] != 3])),
            ("truncated", img[:0x200 + 40]),
            ("bad CE", make_image([
                (0, b"\x01" * 8, 0), (2, b"\x02" * 8, 0),
                (3, b"\x03" * 8, 0), (9, b"notcebin" * 4, 0)])),
            ("bad seg1 split", make_image([
                (0, b"\x01" * 8, 0), (1, b"\x02" * 32, 999),
                (2, b"\x02" * 8, 0), (3, b"\x03" * 8, 0),
                (9, make_ce(), 0)])),
            ("oversized seg2", make_image([
                (0, b"\x01" * 8, 0), (1, b"x" * 32, 8),
                (2, b"\x02" * (CFG0_SIZE + 4), 0), (3, b"\x03" * 8, 0),
                (9, make_ce(), 0)])),
            ("too many segments", make_image(make_segs() + [
                (11, b"\x01" * 8, 0), (12, b"\x02" * 8, 0)])),
            ("oversized hdr_len", make_image(
                make_segs(), hdr_lens={0: MAX_SEG_HDR_LEN + 1})),
        ]
        for name, bad in bad_cases:
            try:
                parse_image(bad)
                raise AssertionError("expected failure: " + name)
            except ImageError:
                check(True, name)

        # --out guard: repository path must be refused. Test inside() with a
        # synthetic root so the selftest also passes from the installed tree
        # (where there is no .git checkout and repo_root() returns None).
        fake_repo = os.path.join(tmp, "repo")
        os.makedirs(fake_repo)
        check(inside(os.path.join(fake_repo, "x"), fake_repo),
              "repo guard detects repo path")
        check(not inside(os.path.join(tmp, "other"), fake_repo),
              "repo guard allows non-repo path")
        check(repo_root(fake_repo) is None, "no .git -> no repo root")
        os.makedirs(os.path.join(fake_repo, ".git"))
        check(repo_root(fake_repo) == fake_repo,
              "git checkout root detected")
        own = repo_root(__file__)
        if own is not None:
            check(inside(os.path.join(own, "device", "oulu", "npu", "x"), own),
                  "tool repo guard detects own checkout")
            check(not inside(os.path.join(tmp, "x"), own),
                  "tool repo guard allows /tmp")
        else:
            check(not inside(os.path.join(tmp, "x"), fake_repo),
                  "installed guard allows non-repo path")
            check(not inside(fake_repo, None),
                  "installed guard refuses no repo root")
        # short/malformed inputs must raise ImageError, never struct.error
        for bad in (b"", b"\0\0\0", b"\0" * 4, b"\0" * 7):
            try:
                parse_image(bad)
                raise AssertionError("expected ImageError for short input")
            except ImageError:
                check(True, "short input rejected")
        print(json.dumps({"ok": True, "checks": checks,
                          "test": "load_apusys_segments selftest"}))
        return 0
    except AssertionError as e:
        print(json.dumps({"ok": False, "error": str(e), "checks": checks}))
        return 1
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("image", nargs="?", help="owner's apusys.img (never committed)")
    ap.add_argument("--check", action="store_true",
                    help="validate only, never write files")
    ap.add_argument("--out", help="owner-local output dir (must be outside the repo)")
    ap.add_argument("--extract-segments", action="store_true",
                    help="also write all segment bodies (plaintext/encrypted) to --out")
    ap.add_argument("--json", help="write manifest JSON to this path (outside repo)")
    ap.add_argument("--selftest", action="store_true",
                    help="synthetic-image self-test, no vendor firmware needed")
    ap.add_argument("--non-strict", action="store_true",
                    help="relax stock layout checks")
    ap.add_argument("--kernel-staged", action="store_true",
                    help="validate as a file staged for kernel mtk-apu-fw.c "
                         "(inner 0x58901690 container, <=8 segments, "
                         "hdr_len <= 0x10000; rejects outer part_hdr wrapper)")
    a = ap.parse_args()

    if a.selftest:
        return do_selftest()
    if not a.image:
        ap.error("image required (or --selftest)")
    if a.check and (a.out or a.extract_segments or a.json):
        ap.error("--check is validate-only; do not combine it with --out, "
                 "--extract-segments or --json")
    try:
        data = open(a.image, "rb").read()
    except OSError as e:
        return fail("cannot read image: %s" % e)
    try:
        if a.kernel_staged:
            manifest, blobs = parse_kernel_staged(data, strict=not a.non_strict)
        else:
            manifest, blobs = parse_image(data, strict=not a.non_strict)
    except ImageError as e:
        return fail(str(e))
    manifest["source_path"] = a.image

    if a.out:
        if inside_repo(a.out):
            return fail("--out must be outside the repository: %s" % a.out)
        os.makedirs(a.out, exist_ok=True)
        names = manifest["mdla_cfg"]
        open(os.path.join(a.out, names["cfg0_name"]), "wb").write(blobs["cfg0"])
        open(os.path.join(a.out, names["cfg1_name"]), "wb").write(blobs["cfg1"])
        if a.extract_segments:
            for s in manifest["segments"]:
                body = blobs["by_id"][s["seg_id"]]["body"]
                fn = "seg%02d_len%x.bin" % (s["seg_id"], len(body))
                open(os.path.join(a.out, fn), "wb").write(body)
        manifest["output_dir"] = a.out
        with open(os.path.join(a.out, "manifest.json"), "w") as f:
            json.dump(manifest, f, indent=2)
        print("wrote %s/%s, %s/%s, manifest.json" %
              (a.out, names["cfg0_name"], a.out, names["cfg1_name"]))
    if a.json:
        if inside_repo(a.json):
            return fail("--json must be outside the repository: %s" % a.json)
        with open(a.json, "w") as f:
            json.dump(manifest, f, indent=2)
        print("wrote", a.json)
    if a.check or not a.out:
        summary = {k: v for k, v in manifest.items() if k != "segments"}
        summary["segments"] = [
            {"id": s["seg_id"], "len": s["payload_len"],
             "sha256_prefix": s["body_sha256"][:16]}
            for s in manifest["segments"]
        ]
        print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
