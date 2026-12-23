#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate an omamobile-foulu-chroot $STATE/tee-args file.

Reads only the file names in an owner-staged mcRegistry directory (never
file contents, never committed) and prints one mcDriverDaemon argument per
line for `mapfile -t tee_args < "$STATE/tee-args"`:

    [--no-services -> -l]
    --P1 /mnt/vendor/persist/mcRegistry
    [-p <registry dir in chroot>, when it is not a default search path]
    -r <registry dir in chroot>/<uuid>.drbin   (one per .drbin, sorted)

The stock init command (vendor/etc/init/trustonic.rc) passes 33 `-r`
paths, most of which are absent from the shipped /vendor/app/mcRegistry
(only 9 of them exist in the owner's vendor_a extract; the daemon logs
"Driver %s missing, ignore").  Listing present .drbin files avoids those
noise errors; any additional driver staged in the registry is picked up.
"""
import argparse
import os
import re
import shlex
import sys

DEFAULT_CHROOT_DIR = "/vendor/app/mcRegistry"
DEFAULT_PARTITION_DIR = "/mnt/vendor/persist/mcRegistry"
DEFAULT_SEARCH_PATHS = (
    "/vendor/app/mcRegistry",
    "/system/app/mcRegistry",
    "/data/vendor/mcRegistry",
)
DRBIN_RE = re.compile(r"^[0-9a-fA-F]{32}\.drbin$")


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="generate mcDriverDaemon tee-args from staged mcRegistry")
    ap.add_argument("--registry-dir", default=".",
                    help="owner-staged directory containing .drbin files")
    ap.add_argument("--chroot-dir", default=DEFAULT_CHROOT_DIR,
                    help="path where --registry-dir is visible in the chroot")
    ap.add_argument("--partition-dir", default=DEFAULT_PARTITION_DIR,
                    help="writable --P1 persistent partition directory in "
                         "the chroot (must be the RAM/private copy)")
    ap.add_argument("--search", action="append", default=[],
                    help="additional -p registry search path (repeatable); "
                         "the chroot dir is added automatically when it is "
                         "not a default daemon search path")
    ap.add_argument("--stock-rc", default="",
                    help="owner-staged vendor/etc/init/trustonic.rc: mirror "
                         "its exact 33 -r list (only names are read) instead "
                         "of scanning --registry-dir")
    ap.add_argument("--no-services", action="store_true",
                    help="pass -l (do not start FSD/TUI/DebugSession "
                         "services); leave off for the stock-like behaviour")
    args = ap.parse_args(argv)

    if not args.chroot_dir.startswith("/") or \
            not args.partition_dir.startswith("/"):
        ap.error("chroot paths must be absolute")
    if os.path.normpath(args.partition_dir) != args.partition_dir or \
            not args.partition_dir.startswith("/mnt/vendor/persist/"):
        ap.error("--partition-dir must be a normalized path under "
                 "/mnt/vendor/persist/ in the chroot (never a real phone "
                 "path outside the chroot)")
    if not args.chroot_dir.startswith("/"):
        ap.error("--chroot-dir must be absolute")

    drivers = []
    if args.stock_rc:
        try:
            rc = open(args.stock_rc, "r", encoding="utf-8",
                      errors="replace").read()
        except OSError as e:
            ap.error("cannot read --stock-rc: %s" % e)
        rc = rc.replace("\\\n", " ")
        m = re.search(r"service\s+mobicore\s+([^\n]+)", rc)
        if not m:
            ap.error("no 'service mobicore ...' line in %s" % args.stock_rc)
        try:
            words = shlex.split(m.group(1))
        except ValueError as e:
            ap.error("cannot parse stock rc command: %s" % e)
        i = 0
        while i < len(words):
            w = words[i]
            if w in ("-r", "-p", "--P1"):
                if i + 1 >= len(words):
                    ap.error("missing argument %s in stock rc" % w)
                val = words[i + 1]
                if w == "-r":
                    if not val.startswith("/vendor/app/mcRegistry/"):
                        ap.error("unexpected -r path in stock rc: %s" % val)
                    base = os.path.basename(val)
                    if not DRBIN_RE.match(base):
                        ap.error("unexpected -r filename in stock rc: %s" %
                                 base)
                    if base not in drivers:
                        drivers.append(base)
                i += 2
                continue
            i += 1
        if not drivers:
            ap.error("no -r drivers parsed from %s" % args.stock_rc)
    else:
        if not os.path.isdir(args.registry_dir):
            ap.error("--registry-dir is not a directory")
        try:
            names = sorted(os.listdir(args.registry_dir))
        except OSError as e:
            ap.error("cannot list registry dir: %s" % e)
        for name in names:
            if not name.endswith(".drbin"):
                continue
            if not DRBIN_RE.match(name):
                ap.error("unexpected .drbin filename %r (need 32 hex + "
                         ".drbin)" % name)
            path = os.path.join(args.registry_dir, name)
            os.lstat(path)
            if not os.path.isfile(path) or os.path.islink(path):
                ap.error("%s is not a regular file" % name)
            drivers.append(name)
        if not drivers:
            ap.error("no .drbin files found in %s" % args.registry_dir)

    out = []
    if args.no_services:
        out.append("-l")
    out.extend(["--P1", args.partition_dir])
    search = []
    for p in [args.chroot_dir] + args.search:
        if p not in DEFAULT_SEARCH_PATHS and p not in search:
            search.append(p)
    for p in search:
        out.extend(["-p", p])
    for name in drivers:
        out.extend(["-r", args.chroot_dir.rstrip("/") + "/" + name])

    sys.stdout.write("".join(line + "\n" for line in out))
    sys.stderr.write("tee_args_gen: %d driver(s) (%s), %d arg(s); "
                     "P1=%s chroot-registry=%s\n" %
                     (len(drivers),
                      "stock rc" if args.stock_rc else "registry scan",
                      len(out), args.partition_dir, args.chroot_dir))
    return 0


if __name__ == "__main__":
    sys.exit(main())
