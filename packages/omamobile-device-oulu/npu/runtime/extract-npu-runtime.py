#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""extract-npu-runtime.py - stage the Moto Edge 2025 (oulu, MT6878) NPU
runtime files from the owner's own stock firmware image, on the computer.

Nothing here touches the phone or the network. Motorola's and MediaTek's
vendor libraries are proprietary and are never redistributed: this tool
copies only the files on `oulu-npu-files.list` from the owner's factory zip
(or already-carved EROFS partition images) into a directory outside this
repository, verifies their SHA-256 and writes a manifest. The resulting tree
is the read-only bionic chroot that `omamobile-npu-chroot` runs.

The carving logic is built in (adapted from the MIT-licensed
`tools/extract-oulu-firmware`: same super sparse-slice reader, LP metadata
parser and `fsck.erofs` file extraction), so no multi-GB image is expanded and
the installed tool does not need the source checkout.

To run the confined chroot, stage the extracted tree at
`/var/lib/omamobile-npu/chroot` (copy `OUT/root` there), or set
`OMAMOBILE_NPU_ROOT` to `OUT/root`.

Examples:
  # fresh, from the owner's full flashfile zip (installed path shown; in a
  # checkout use packages/omamobile-device-oulu/npu/runtime/extract-npu-runtime.py):
  /usr/lib/omamobile-npu/runtime/extract-npu-runtime.py \\
      --from-zip ~/firmware/TRAC_cid51_A171VDH.45-24_full.zip \\
      --out ~/android/reference/oulu-npu-runtime
  # then stage the read-only chroot tree:
  sudo install -d /var/lib/omamobile-npu
  sudo cp -a ~/android/reference/oulu-npu-runtime/root /var/lib/omamobile-npu/chroot

  # with --nnapi too (AIDL NNAPI shim servers, optional):
  ... --from-zip ZIP --groups all --out DIR

  # reuse images carved earlier by tools/extract-oulu-firmware:
  ... --vendor-image /tmp/vendor_a.img --system-ext-image /tmp/system_ext_a.img \\
      --system-image /tmp/system_a.img --out DIR

Output:
  OUT/root/{apex/com.android.runtime,vendor,system,system_ext}/...
                     (copy OUT/root to /var/lib/omamobile-npu/chroot)
  OUT/MANIFEST.tsv   sha256, bytes, partition, source path, dest, groups
  OUT/SYMLINKS.txt   symlinks created inside the chroot
  OUT/MISSING.txt    selected entries not found (empty on success)

Never commit OUT. Keep it owner-local (default under ~/android/reference).
"""
import argparse
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zipfile

HERE = os.path.dirname(os.path.realpath(__file__))
LIST_DEFAULT = os.path.join(HERE, "oulu-npu-files.list")
DEFAULT_OUT = os.path.expanduser("~/android/reference/oulu-npu-runtime")
ALL_GROUPS = ("bionic", "vendor-core", "vendor-extra", "nnapi", "config")
DEFAULT_GROUPS = ("bionic", "vendor-core", "vendor-extra", "config")

# Symlinks that make bionic's linker and the vendor SONAME layout work
# inside the chroot. They are created only when their target exists.
SYMLINKS = [
    ("system/bin/linker64", "/apex/com.android.runtime/bin/linker64"),
    ("system/bin/bootstrap/linker64", "/apex/com.android.runtime/bin/linker64"),
    ("system/lib64/libc.so", "/apex/com.android.runtime/lib64/bionic/libc.so"),
    ("system/lib64/libm.so", "/apex/com.android.runtime/lib64/bionic/libm.so"),
    ("system/lib64/libdl.so", "/apex/com.android.runtime/lib64/bionic/libdl.so"),
    ("system/lib64/libdl_android.so",
     "/apex/com.android.runtime/lib64/bionic/libdl_android.so"),
    ("vendor/lib64/libapudcutils.so", "mt6878/libapudcutils.so"),
    ("vendor/lib64/libneuron_adapter_mgvi.so",
     "mt6878/libneuron_adapter_mgvi.so"),
    ("vendor/lib64/libneuron_runtime.so", "mt6878/libneuron_runtime.so"),
    ("vendor/lib64/libneuron_runtime.7.so", "mt6878/libneuron_runtime.7.so"),
    ("vendor/lib64/libneuron_wrapper.so", "mt6878/libneuron_wrapper.so"),
    ("vendor/lib64/libneuralnetworks_sl_driver_mtk_prebuilt.so",
     "mt6878/libneuralnetworks_sl_driver_mtk_prebuilt.so"),
]
EXECUTABLE = {
    "apex/com.android.runtime/bin/linker64": 0o755,
    "system/bin/servicemanager": 0o755,
    "vendor/bin/hw/android.hardware.neuralnetworks-shim-service-mtk": 0o755,
    "vendor/bin/hw/android.hardware.neuralnetworks-shim-service-mtk-lazy": 0o755,
    "vendor/bin/hw/vendor.mediatek.hardware.gpuserv-service": 0o755,
}


def die(msg):
    sys.stderr.write("extract-npu-runtime: error: %s\n" % msg)
    raise SystemExit(1)


def say(msg):
    sys.stderr.write("==> %s\n" % msg)


def debugfs_quote(value):
    """Quote a path for debugfs -R (its command parser splits on spaces)."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def repo_root(start=None):
    """Return the git checkout root containing *start*, or None."""
    path = os.path.realpath(start or HERE)
    if os.path.isfile(path):
        path = os.path.dirname(path)
    while True:
        if os.path.exists(os.path.join(path, ".git")):
            return path
        parent = os.path.dirname(path)
        if parent == path:
            return None
        path = parent


