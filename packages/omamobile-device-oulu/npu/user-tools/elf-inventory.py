#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""elf-inventory.py - read-only ELF64 inventory for the oulu NPU userspace RE.

Prints a deterministic TSV (or JSON) summary of shared libraries/executables:
path, size, sha256, ELF type/machine, SONAME, DT_NEEDED, RPATH/RUNPATH,
dynamic symbols exported/imported, and notable Android ELF tags (packed
relocations, RELR, Android API note).  No external tools are required.

Usage:
  elf-inventory.py [--json] [--exports] [--imports] FILE_OR_DIR ...

This tool never runs or loads the binaries; it only parses ELF headers.
"""
import hashlib
import json
import os
import struct
import sys

SHT_DYNAMIC = 6
SHT_DYNSYM = 11
SHN_UNDEF = 0
STB_GLOBAL, STB_WEAK = 1, 2
STT_OBJECT, STT_FUNC = 1, 2
DT_NULL, DT_NEEDED, DT_SONAME, DT_RPATH, DT_RUNPATH = 0, 1, 14, 15, 29
DT_ANDROID_REL, DT_ANDROID_RELSZ = 0x6000000F, 0x60000010
DT_RELR, DT_RELRSZ = 0x24, 0x23
EM_AARCH64 = 183


class ElfError(Exception):
    pass


def u16(b, o):
    return struct.unpack_from("<H", b, o)[0]


def u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def u64(b, o):
    return struct.unpack_from("<Q", b, o)[0]


def cstr(b, o):
    if o < 0 or o >= len(b):
        return ""
    e = b.find(b"\0", o)
    if e < 0:
        e = len(b)
    return b[o:e].decode("utf-8", "replace")


def parse_elf(path):
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < 64 or data[:4] != b"\x7fELF":
        raise ElfError("not ELF")
    if data[4] != 2 or data[5] != 1:
        raise ElfError("not ELF64 little-endian")
    e_type, e_machine = u16(data, 16), u16(data, 18)
    e_shoff = u64(data, 40)
    e_shentsize, e_shnum, e_shstrndx = u16(data, 58), u16(data, 60), u16(data, 62)
    sections = []
    for i in range(e_shnum):
        o = e_shoff + i * e_shentsize
        if o + 64 > len(data):
            raise ElfError("truncated section table")
        sh_name, sh_type = u32(data, o), u32(data, o + 4)
        sh_offset, sh_size = u64(data, o + 24), u64(data, o + 32)
        sh_link, sh_info = u32(data, o + 40), u32(data, o + 44)
        sh_entsize = u64(data, o + 56)
        sections.append(dict(name_off=sh_name, type=sh_type, offset=sh_offset,
                             size=sh_size, link=sh_link, info=sh_info,
                             entsize=sh_entsize))
    shstr = b""
    if 0 <= e_shstrndx < len(sections):
        s = sections[e_shstrndx]
        shstr = data[s["offset"]:s["offset"] + s["size"]]
    for s in sections:
        s["name"] = cstr(shstr, s["name_off"])

    out = {
        "path": path, "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "elf_type": {1: "REL", 2: "EXEC", 3: "DYN", 4: "CORE"}.get(e_type, str(e_type)),
        "machine": {EM_AARCH64: "aarch64", 62: "x86_64", 40: "arm"}.get(e_machine, str(e_machine)),
        "soname": "", "needed": [], "rpath": "", "runpath": "",
        "android_rel": False, "relr": False, "android_api_note": None,
        "exports": [], "imports": [], "symbol_versions": [],
    }
    dynstr = b""
    dynsym = None
    for s in sections:
        if s["type"] == SHT_DYNAMIC and s["link"] < len(sections):
            dynstr = data[sections[s["link"]]["offset"]:sections[s["link"]]["offset"] + sections[s["link"]]["size"]]
            entsz = s["entsize"] or 16
            for o in range(s["offset"], s["offset"] + s["size"] - entsz + 1, entsz):
                tag, val = struct.unpack_from("<qQ", data, o)
                if tag == DT_NULL:
                    break
                if tag == DT_NEEDED:
                    out["needed"].append(cstr(dynstr, val))
                elif tag == DT_SONAME:
                    out["soname"] = cstr(dynstr, val)
                elif tag == DT_RPATH:
                    out["rpath"] = cstr(dynstr, val)
                elif tag == DT_RUNPATH:
                    out["runpath"] = cstr(dynstr, val)
                elif tag in (DT_ANDROID_REL, DT_ANDROID_RELSZ):
                    out["android_rel"] = True
                elif tag in (DT_RELR, DT_RELRSZ):
                    out["relr"] = True
        elif s["type"] == SHT_DYNSYM:
            dynsym = s
    for s in sections:
        if s["name"] == ".note.android.ident":
            # owner "Android\0", type 1, desc = API level (u32)
            o = s["offset"]
            namesz, descsz, ntype = u32(data, o), u32(data, o + 4), u32(data, o + 8)
            if ntype == 1 and descsz >= 4:
                out["android_api_note"] = u32(data, o + 12 + ((namesz + 3) & ~3))
    if dynsym:
        tabs = sections[dynsym["link"]]
        strtab = data[tabs["offset"]:tabs["offset"] + tabs["size"]]
        entsz = dynsym["entsize"] or 24
        seen_ver = set()
        for o in range(dynsym["offset"], dynsym["offset"] + dynsym["size"] - entsz + 1, entsz):
            st_name, st_info, st_other, st_shndx = struct.unpack_from("<IBBH", data, o)
            name = cstr(strtab, st_name)
            if not name:
                continue
            bind, typ = st_info >> 4, st_info & 0xF
            if st_shndx == SHN_UNDEF:
                out["imports"].append(name)
            elif bind in (STB_GLOBAL, STB_WEAK) and typ in (STT_FUNC, STT_OBJECT, 0):
                out["exports"].append(name)
            ver = st_other & 0x3
            if ver and ver not in seen_ver:
                seen_ver.add(ver)
                out["symbol_versions"].append(ver)
    out["exports"] = sorted(set(out["exports"]))
    out["imports"] = sorted(set(out["imports"]))
    out["export_count"] = len(out["exports"])
    out["import_count"] = len(out["imports"])
    return out


def collect(paths):
    files = []
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, names in os.walk(p):
                dirs.sort()
                for n in sorted(names):
                    fp = os.path.join(root, n)
                    if os.path.islink(fp) or not os.path.isfile(fp):
                        continue
                    files.append(fp)
        else:
            files.append(p)
    return files


def main(argv):
    as_json = "--exports" in argv or "--imports" in argv  # keep flags parsed below
    as_json = "--json" in argv
    show_exports = "--exports" in argv
    show_imports = "--imports" in argv
    paths = [a for a in argv[1:] if not a.startswith("--")]
    if not paths:
        print(__doc__)
        return 2
    rows = []
    for fp in collect(paths):
        try:
            row = parse_elf(fp)
        except (ElfError, OSError) as e:
            if len(paths) == 1 and os.path.isfile(paths[0]):
                print(f"error: {fp}: {e}", file=sys.stderr)
                return 1
            continue
        rows.append(row)
    if as_json:
        print(json.dumps(rows, indent=2, sort_keys=True))
        return 0
    for r in rows:
        print(f"PATH\t{r['path']}")
        print(f"SIZE\t{r['bytes']}\tSHA256\t{r['sha256']}")
        print(f"ELF\t{r['elf_type']}\t{r['machine']}\tAPI\t{r['android_api_note']}\tANDROID_REL\t{int(r['android_rel'])}\tRELR\t{int(r['relr'])}")
        print(f"SONAME\t{r['soname']}\tNEEDED\t{','.join(r['needed'])}")
        if r["rpath"] or r["runpath"]:
            print(f"RPATH\t{r['rpath']}\tRUNPATH\t{r['runpath']}")
        print(f"SYMBOLS\texports={r['export_count']}\timports={r['import_count']}")
        if show_exports:
            print("EXPORTS\t" + "\t".join(r["exports"]))
        if show_imports:
            print("IMPORTS\t" + "\t".join(r["imports"]))
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
