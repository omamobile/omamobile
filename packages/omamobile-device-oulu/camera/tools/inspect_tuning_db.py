#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Summarise oulu MTK ISP tuning databases (private files, never commit).

The databases come from the owner's own vendor_a image:
  /bin/crossbuild/DataSet/SQLiteModule/db/tuning_DB/<sensor>/mt6878/
    ISP_param.db, ISP_mapping.db
They hold ISP tuning blobs (not sensor EEPROM calibration).  This script
opens them read-only, prints the schema, row counts, blob sizes and
All_General metadata so the userspace agent knows their shape; it does not
dump tuning contents.
"""
import argparse
import glob
import hashlib
import json
import os
import sqlite3
import sys

# Names in the vendor_a image and the short tune_* names used by scratch
# extraction (SENSOR-RE.md).  Both are private; never commit the DBs.
SENSOR_DIRS = (
    ("mot_oulu_imx896_mipi_raw", "tune_imx896"),
    ("mot_oulu_s5k3k1_mipi_raw", "tune_s5k3k1"),
    ("mot_oulu_s5kjns_mipi_raw", "tune_s5kjns"),
    ("mot_oulu_s5kjns_uw_mipi_raw", "tune_s5kjns_uw"),
)
SENSORS = tuple(s for pair in SENSOR_DIRS for s in pair)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect(path):
    con = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
    tabs = [r[0] for r in con.execute(
        "select name from sqlite_master where type='table' order by name")]
    info = {
        "name": os.path.basename(path),
        "bytes": os.path.getsize(path),
        "sha256": sha256(path),
        "tables": tabs,
    }
    table_info = {}
    for t in tabs[:2]:
        cols = [c[1] for c in con.execute('pragma table_info("%s")' % t)]
        n = con.execute('select count(*) from "%s"' % t).fetchone()[0]
        table_info[t] = {"rows": n, "cols": cols[:10]}
    info["table_info"] = table_info
    meta = {}
    for q, key in (
        ("select Version, DateModified, Warning, dmSize, snrSize, "
         "length(dm), length(snr) from isp_all_Param", "isp_all_Param"),
        ("select * from All_General", "All_General"),
    ):
        try:
            rows = con.execute(q).fetchall()
            if rows:
                meta[key] = rows
        except sqlite3.Error:
            pass
    info["meta"] = meta
    con.close()
    return info


def print_summary(info):
    print("  %s (%d bytes, sha256 %s)" % (
        info["name"], info["bytes"], info["sha256"]))
    tabs = info["tables"]
    print("    tables (%d): %s" % (len(tabs), ", ".join(tabs[:8]) +
                                  (" ..." if len(tabs) > 8 else "")))
    for t, ti in info["table_info"].items():
        print("    %s: %d rows, cols=%s" % (t, ti["rows"], ti["cols"]))
    for key, rows in info["meta"].items():
        print("    %s -> %s" % (key, rows))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", help="directory containing vendor_a tree or one DB")
    ap.add_argument("--json", action="store_true",
                    help="emit machine-readable metadata (no blob contents)")
    args = ap.parse_args()
    if os.path.isfile(args.root):
        info = inspect(args.root)
        if args.json:
            json.dump(info, sys.stdout, indent=1, sort_keys=True)
            print()
        else:
            print_summary(info)
        return
    base = args.root
    for cand in (
        os.path.join(base, "bin/crossbuild/DataSet/SQLiteModule/db/tuning_DB"),
        base,
    ):
        if os.path.isdir(cand):
            base = cand
            break
    found = False
    result = {}
    for display, short in SENSOR_DIRS:
        dirs = []
        for name in (display, short):
            d = os.path.join(base, name)
            if os.path.isdir(d):
                dirs.append(d)
        dbs = []
        for d in dirs:
            dbs.extend(sorted(glob.glob(os.path.join(d, "*", "*.db"))))
            dbs.extend(sorted(glob.glob(os.path.join(d, "*.db"))))
        if not dbs:
            continue
        found = True
        label = display if os.path.isdir(os.path.join(base, display)) else short
        if not args.json:
            print("== %s ==" % label)
        result[label] = []
        for db in sorted(set(dbs)):
            info = inspect(db)
            result[label].append(info)
            if not args.json:
                print_summary(info)
    if not found:
        sys.exit("no oulu tuning DBs under %s (pass vendor_a root, "
                 "tuning_DB directory or one DB)" % args.root)
    if args.json:
        json.dump(result, sys.stdout, indent=1, sort_keys=True)
        print()


if __name__ == "__main__":
    main()