def inside_ref(path, root):
    if root is None:
        return False
    path = os.path.realpath(path)
    root = os.path.realpath(root)
    if root == os.sep:
        return path == root or path.startswith(os.sep)
    return path == root or path.startswith(root + os.sep)


def under_repo(path):
    target = os.path.realpath(path)
    root = repo_root(target)
    if root is not None:
        return inside_ref(target, root)
    own = repo_root(HERE)
    return own is not None and inside_ref(target, own)


def load_list(path):
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            cols = line.split("\t")
            if cols[0] == "partition":
                continue
            if len(cols) != 6:
                die("%s:%d: expected 6 tab-separated columns" % (path, lineno))
            part, src, dest, groups, sha, size = cols
            rows.append(dict(partition=part, source=src, dest=dest,
                             groups=set(groups.split(",")), sha256=sha,
                             bytes=int(size)))
    return rows


# ---- super image carving (adapted from tools/extract-oulu-firmware, MIT) ----
SPARSE_MAGIC = 0xED26FF3A
CHUNK_RAW = 0xCAC1
CHUNK_FILL = 0xCAC2
CHUNK_DONT_CARE = 0xCAC3
CHUNK_CRC32 = 0xCAC4
SPARSE_BLK = 4096
LP_MAGIC = 0x414C5030
LP_GEOM_MAGIC = 0x616C4467


class SuperError(Exception):
    pass


class _StopParse(Exception):
    pass


def _discard(f, n):
    while n > 0:
        b = f.read(min(n, 1 << 20))
        if not b:
            raise SuperError("unexpected EOF in sparse stream")
        n -= len(b)


def _copy_limited(f, fd, n):
    total = 0
    while n > 0:
        b = f.read(min(n, 1 << 20))
        if not b:
            break
        os.write(fd, b)
        total += len(b)
        n -= len(b)
    return total


