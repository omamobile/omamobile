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

The carving logic is imported from `tools/extract-oulu-firmware` (same
super sparse-slice reader, same LP metadata parser, same `fsck.erofs` file
extraction), so no multi-GB image is expanded.

Examples:
  # fresh, from the owner's full flashfile zip:
  device/oulu/npu/runtime/extract-npu-runtime.py \\
      --from-zip ~/firmware/TRAC_cid51_A171VDH.45-24_full.zip \\
      --out ~/android/reference/oulu-npu-runtime

  # with --nnapi too (AIDL NNAPI shim servers, optional):
  ... --from-zip ZIP --groups all --out DIR

  # reuse images carved earlier by tools/extract-oulu-firmware:
  ... --vendor-image /tmp/vendor_a.img --system-ext-image /tmp/system_ext_a.img \\
      --system-image /tmp/system_a.img --out DIR

Output:
  OUT/root/{apex/com.android.runtime,vendor,system,system_ext}/...
  OUT/MANIFEST.tsv   sha256, bytes, partition, source path, dest, groups
  OUT/SYMLINKS.txt   symlinks created inside the chroot
  OUT/MISSING.txt    selected entries not found (empty on success)

Never commit OUT. Keep it owner-local (default under ~/android/reference).
"""
import argparse
import hashlib
import importlib.machinery
import importlib.util
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zipfile

HERE = os.path.dirname(os.path.realpath(__file__))
REPO = os.path.realpath(os.path.join(HERE, "..", "..", "..", ".."))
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


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def under_repo(path):
    p = os.path.realpath(path)
    return p == REPO or p.startswith(REPO + os.sep)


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


def load_carver():
    tool = os.path.join(REPO, "tools", "extract-oulu-firmware")
    if not os.path.isfile(tool):
        die("cannot find %s to reuse its carving logic" % tool)
    loader = importlib.machinery.SourceFileLoader("oulu_fw_extract", tool)
    spec = importlib.util.spec_from_loader("oulu_fw_extract", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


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
        self.mod = None
        self.apex_payload = None

    def have(self, part):
        if self.images.get(part):
            return self.images[part]
        if not self.args.from_zip:
            return None
        if not self.fsck:
            die("fsck.erofs not found (install erofs-utils)")
        if self.mod is None:
            self.mod = load_carver()
        if self.zip is None:
            zpath = os.path.realpath(self.args.from_zip)
            if not os.path.isfile(zpath):
                die("no such zip: %s" % self.args.from_zip)
            self.zip = self.mod.ZipSource(zpath)
            self.super = self.zip.super_source()
            if self.super is None:
                die("%s has no super.img_sparsechunk.* members"
                    % self.args.from_zip)
        out = os.path.join(self.work, part + ".img")
        if os.path.exists(out) and os.path.getsize(out) > 0:
            self.images[part] = out
            return out
        if not self.super.partition_extents(part):
            die("%s is empty or missing in LP metadata" % part)
        say("carving %s from super (RAW windows only)" % part)
        t0 = time.time()
        self.super.carve_partition(part, out, verbose=True)
        say("carved %s (%.0f MiB, %.1fs)"
            % (part, os.path.getsize(out) / 1048576.0, time.time() - t0))
        self.images[part] = out
        return out

    def extract_erofs(self, part, source_path, dst):
        img = self.have(part)
        if not img:
            return False, "no %s image/zip source" % part
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        cmd = [self.fsck, "--path=" + source_path, "--extract=" + dst,
               "--no-preserve", img]
        r = subprocess.run(cmd, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, timeout=300)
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
            except (zipfile.BadZipFile, KeyError) as e:
                return False, "apex payload: %s" % e
            self.apex_payload = payload
        debugfs = shutil.which("debugfs")
        if not debugfs:
            return False, "debugfs not found (e2fsprogs)"
        for source, dst in files:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            cmd = [debugfs, "-R", "dump %s %s" % (source, dst),
                   self.apex_payload]
            r = subprocess.run(cmd, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, timeout=120)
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

    if args.work:
        work = os.path.realpath(os.path.expanduser(args.work))
    else:
        work = tempfile.mkdtemp(prefix="oulu-npu-runtime-")
    os.makedirs(work, exist_ok=True)
    cleanup = not args.keep_work and not args.work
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

    if cleanup:
        shutil.rmtree(work, ignore_errors=True)
    elif args.from_zip and not args.keep_work and not args.work:
        shutil.rmtree(work, ignore_errors=True)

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


if __name__ == "__main__":
    sys.exit(main())
