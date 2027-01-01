#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Owner-side metadata checker for the oulu fingerprint chroot closure.

Read-only: inspects an owner-staged image root (the future
/usr/lib/omamobile-fingerprint-oulu/root) for the required vendor/system
files and resolves ELF PT_INTERP / DT_NEEDED dependencies inside that root.
It never copies, prints or hashes vendor blobs and never touches a phone,
device node, persist, RPMB or any block device.  The checklist is in
packages/omamobile-device-oulu/fingerprint/CHROOT-HAL-CLOSURE.md.

  chroot_closure_check.py --root ROOT [--vendor jiiov|goodix]
                          [--state DIR] [--marker PATH] [--json]
"""
import argparse
import json
import os
import stat
import struct
import sys

COMMON_FILES = [
    # 64-bit bionic runtime + linker closure; exact transitive set is checked
    # by ELF DT_NEEDED resolution from the required binaries below.
    "system/bin/linker64",
    "vendor/bin/mcDriverDaemon",
    "vendor/lib64/libMcClient.so",
    "vendor/lib64/libMcRegistry.so",
]

VENDOR_FILES = {
    "jiiov": [
        "vendor/bin/hw/fingerprint-service-jv",
        "vendor/lib64/hw/anc.hal.so",
    ],
    "goodix": [
        "vendor/bin/hw/fingerprint-service.goodix",
        "vendor/lib64/libgf_hal.so",
        "vendor/firmware/gdx_firmware.bin",
        "vendor/firmware/gdx_cfg_group.bin",
    ],
}

MC_REGISTRY_FILES = {
    "jiiov": [
        "03020000000000000000000000000000.tabin",  # ANC TA 0302
        "031c0000000000000000000000000000.drbin",  # DrSpi 031c
    ],
    "goodix": [
        "05060000000000000000000000000000.tabin",  # Goodix GF_TA 0506
        "05070000000000000000000000000000.drbin",  # DrGoodixUtils 0507
    ],
}

ELF_REQUIRED_SUFFIXES = (".so",)
ELF_REQUIRED_PREFIXES = ("vendor/bin/",)

OPTIONAL_WARNINGS = {
    "jiiov": ["vendor/etc/init/trustonic.rc", "vendor/lib/hw/anc.hal.so"],
    "goodix": [
        "vendor/etc/init/trustonic.rc",
        "vendor/lib64/hw/fingerprint.goodix.default.so",
    ],
}


def parse_elf(path):
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return None
    if len(data) < 20 or data[:4] != b"\x7fELF":
        return None
    cls, endian = data[4], data[5]
    if endian != 1 or cls not in (1, 2):
        return {"unsupported": True, "class": cls}
    try:
        if cls == 2:
            if len(data) < 64:
                return None
            vals = struct.unpack_from("<HHIQQQIHHHHHH", data, 16)
        else:
            if len(data) < 52:
                return None
            vals = struct.unpack_from("<HHIIIIIHHHHHH", data, 16)
        (_, _, _, _, phoff, _, _, _, phentsize, phnum, _, _, _) = vals
        phdrs = []
        for i in range(min(phnum, 256)):
            off = phoff + i * phentsize
            if phentsize <= 0 or off + phentsize > len(data):
                break
            if cls == 2:
                (p_type, _, p_offset, p_vaddr, _, p_filesz, _, _) = \
                    struct.unpack_from("<IIQQQQQQ", data, off)
            else:
                (p_type, p_offset, p_vaddr, _, p_filesz, _, _, _) = \
                    struct.unpack_from("<IIIIIIII", data, off)
            phdrs.append((p_type, p_offset, p_vaddr, p_filesz))
        interp = None
        dyn = None
        for p_type, p_offset, _, p_filesz in phdrs:
            if p_type == 3 and p_filesz and p_offset + p_filesz <= len(data):
                raw = data[p_offset:p_offset + p_filesz].split(b"\0", 1)[0]
                interp = raw.decode("utf-8", "replace")
            elif p_type == 2 and p_filesz:
                dyn = (p_offset, p_filesz)
        needed = []
        soname = None
        if dyn:
            entsize = 16 if cls == 2 else 8
            entries = []
            for i in range(min(dyn[1] // entsize, 4096)):
                off = dyn[0] + i * entsize
                if off + entsize > len(data):
                    break
                if cls == 2:
                    tag, val = struct.unpack_from("<qQ", data, off)
                else:
                    tag, val = struct.unpack_from("<iI", data, off)
                if tag == 0:
                    break
                entries.append((tag, val))
            strtab_v = None
            for tag, val in entries:
                if tag == 5:
                    strtab_v = val
                    break
            if strtab_v is not None:
                strtab_off = None
                for p_type, p_offset, p_vaddr, p_filesz in phdrs:
                    if p_type == 1 and p_vaddr <= strtab_v < p_vaddr + p_filesz:
                        strtab_off = p_offset + (strtab_v - p_vaddr)
                        break
                if strtab_off is not None:
                    for tag, val in entries:
                        if tag in (1, 14):
                            pos = strtab_off + val
                            if pos < len(data):
                                name = data[pos:].split(b"\0", 1)[0]
                                name = name.decode("utf-8", "replace")
                                if tag == 1:
                                    needed.append(name)
                                else:
                                    soname = name
        return {"class": cls, "interp": interp, "needed": needed,
                "soname": soname}
    except (struct.error, ValueError, IndexError):
        return None


def resolve_image_path(root, image_path):
    """Resolve an absolute in-image path inside root; never escape root."""
    parts = [p for p in image_path.split("/") if p and p != "."]
    stack = []
    hops = 0
    while parts:
        part = parts.pop(0)
        if part == "..":
            if not stack:
                return None
            stack.pop()
            continue
        stack.append(part)
        host = os.path.join(root, *stack)
        if os.path.islink(host):
            hops += 1
            if hops > 20:
                return None
            try:
                target = os.readlink(host)
            except OSError:
                return None
            stack.pop()
            tparts = [p for p in target.split("/") if p and p != "."]
            if target.startswith("/"):
                stack = []
            parts = tparts + parts
    host = os.path.join(root, *stack) if stack else root
    return host if os.path.exists(host) else None


def find_lib(root, soname, bits):
    sub = "lib64" if bits == 64 else "lib"
    candidates = [
        "system/%s/%s" % (sub, soname),
        "vendor/%s/%s" % (sub, soname),
        "vendor/%s/hw/%s" % (sub, soname),
        "system/%s/hw/%s" % (sub, soname),
        "apex/com.android.runtime/%s/bionic/%s" % (sub, soname),
    ]
    for rel in candidates:
        host = resolve_image_path(root, "/" + rel)
        if host and os.path.isfile(host):
            return "/" + rel, host
    return None, None


def check_closure(root, start_rel_paths, errors, warnings):
    queue = []
    for rel in start_rel_paths:
        host = resolve_image_path(root, "/" + rel)
        if host and os.path.isfile(host):
            queue.append(("/" + rel, host))
    seen = set()
    checked = 0
    missing = []
    while queue:
        img, host = queue.pop(0)
        key = os.path.normpath(host)
        if key in seen:
            continue
        seen.add(key)
        info = parse_elf(host)
        if info is None:
            errors.append("%s: not a parseable ELF file" % img)
            continue
        if info.get("unsupported"):
            errors.append("%s: unsupported ELF class/endian" % img)
            continue
        checked += 1
        interp = info.get("interp")
        if interp:
            ip = resolve_image_path(root, interp)
            if not ip or not os.path.isfile(ip):
                missing.append({"file": img, "name": interp,
                                "kind": "interpreter"})
                errors.append("%s: missing interpreter %s" % (img, interp))
            else:
                queue.append((interp, ip))
        bits = 64 if info["class"] == 2 else 32
        for dep in info["needed"]:
            rel, dh = find_lib(root, dep, bits)
            if not dh:
                missing.append({"file": img, "name": dep, "kind": "needed"})
                errors.append("%s: unresolved DT_NEEDED %s" % (img, dep))
            else:
                queue.append((rel, dh))
    return checked, missing


def is_executable(path):
    st = os.stat(path)
    return stat.S_ISREG(st.st_mode) and bool(st.st_mode & 0o111)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", required=True,
                    help="owner-staged chroot image root (contains system/ and vendor/)")
    ap.add_argument("--vendor", choices=("jiiov", "goodix"), default="jiiov")
    ap.add_argument("--state", default="",
                    help="optional /var/lib/omamobile-fp-oulu to check")
    ap.add_argument("--marker", default="",
                    help="optional opt-in marker path to check")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    root = os.path.abspath(args.root)
    errors = []
    warnings = []
    if not os.path.isdir(root):
        errors.append("root %s is not a directory" % root)
    for d in ("system", "vendor"):
        p = os.path.join(root, d)
        if not os.path.isdir(p) or os.path.islink(p):
            errors.append("missing image directory %s/" % d)

    required = list(COMMON_FILES) + list(VENDOR_FILES[args.vendor])
    for rel in required:
        host = resolve_image_path(root, "/" + rel)
        if not host or not os.path.isfile(host):
            errors.append("missing required file /%s" % rel)
        elif rel.startswith(ELF_REQUIRED_PREFIXES) or rel.endswith(ELF_REQUIRED_SUFFIXES):
            if parse_elf(host) is None:
                errors.append("/%s is not an ELF file" % rel)

    for rel in OPTIONAL_WARNINGS[args.vendor]:
        host = resolve_image_path(root, "/" + rel)
        if not host or not os.path.isfile(host):
            warnings.append("optional /%s not staged" % rel)

    # mcRegistry TA/driver containers may live in vendor/app or system/app.
    for name in MC_REGISTRY_FILES[args.vendor]:
        found = False
        for base in ("vendor/app/mcRegistry", "system/app/mcRegistry"):
            host = resolve_image_path(root, "/%s/%s" % (base, name))
            if host and os.path.isfile(host):
                found = True
                if base.startswith("system"):
                    warnings.append("/%s/%s is in system, trustonic.rc expects vendor/app" % (base, name))
                break
        if not found:
            errors.append("missing mcRegistry container %s (vendor/app/mcRegistry or system/app/mcRegistry)" % name)

    helper_rel = "omamobile/omamobile-foulu-hal"
    helper = resolve_image_path(root, "/" + helper_rel)
    if not helper or not os.path.isfile(helper):
        errors.append("missing owner-built chroot HAL helper /%s" % helper_rel)
    elif not is_executable(helper):
        errors.append("/%s is not executable" % helper_rel)
    elif parse_elf(helper) is None:
        errors.append("/%s is not an ELF file (must be a bionic binary)" % helper_rel)

    # ELF dependency closure over required ELF binaries, helper and libs.
    start = []
    for rel in required:
        if rel.startswith(ELF_REQUIRED_PREFIXES) or rel.endswith(ELF_REQUIRED_SUFFIXES):
            start.append(rel)
    if helper and os.path.isfile(helper):
        start.append(helper_rel)
    elf_checked, missing = check_closure(root, start, errors, warnings)

    if args.state:
        state = os.path.abspath(args.state)
        for sub in ("persist/mcRegistry", "data"):
            p = os.path.join(state, sub)
            if not os.path.isdir(p) or os.path.islink(p):
                errors.append("state: missing directory %s" % sub)
        reg = os.path.join(state, "persist/mcRegistry")
        try:
            entries = [n for n in os.listdir(reg) if not n.startswith(".")]
        except OSError:
            entries = []
        if not entries:
            errors.append("state: private mcRegistry copy is empty")
        tee = os.path.join(state, "tee-args")
        if not os.path.isfile(tee) or os.path.getsize(tee) == 0:
            errors.append("state: tee-args is missing or empty")
        else:
            mode = stat.S_IMODE(os.stat(tee).st_mode)
            if mode & 0o077:
                warnings.append("state: tee-args mode is %04o (expected 0600)" % mode)
        for sub in ("persist/mcRegistry", "data", ""):
            p = os.path.join(state, sub) if sub else state
            try:
                mode = stat.S_IMODE(os.stat(p).st_mode)
            except OSError:
                continue
            if mode & 0o077:
                warnings.append("state: %s mode is %04o (expected 0700)" % (sub or ".", mode))

    if args.marker:
        marker = os.path.abspath(args.marker)
        if not os.path.exists(marker):
            errors.append("opt-in marker %s is missing" % marker)
        elif os.path.islink(marker) or not os.path.isfile(marker):
            errors.append("opt-in marker %s is not a regular file" % marker)

    result = {
        "schema": "omamobile-oulu-fp-closure/1",
        "vendor": args.vendor,
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "missing_deps": missing,
        "elf_files_checked": elf_checked,
    }
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        for e in errors:
            print("ERROR: %s" % e)
        for w in warnings:
            print("WARN: %s" % w)
        print("closure %s: vendor=%s elf_files=%d errors=%d warnings=%d" % (
            "OK" if not errors else "FAIL", args.vendor, elf_checked,
            len(errors), len(warnings)))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