class SparseSlices:
    """A set of super.img_sparsechunk.N files, each a full-size Android sparse
    image with RAW/FILL windows tiling the super (Motorola slicing)."""

    def __init__(self, slices, label):
        self.slices = slices
        self.label = label
        self.lp = None

    def _parse_chunks(self, f, want_cb=None):
        hdr = f.read(28)
        if len(hdr) != 28:
            raise SuperError("short sparse header")
        magic, maj, minr, fh, ch, blk, totblk, totch, csum = \
            struct.unpack("<IHHHHIIII", hdr)
        if magic != SPARSE_MAGIC:
            raise SuperError("not an Android sparse image (magic 0x%08x)" % magic)
        if blk != SPARSE_BLK or fh != 28 or ch < 12:
            raise SuperError("unexpected sparse geometry blk=%d fh=%d ch=%d"
                             % (blk, fh, ch))
        cur = 0
        for _ci in range(totch):
            hb = f.read(ch)
            if len(hb) != ch:
                raise SuperError("short sparse chunk header")
            typ, _res, csz, tsz = struct.unpack("<HHII", hb[:12])
            nbytes = csz * blk
            payload = tsz - ch
            if typ == CHUNK_RAW:
                if payload != nbytes:
                    raise SuperError("RAW payload %d != %d" % (payload, nbytes))
                consumed = want_cb(typ, cur, nbytes, f, payload) if want_cb else False
                if not consumed:
                    _discard(f, payload)
            elif typ == CHUNK_FILL:
                if payload < 4:
                    raise SuperError("short FILL chunk")
                pat = f.read(4)
                if payload > 4:
                    _discard(f, payload - 4)
                if want_cb:
                    want_cb("FILL", cur, nbytes, pat, payload - 4)
            elif typ == CHUNK_DONT_CARE:
                if want_cb:
                    want_cb("DONT_CARE", cur, nbytes, None, 0)
            elif typ == CHUNK_CRC32:
                _discard(f, payload)
            else:
                raise SuperError("unknown sparse chunk type 0x%04x" % typ)
            cur += nbytes
        return cur

    def read_head(self, need=0x40000):
        buf = bytearray(need)
        filled_end = 0
        found = False

        def want(typ, start, nbytes, data, payload):
            nonlocal filled_end, found
            if start >= need and found and filled_end >= need:
                raise _StopParse()
            if typ == CHUNK_RAW:
                if start < need:
                    take = min(nbytes, need - start)
                    b = data.read(take)
                    if len(b) != take:
                        raise SuperError("short RAW read in super head")
                    buf[start:start + take] = b
                    _discard(data, nbytes - take)
                    found = True
                else:
                    _discard(data, nbytes)
                if start + nbytes > filled_end:
                    filled_end = start + nbytes
            elif typ == "FILL":
                if start < need:
                    take = min(nbytes, need - start)
                    buf[start:start + take] = (data * ((take + 3) // 4))[:take]
                    found = True
                if start + nbytes > filled_end:
                    filled_end = start + nbytes
            else:
                if start + nbytes > filled_end:
                    filled_end = start + nbytes
            return True

        for sl in self.slices:
            if found and filled_end >= need:
                break
            with sl["open"]() as f:
                try:
                    self._parse_chunks(f, want)
                except _StopParse:
                    pass
            if found and filled_end >= need:
                break
        if not found:
            raise SuperError("no RAW window found in super head")
        return bytes(buf)

    def parse_lp(self):
        if self.lp is not None:
            return self.lp
        head = self.read_head(0x40000)
        g = head[0x1000:0x1000 + 4096]
        magic_geom = struct.unpack_from("<I", g, 0)[0]
        if magic_geom != LP_GEOM_MAGIC:
            raise SuperError("LP geometry magic 0x%08x at super+0x1000 not found"
                             % magic_geom)
        mh_off = 0x3000
        raw = head[mh_off:mh_off + 0x10000]
        magic, maj, minr, hsz = struct.unpack_from("<IHHI", raw, 0)
        if magic != LP_MAGIC:
            raise SuperError("LP metadata magic 0x%08x at super+0x3000 not found"
                             % magic)
        mh = 0

        def desc(o):
            off, num, esz = struct.unpack_from("<III", raw, mh + o)
            return off, num, esz

        pd = desc(80)
        ed = desc(92)
        base = mh + hsz
        parts = []
        for i in range(pd[1]):
            o = base + pd[0] + i * pd[2]
            nm = raw[o:o + 36].split(b"\0")[0].decode(errors="replace")
            attr, fe, ne, gi = struct.unpack_from("<IIII", raw, o + 36)
            parts.append({"name": nm, "first_extent_index": fe,
                          "num_extents": ne, "attributes": attr,
                          "group_index": gi})
        exts = []
        for i in range(ed[1]):
            o = base + ed[0] + i * ed[2]
            nsec, tt, tdata, bdev = struct.unpack_from("<QIQI", raw, o)
            exts.append({"bytes": nsec * 512, "target_type": tt,
                         "offset": tdata * 512, "block_device": bdev})
        self.lp = {"partitions": parts, "extents": exts,
                   "header": {"major": maj, "minor": minr, "header_size": hsz},
                   "logical_block_size": struct.unpack_from("<I", g, 48)[0]}
        return self.lp

    def partition_extents(self, name):
        lp = self.parse_lp()
        p = next((x for x in lp["partitions"] if x["name"] == name), None)
        if not p:
            raise SuperError("logical partition %s not in LP metadata" % name)
        if p["num_extents"] == 0:
            return []
        ex = lp["extents"][p["first_extent_index"]:
                           p["first_extent_index"] + p["num_extents"]]
        return [(e["offset"], e["bytes"]) for e in ex
                if e["target_type"] == 0 and e["bytes"]]

    def partition_size(self, name):
        return sum(b for _o, b in self.partition_extents(name))

    def _slice_index_for(self, super_off):
        cum = 0
        first = None
        for i, sl in enumerate(self.slices):
            if cum > super_off:
                first = i
                break
            cum += sl["size_hint"]
        if first is None:
            first = len(self.slices) - 1
        return max(0, first - 2)

    def carve_partition(self, name, out_path, verbose=False):
        extents = self.partition_extents(name)
        total = sum(b for _o, b in extents)
        if total == 0:
            raise SuperError("logical partition %s is empty (no extents)" % name)
        t0 = time.time()
        fd = os.open(out_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.ftruncate(fd, total)
            dest_off = 0
            for super_off, length in extents:
                self._copy_extent(super_off, length, dest_off, fd, verbose)
                dest_off += length
        finally:
            os.close(fd)
        if verbose:
            say("  carved %s: %.1f MiB in %.1fs from %s"
                % (name, total / 1048576.0, time.time() - t0, self.label))
        return out_path

    def _copy_extent(self, super_off, length, dest_off, fd, verbose=False):
        end = super_off + length
        start_idx = self._slice_index_for(super_off)
        cur_done = super_off
        for si in range(start_idx, len(self.slices)):
            if cur_done >= end:
                break
            sl = self.slices[si]

            def want(typ, start, nbytes, data, payload):
                nonlocal cur_done
                if typ == "DONT_CARE":
                    return True
                rend = start + nbytes
                if rend <= super_off or start >= end:
                    if typ == CHUNK_RAW:
                        return False
                    return True
                ov_s = max(start, super_off)
                ov_e = min(rend, end)
                if typ == CHUNK_RAW:
                    to_skip = ov_s - start
                    if to_skip:
                        _discard(data, to_skip)
                    want_n = ov_e - ov_s
                    out_off = dest_off + (ov_s - super_off)
                    os.lseek(fd, out_off, os.SEEK_SET)
                    copied = _copy_limited(data, fd, want_n)
                    if copied != want_n:
                        raise SuperError("short RAW read while carving")
                    _discard(data, nbytes - want_n - to_skip)
                elif typ == "FILL":
                    if data != b"\0\0\0\0":
                        out_off = dest_off + (ov_s - super_off)
                        want_n = ov_e - ov_s
                        pat = data
                        os.lseek(fd, out_off, os.SEEK_SET)
                        block = (pat * ((1 << 20) // 4))
                        left = want_n
                        mv = memoryview(block)
                        while left > 0:
                            n = min(left, len(block))
                            os.write(fd, mv[:n])
                            left -= n
                if ov_e > cur_done:
                    cur_done = ov_e
                if cur_done >= end:
                    raise _StopParse()
                return True

            with sl["open"]() as f:
                try:
                    self._parse_chunks(f, want)
                except _StopParse:
                    pass
        if cur_done < end:
            raise SuperError("super slice data ended at 0x%x, needed 0x%x for extent"
                             % (cur_done, end))


class ZipSource:
    def __init__(self, path):
        self.path = path
        self.basename = os.path.basename(path)
        self.z = zipfile.ZipFile(path, "r")
        self.names = set(self.z.namelist())
        self._supers = []

    def close(self):
        self.z.close()

    def sparse_slice_names(self):
        out = []
        for n in self.names:
            if n.startswith("super.img_sparsechunk."):
                try:
                    int(n.rsplit(".", 1)[1])
                except ValueError:
                    continue
                out.append(n)
        out.sort(key=lambda n: int(n.rsplit(".", 1)[1]))
        return out

    def super_source(self):
        names = self.sparse_slice_names()
        if not names:
            return None
        if not self._supers:
            slices = []
            for n in names:
                info = self.z.getinfo(n)

                def make_open(z=self.z, nm=n):
                    return z.open(nm)
                slices.append({"name": n, "size_hint": info.file_size,
                               "open": make_open})
            self._supers.append(SparseSlices(slices, "zip:%s" % self.basename))
        return self._supers[0]


class Partitions:
    """Resolve the EROFS image for a partition, carving lazily if needed."""

    def __init__(self, args, work, cleanup):
        self.args = args
        self.work = work
        self.cleanup = cleanup
        self.images = {
            "vendor_a": args.vendor_image,
            "system_a": args.system_image,
            "system_ext_a": args.system_ext_image,
        }
        if args.image_dir:
            for part in list(self.images):
                cand = os.path.join(args.image_dir, part + ".img")
                if not self.images.get(part) and os.path.isfile(cand):
                    self.images[part] = cand
        for part, path in list(self.images.items()):
            if path and not os.path.isfile(path):
                die("image for %s does not exist: %s" % (part, path))
        self.zip = None
        self.super = None
        self.fsck = shutil.which("fsck.erofs")
        self.apex_payload = None

    def have(self, part):
        if self.images.get(part):
            return self.images[part]
        if not self.args.from_zip:
            return None
        if not self.fsck:
            die("fsck.erofs not found (install erofs-utils)")
        if self.zip is None:
            zpath = os.path.realpath(self.args.from_zip)
            if not os.path.isfile(zpath):
                die("no such zip: %s" % self.args.from_zip)
            try:
                self.zip = ZipSource(zpath)
            except (OSError, zipfile.BadZipFile) as e:
                die("cannot open %s: %s" % (self.args.from_zip, e))
            self.super = self.zip.super_source()
            if self.super is None:
                die("%s has no super.img_sparsechunk.* members"
                    % self.args.from_zip)
        out = os.path.join(self.work, part + ".img")
        if os.path.exists(out) and os.path.getsize(out) > 0:
            self.images[part] = out
            return out
        try:
            if not self.super.partition_extents(part):
                die("%s is empty or missing in LP metadata" % part)
        except SuperError as e:
            die("%s: %s" % (part, e))
        say("carving %s from super (RAW windows only)" % part)
        t0 = time.time()
        try:
            self.super.carve_partition(part, out, verbose=True)
        except SuperError as e:
            die("carving %s: %s" % (part, e))
        say("carved %s (%.0f MiB, %.1fs)"
            % (part, os.path.getsize(out) / 1048576.0, time.time() - t0))
        self.images[part] = out
        return out

    def extract_erofs(self, part, source_path, dst):
        img = self.have(part)
        if not img:
            return False, "no %s image/zip source" % part
        if not self.fsck:
            return False, "fsck.erofs not found (install erofs-utils)"
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        cmd = [self.fsck, "--path=" + source_path, "--extract=" + dst,
               "--no-preserve", img]
        try:
            r = subprocess.run(cmd, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, timeout=300)
        except subprocess.TimeoutExpired:
            return False, "fsck.erofs timed out after 300s"
        except OSError as e:
            return False, "fsck.erofs failed to run: %s" % e
        if r.returncode != 0 or not os.path.lexists(dst):
            tail = (r.stderr or r.stdout or "").strip().splitlines()
            return False, (tail[-1] if tail else "fsck.erofs rc=%d" % r.returncode)
        return True, None

    def apex_runtime(self, files):
        """Extract files from com.android.runtime.apex; files is [(source, dst)]."""
        if self.apex_payload is None:
            apex = os.path.join(self.work, "com.android.runtime.apex")
            payload = os.path.join(self.work, "runtime_payload.img")
            ok, err = self.extract_erofs("system_a",
                                         "/system/apex/com.android.runtime.apex",
                                         apex)
            if not ok:
                return False, "com.android.runtime.apex: " + err
            try:
                with zipfile.ZipFile(apex) as z:
                    with z.open("apex_payload.img") as src, \
                            open(payload, "wb") as out:
                        shutil.copyfileobj(src, out, 1 << 20)
            except (zipfile.BadZipFile, KeyError, OSError) as e:
                return False, "apex payload: %s" % e
            self.apex_payload = payload
        debugfs = shutil.which("debugfs")
        if not debugfs:
            return False, "debugfs not found (e2fsprogs)"
        for source, dst in files:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            cmd = [debugfs, "-R", "dump %s %s" % (debugfs_quote(source),
                                                   debugfs_quote(dst)),
                   self.apex_payload]
            try:
                r = subprocess.run(cmd, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True,
                                   timeout=120)
            except subprocess.TimeoutExpired:
                return False, "%s: debugfs timed out" % source
            except OSError as e:
                return False, "%s: debugfs failed to run: %s" % (source, e)
            if r.returncode != 0 or not os.path.isfile(dst):
                return False, "%s: debugfs failed" % source
        return True, None


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Stage the oulu NPU bionic runtime tree from the owner's "
                    "own firmware (never committed).")
    ap.add_argument("--out", default=DEFAULT_OUT,
                    help="output directory outside the repo (default %s)"
                         % DEFAULT_OUT)
    ap.add_argument("--from-zip", metavar="ZIP",
                    help="stock full flashfile zip (TRAC_cid51_*.zip)")
    ap.add_argument("--vendor-image", help="already-carved vendor_a EROFS image")
    ap.add_argument("--system-image", help="already-carved system_a EROFS image")
    ap.add_argument("--system-ext-image",
                    help="already-carved system_ext_a EROFS image")
    ap.add_argument("--image-dir",
                    help="directory holding vendor_a.img/system_a.img/"
                         "system_ext_a.img")
    ap.add_argument("--work", help="scratch directory for carved images")
    ap.add_argument("--keep-work", action="store_true",
                    help="keep carved images in --work after exit")
    ap.add_argument("--groups", default=",".join(DEFAULT_GROUPS),
                    help="comma list of groups; 'all' = %s (default %s)"
                         % (",".join(ALL_GROUPS), ",".join(DEFAULT_GROUPS)))
    ap.add_argument("--nnapi", action="store_true",
                    help="shorthand to add the nnapi group")
    ap.add_argument("--list", action="store_true",
                    help="print selected entries and exit")
    ap.add_argument("--force", action="store_true",
                    help="overwrite existing files in --out")
    ap.add_argument("--no-verify-hash", action="store_true",
                    help="do not fail on SHA-256 mismatches")
    ap.add_argument("--list-file", default=LIST_DEFAULT,
                    help="allowlist TSV (default %s)" % LIST_DEFAULT)
    args = ap.parse_args(argv)

    out = os.path.realpath(os.path.expanduser(args.out))
    if under_repo(out):
        die("--out must be outside the repository: %s" % out)
    if out == "/":
        die("--out resolves to /")
    groups = set()
    for g in args.groups.split(","):
        g = g.strip()
        if not g:
            continue
        if g == "all":
            groups.update(ALL_GROUPS)
        elif g in ALL_GROUPS:
            groups.add(g)
        else:
            die("unknown group %r (known: %s, all)"
                % (g, ", ".join(ALL_GROUPS)))
    if args.nnapi:
        groups.add("nnapi")

    rows = load_list(args.list_file)
    selected = [r for r in rows if r["groups"] & groups]
    if not selected:
        die("no entries selected by --groups")
    if args.list:
        for r in selected:
            print("%-14s %-60s %-12s %s"
                  % (r["partition"], r["source"], r["dest"],
                     ",".join(sorted(r["groups"] & groups))))
        print("%d files (groups: %s)" % (len(selected), ",".join(sorted(groups))),
              file=sys.stderr)
        return 0
    if not args.from_zip and not (args.vendor_image or args.system_image
                                  or args.system_ext_image
                                  or args.image_dir):
        die("give --from-zip or carved images (--vendor-image/--system-image/"
            "--system-ext-image/--image-dir)")

    if not shutil.which("fsck.erofs"):
        die("fsck.erofs not found (install erofs-utils)")
    if (any(r["partition"] == "runtime_apex" for r in selected) and
            not shutil.which("debugfs")):
        die("debugfs not found (install e2fsprogs)")
    if args.work:
        work_base = os.path.realpath(os.path.expanduser(args.work))
        if work_base == "/":
            die("--work resolves to /")
        if under_repo(work_base):
            die("--work must be outside the repository: %s" % work_base)
        if inside_ref(out, work_base):
            die("--work must not be --out or contain --out: %s" % work_base)
        try:
            os.makedirs(work_base, exist_ok=True)
        except OSError as e:
            die("cannot create --work directory %s: %s" % (work_base, e))
        work = tempfile.mkdtemp(prefix="oulu-npu-runtime-", dir=work_base)
    else:
        work = tempfile.mkdtemp(prefix="oulu-npu-runtime-")
    cleanup = not args.keep_work
    parts = None
    try:
        parts = Partitions(args, work, cleanup)
        root = os.path.join(out, "root")
        os.makedirs(root, exist_ok=True)

        manifest = []
        missing = []
        mismatched = []
        by_part = {}
        for r in selected:
            by_part.setdefault(r["partition"], []).append(r)
        for part in sorted(by_part):
            entries = by_part[part]
            if part == "runtime_apex":
                todo = [(r["source"], os.path.join(root, r["dest"]))
                        for r in entries if not os.path.exists(
                            os.path.join(root, r["dest"])) or args.force]
                if todo:
                    ok, err = parts.apex_runtime(todo)
                    if not ok:
                        for r in entries:
                            missing.append("runtime_apex\t%s\t%s"
                                           % (r["source"], err))
                        continue
                for r in entries:
                    dst = os.path.join(root, r["dest"])
                    if not os.path.isfile(dst):
                        missing.append("%s\t%s\tnot extracted" % (part, r["source"]))
                        continue
                    got = sha256_file(dst)
                    if got != r["sha256"]:
                        mismatched.append((r["dest"], r["sha256"], got))
                    manifest.append((got, os.path.getsize(dst), part, r["source"],
                                     r["dest"], ",".join(sorted(r["groups"]))))
            else:
                for r in entries:
                    dst = os.path.join(root, r["dest"])
                    if args.force and os.path.lexists(dst):
                        os.unlink(dst)
                    if not os.path.exists(dst):
                        ok, err = parts.extract_erofs(part, r["source"], dst)
                        if not ok:
                            missing.append("%s\t%s\t%s"
                                           % (part, r["source"], err))
                            continue
                    got = sha256_file(dst)
                    if got != r["sha256"]:
                        mismatched.append((r["dest"], r["sha256"], got))
                    manifest.append((got, os.path.getsize(dst), part, r["source"],
                                     r["dest"], ",".join(sorted(r["groups"]))))
            # executable modes
        for rel, mode in EXECUTABLE.items():
            p = os.path.join(root, rel)
            if os.path.exists(p):
                os.chmod(p, mode)

        # symlinks inside the chroot
        made_links = []
        for rel, target in SYMLINKS:
            p = os.path.join(root, rel)
            if rel.startswith("vendor/"):
                tgt = os.path.join(os.path.dirname(p), target)
            else:
                tgt = os.path.join(root, target.lstrip("/"))
            if not os.path.exists(tgt):
                continue
            os.makedirs(os.path.dirname(p), exist_ok=True)
            if os.path.lexists(p) and not os.path.islink(p):
                os.unlink(p)
            if not os.path.islink(p) or os.readlink(p) != target:
                os.unlink(p) if os.path.lexists(p) else None
                os.symlink(target, p)
            made_links.append("%s -> %s" % (rel, target))

        os.makedirs(out, exist_ok=True)
        manifest.sort(key=lambda x: x[4])
        with open(os.path.join(out, "MANIFEST.tsv"), "w") as f:
            f.write("sha256\tbytes\tpartition\tsource_path\tdest\tgroups\n")
            for row in manifest:
                f.write("\t".join(str(x) for x in row) + "\n")
        with open(os.path.join(out, "SYMLINKS.txt"), "w") as f:
            for line in made_links:
                f.write(line + "\n")
        with open(os.path.join(out, "MISSING.txt"), "w") as f:
            for line in missing:
                f.write(line + "\n")

        say("%d files staged in %s (%.1f MiB)"
            % (len(manifest),
               root, sum(os.path.getsize(os.path.join(root, m[4]))
                         for m in manifest) / 1048576.0))
        if missing:
            say("%d missing entries (see %s/MISSING.txt)"
                % (len(missing), out))
        if mismatched and not args.no_verify_hash:
            say("%d SHA-256 mismatches (different stock build? see MISSING.txt)"
                % len(mismatched))
            for dest, want, got in mismatched[:10]:
                sys.stderr.write("  %s: expected %s got %s\n" % (dest, want, got))
        if missing or (mismatched and not args.no_verify_hash):
            return 1
        say("done. These are Motorola/MediaTek proprietary files from your own "
            "firmware: keep them owner-local, never commit or redistribute.")
        return 0
    finally:
        if parts is not None and getattr(parts, "zip", None) is not None:
            try:
                parts.zip.close()
            except OSError:
                pass
        if cleanup:
            shutil.rmtree(work, ignore_errors=True)
        else:
            say("kept work dir: %s" % work)


if __name__ == "__main__":
    sys.exit(main())
