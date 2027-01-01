#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline helpers for Omamobile's MediaTek LK (mtk-lk) v4 boot images.

  wrap-dtb FDT OUT            wrap an FDT blob in a dt_table (magic 0xd7b7ab1e)
  extract-dtb VENDOR_BOOT OUT copy the dt_table wrapper out of a local stock
                              vendor_boot.img (the user's own file, never committed)
  empty-cpio OUT              write a deterministic empty newc cpio (to give
                              lz4 -l for the empty platform ramdisk fragment)
  check-payload PATH --compression gzip|lz4-legacy --payload kernel|initramfs|fragment
                              validate a compressed kernel, initramfs or
                              fragment by decompressing it
  validate IMAGES_DIR ...     check the three built images' headers, layout and
                              compressed payloads

No vendor boot, DTB or other vendor blob is stored here; stock inputs stay
the user's own local copies. Sizes and field names follow the stock oulu
vendor_boot/boot/init_boot header/layout evidence.
"""
import argparse
import gzip
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

PAGE = 4096
BOOT_MAGIC = b'ANDROID!'
VENDOR_MAGIC = b'VNDRBOOT'
DT_TABLE_MAGIC = 0xd7b7ab1e
FDT_MAGIC = b'\xd0\x0d\xfe\xed'
LZ4_LEGACY_MAGIC = b'\x02\x21\x4c\x18'
ARM64_IMAGE_MAGIC = b'ARMd'
ARM64_IMAGE_HEADER_SIZE = 64

BOOT_HEADER_V4_SIZE = 1584
VENDOR_HEADER_V4_SIZE = 2128
VENDOR_RAMDISK_ENTRY_SIZE = 108

MTK_KERNEL_ADDR = 0x40000000
MTK_RAMDISK_ADDR = 0x66f00000
MTK_TAGS_ADDR = 0x47c80000
MTK_DTB_ADDR = 0x47c80000
DT_TABLE_PAGE_SIZE = 2048

BOOT_PARTITION_MAX = 0x4000000       # 64 MiB
INIT_BOOT_PARTITION_MAX = 0x800000   # 8 MiB
VENDOR_BOOT_PARTITION_MAX = 0x4000000  # 64 MiB


def die(msg):
    print(f'error: {msg}', file=sys.stderr)
    raise SystemExit(1)


def align_up(value, alignment):
    return (value + alignment - 1) // alignment * alignment


def repr_addr(value):
    return f'0x{value:x}'


def check_arm64_image(blob, where):
    if len(blob) < ARM64_IMAGE_HEADER_SIZE or blob[0x38:0x3c] != ARM64_IMAGE_MAGIC:
        die(f'{where}: not an arm64 Linux Image (missing ARMd header magic at 0x38)')


def check_newc_cpio(blob, where):
    if len(blob) < 110:
        die(f'{where}: decompressed payload is too small to be a newc cpio archive')
    pos = 0
    while pos + 110 <= len(blob):
        magic = blob[pos:pos + 6]
        if magic not in (b'070701', b'070702'):
            if not any(blob[pos:]):
                break
            die(f'{where}: decompressed payload is not a newc cpio archive (bad magic at offset {pos})')
        fields = []
        for i in (6, 11):
            raw = blob[pos + 6 + i * 8:pos + 6 + (i + 1) * 8]
            try:
                fields.append(int(raw, 16))
            except ValueError:
                die(f'{where}: newc cpio header at offset {pos} has a non-hex field')
        filesize, namesize = fields
        name_start = pos + 110
        if namesize < 1 or name_start + namesize > len(blob):
            die(f'{where}: truncated newc cpio header at offset {pos}')
        name = blob[name_start:name_start + namesize - 1]
        pos = (name_start + namesize + 3) // 4 * 4
        if name == b'TRAILER!!!':
            return
        if filesize > len(blob) or pos + filesize > len(blob):
            die(f'{where}: truncated newc cpio entry {name.decode(errors="replace")!r}')
        pos = (pos + filesize + 3) // 4 * 4
    die(f'{where}: newc cpio archive has no TRAILER!!! entry (truncated?)')


def check_gzip_stream(blob, where):
    if len(blob) < 2 or blob[:2] != b'\x1f\x8b':
        starts = blob[:2].hex() if blob else 'nothing'
        die(f'{where}: starts {starts}, not gzip (1f8b)')
    try:
        data = gzip.decompress(blob)
    except (OSError, EOFError, ValueError, zlib.error) as exc:
        die(f'{where}: invalid gzip stream: {exc}')
    if not data:
        die(f'{where}: invalid gzip stream: decompresses to 0 bytes')
    return data


def check_gzip_kernel(blob, where):
    check_arm64_image(check_gzip_stream(blob, where), where)


def check_lz4_legacy(blob, where, payload=None):
    if len(blob) < 4 or blob[:4] != LZ4_LEGACY_MAGIC:
        starts = blob[:4].hex() if blob else 'nothing'
        die(f'{where}: starts {starts}, not LZ4 legacy (02214c18)')
    lz4 = shutil.which('lz4')
    if not lz4:
        die(f'{where}: lz4 is needed to validate the LZ4 legacy stream')
    result = subprocess.run([lz4, '-d', '-c', '-'], input=blob,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode != 0:
        text = result.stderr.decode(errors='replace').replace('\r', '\n')
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        reason = lines[0] if lines else f'lz4 -d exited {result.returncode}'
        die(f'{where}: invalid LZ4 legacy stream: {reason}')
    data = result.stdout
    if not data:
        die(f'{where}: invalid LZ4 legacy stream: decompresses to 0 bytes')
    if payload == 'kernel':
        check_arm64_image(data, where)
    elif payload in ('initramfs', 'fragment'):
        check_newc_cpio(data, where)


def check_fdt(blob, where, size=None):
    if len(blob) < 8 or blob[:4] != FDT_MAGIC:
        die(f'{where}: not an FDT (expected magic d00dfeed)')
    total = struct.unpack_from('>I', blob, 4)[0]
    if total < 8:
        die(f'{where}: FDT totalsize {total} is too small')
    if size is not None and total > size:
        die(f'{where}: FDT totalsize {total} exceeds its {size}-byte container')
    if total > len(blob):
        die(f'{where}: FDT totalsize {total} exceeds the {len(blob)}-byte file')


def check_dt_table(blob, where):
    if len(blob) < 32:
        die(f'{where}: dt_table is {len(blob)} bytes, shorter than its 32-byte header')
    magic, total, header_size, entry_size, count, entries_offset, page_size, version = \
        struct.unpack_from('>8I', blob, 0)
    if magic != DT_TABLE_MAGIC:
        die(f'{where}: bad dt_table magic 0x{magic:08x} (want 0x{DT_TABLE_MAGIC:08x})')
    if total != len(blob):
        die(f'{where}: dt_table total_size {total} != {len(blob)} bytes')
    if header_size < 32 or entry_size < 32 or entries_offset < header_size:
        die(f'{where}: bad dt_table geometry header={header_size} entry={entry_size} offset={entries_offset}')
    if page_size != DT_TABLE_PAGE_SIZE:
        die(f'{where}: dt_table page_size {page_size}, want {DT_TABLE_PAGE_SIZE}')
    if version != 0:
        die(f'{where}: dt_table version {version}, want 0')
    if count < 1:
        die(f'{where}: dt_table has no entries')
    end = entries_offset + count * entry_size
    if end > total:
        die(f'{where}: dt_table entries end at {end}, past total_size {total}')
    entries = []
    for i in range(count):
        off = entries_offset + i * entry_size
        dt_size, dt_offset, dt_id, dt_rev = struct.unpack_from('>4I', blob, off)
        if dt_offset < end or dt_offset + dt_size > total:
            die(f'{where}: dt_table entry {i} (size {dt_size} offset {dt_offset}) is outside the table')
        check_fdt(blob[dt_offset:dt_offset + dt_size],
                  f'{where}: dt_table entry {i}', dt_size)
        entries.append((dt_size, dt_offset, dt_id, dt_rev))
    return total, page_size, entries


def cmd_wrap_dtb(args):
    fdt = Path(args.fdt).read_bytes()
    check_fdt(fdt, args.fdt)
    total = 64 + len(fdt)
    header = struct.pack('>8I', DT_TABLE_MAGIC, total, 32, 32, 1, 32,
                         DT_TABLE_PAGE_SIZE, 0)
    entry = struct.pack('>8I', len(fdt), 64, 0, 0, 0, 0, 0, 0)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(header + entry + fdt)
    print(f'dt_table: wrapped FDT ({len(fdt)} bytes) in {total} bytes, page_size {DT_TABLE_PAGE_SIZE}, 1 entry')


def cmd_extract_dtb(args):
    path = Path(args.vendor_boot)
    size = path.stat().st_size
    if size < PAGE:
        die(f'{args.vendor_boot}: smaller than one 4096-byte page')
    with path.open('rb') as f:
        header = f.read(PAGE)
        if header[:8] != VENDOR_MAGIC:
            die(f'{args.vendor_boot}: not a vendor_boot image (magic {header[:8]!r}, want VNDRBOOT)')
        version = struct.unpack_from('<I', header, 8)[0]
        page_size = struct.unpack_from('<I', header, 12)[0]
        kernel_addr, ramdisk_addr, ramdisk_size = struct.unpack_from('<3I', header, 16)
        tags_addr = struct.unpack_from('<I', header, 2076)[0]
        header_size = struct.unpack_from('<I', header, 2096)[0]
        dtb_size = struct.unpack_from('<I', header, 2100)[0]
        dtb_addr = struct.unpack_from('<Q', header, 2104)[0]
        if version != 4:
            die(f'{args.vendor_boot}: vendor_boot header version {version}, want 4')
        if page_size != PAGE:
            die(f'{args.vendor_boot}: page_size {page_size}, want {PAGE}')
        if header_size != VENDOR_HEADER_V4_SIZE:
            die(f'{args.vendor_boot}: header_size {header_size}, want {VENDOR_HEADER_V4_SIZE}')
        for name, got, want in (
            ('kernel_addr', kernel_addr, MTK_KERNEL_ADDR),
            ('ramdisk_addr', ramdisk_addr, MTK_RAMDISK_ADDR),
            ('tags_addr', tags_addr, MTK_TAGS_ADDR),
            ('dtb_addr', dtb_addr, MTK_DTB_ADDR),
        ):
            if got != want:
                die(f'{args.vendor_boot}: {name} {repr_addr(got)}, want {repr_addr(want)} (not the MTK LK oulu layout)')
        if ramdisk_size == 0:
            die(f'{args.vendor_boot}: vendor_ramdisk_size is 0')
        if dtb_size == 0:
            die(f'{args.vendor_boot}: dtb_size is 0')
        dtb_offset = align_up(page_size + ramdisk_size, page_size)
        if dtb_offset + dtb_size > size:
            die(f'{args.vendor_boot}: DTB section {dtb_offset}+{dtb_size} is past the {size}-byte file')
        f.seek(dtb_offset)
        table = f.read(dtb_size)
    if len(table) != dtb_size:
        die(f'{args.vendor_boot}: short read of the DTB section')
    total, page, entries = check_dt_table(table, f'{args.vendor_boot} DTB section')
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(table)
    print(f'dt_table: extracted {len(table)} bytes from stock vendor_boot, page_size {page}, '
          f'{len(entries)} entr{"y" if len(entries) == 1 else "ies"}')


def cmd_empty_cpio(args):
    # Deterministic newc archive with one "." directory and the trailer,
    # owner 0:0, mtime 0, padded to a 512-byte block like cpio. This is the
    # empty platform ramdisk fragment; lz4 -l -9 turns it into the LZ4 legacy
    # fragment the stock v4 vendor_boot uses.
    out = bytearray()

    def entry(name, mode, nlink):
        name_b = name.encode() + b'\0'
        fields = [0, mode, 0, 0, nlink, 0, 0, 0, 0, 0, 0, len(name_b), 0]
        out.extend(b'070701' + b''.join(f'{v:08x}'.encode() for v in fields))
        out.extend(name_b)
        out.extend(b'\0' * (-len(out) % 4))

    entry('.', 0o040755, 2)
    entry('TRAILER!!!', 0, 1)
    out.extend(b'\0' * (-len(out) % 512))
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(out))
    print(f'empty cpio: {len(out)} bytes (deterministic newc, owner 0:0, mtime 0)')


def cmd_check_payload(args):
    blob = Path(args.path).read_bytes()
    if args.compression == 'gzip':
        if args.payload != 'kernel':
            die('gzip is valid only for the boot kernel')
        check_gzip_kernel(blob, args.path)
    else:
        check_lz4_legacy(blob, args.path, payload=args.payload)
    print(f'{args.path}: ok ({args.compression} {args.payload})')


def check_boot_image(path, compression):
    data = path.read_bytes()
    size = len(data)
    if size > BOOT_PARTITION_MAX:
        die(f'boot.img is {size} bytes, larger than the {BOOT_PARTITION_MAX}-byte partition')
    if len(data) < PAGE or data[:8] != BOOT_MAGIC:
        die('boot.img: not an Android boot image (magic ANDROID!)')
    kernel_size, ramdisk_size, os_version, header_size = struct.unpack_from('<4I', data, 8)
    header_version = struct.unpack_from('<I', data, 40)[0]
    cmdline = data[44:44 + 1536]
    signature_size = struct.unpack_from('<I', data, 1580)[0]
    if header_version != 4:
        die(f'boot.img: header_version {header_version}, want 4')
    if header_size != BOOT_HEADER_V4_SIZE:
        die(f'boot.img: header_size {header_size}, want {BOOT_HEADER_V4_SIZE}')
    if os_version != 0:
        die(f'boot.img: os_version word 0x{os_version:08x}, want 0')
    if any(cmdline):
        die('boot.img: cmdline is not empty')
    if signature_size != 0:
        die(f'boot.img: signature_size {signature_size}, want 0')
    if ramdisk_size != 0:
        die(f'boot.img: ramdisk_size {ramdisk_size}, want 0')
    if kernel_size == 0:
        die('boot.img: kernel_size is 0')
    expected = PAGE + align_up(kernel_size, PAGE) + align_up(ramdisk_size, PAGE)
    if size != expected:
        die(f'boot.img: size {size}, expected {expected} (extra data, footer or truncation)')
    kernel = data[PAGE:PAGE + kernel_size]
    if kernel[:2] == b'\x1f\x8b':
        check_gzip_kernel(kernel, 'boot.img kernel')
        got = 'gzip'
    elif kernel[:4] == LZ4_LEGACY_MAGIC:
        check_lz4_legacy(kernel, 'boot.img kernel', payload='kernel')
        got = 'lz4-legacy'
    else:
        die(f'boot.img: kernel starts {kernel[:4].hex()}, not gzip (1f8b) or LZ4 legacy (02214c18); '
            'raw Image is rejected by MTK LK')
    if compression and got != compression:
        die(f'boot.img: kernel is {got}, descriptor asked for {compression}')
    print(f'boot.img: ok (v4, header {header_size}, page {PAGE}, kernel {kernel_size} bytes, '
          f'{got}, ramdisk 0, os_version 0, cmdline empty, signature 0, no footer)')


def check_init_boot_image(path):
    data = path.read_bytes()
    size = len(data)
    if size > INIT_BOOT_PARTITION_MAX:
        die(f'init_boot.img is {size} bytes, larger than the {INIT_BOOT_PARTITION_MAX}-byte partition')
    if len(data) < PAGE or data[:8] != BOOT_MAGIC:
        die('init_boot.img: not an Android boot image (magic ANDROID!)')
    kernel_size, ramdisk_size, os_version, header_size = struct.unpack_from('<4I', data, 8)
    header_version = struct.unpack_from('<I', data, 40)[0]
    cmdline = data[44:44 + 1536]
    signature_size = struct.unpack_from('<I', data, 1580)[0]
    if header_version != 4:
        die(f'init_boot.img: header_version {header_version}, want 4')
    if header_size != BOOT_HEADER_V4_SIZE:
        die(f'init_boot.img: header_size {header_size}, want {BOOT_HEADER_V4_SIZE}')
    if os_version != 0:
        die(f'init_boot.img: os_version word 0x{os_version:08x}, want 0')
    if any(cmdline):
        die('init_boot.img: cmdline is not empty')
    if signature_size != 0:
        die(f'init_boot.img: signature_size {signature_size}, want 0')
    if kernel_size != 0:
        die(f'init_boot.img: kernel_size {kernel_size}, want 0')
    if ramdisk_size == 0:
        die('init_boot.img: ramdisk_size is 0')
    expected = PAGE + align_up(kernel_size, PAGE) + align_up(ramdisk_size, PAGE)
    if size != expected:
        die(f'init_boot.img: size {size}, expected {expected} (extra data, footer or truncation)')
    ramdisk = data[PAGE:PAGE + ramdisk_size]
    check_lz4_legacy(ramdisk, 'init_boot.img ramdisk', payload='initramfs')
    print(f'init_boot.img: ok (v4, header {header_size}, page {PAGE}, kernel 0, '
          f'ramdisk {ramdisk_size} bytes LZ4-legacy, os_version 0, cmdline empty, signature 0, no footer)')


def check_vendor_boot_image(path, expected_cmdline, dtb_table_path, fragment_path):
    data = path.read_bytes()
    size = len(data)
    if size > VENDOR_BOOT_PARTITION_MAX:
        die(f'vendor_boot.img is {size} bytes, larger than the {VENDOR_BOOT_PARTITION_MAX}-byte partition')
    if len(data) < PAGE or data[:8] != VENDOR_MAGIC:
        die('vendor_boot.img: not a vendor_boot image (magic VNDRBOOT)')
    version = struct.unpack_from('<I', data, 8)[0]
    page_size = struct.unpack_from('<I', data, 12)[0]
    kernel_addr, ramdisk_addr, ramdisk_size = struct.unpack_from('<3I', data, 16)
    cmdline_raw = data[28:28 + 2048]
    tags_addr = struct.unpack_from('<I', data, 2076)[0]
    name = data[2080:2096]
    header_size = struct.unpack_from('<I', data, 2096)[0]
    dtb_size = struct.unpack_from('<I', data, 2100)[0]
    dtb_addr = struct.unpack_from('<Q', data, 2104)[0]
    table_size, entry_num, entry_size, bootconfig_size = struct.unpack_from('<4I', data, 2112)
    if version != 4:
        die(f'vendor_boot.img: header version {version}, want 4')
    if page_size != PAGE:
        die(f'vendor_boot.img: page_size {page_size}, want {PAGE}')
    if header_size != VENDOR_HEADER_V4_SIZE:
        die(f'vendor_boot.img: header_size {header_size}, want {VENDOR_HEADER_V4_SIZE}')
    for field, got, want in (
        ('kernel_addr', kernel_addr, MTK_KERNEL_ADDR),
        ('ramdisk_addr', ramdisk_addr, MTK_RAMDISK_ADDR),
        ('tags_addr', tags_addr, MTK_TAGS_ADDR),
        ('dtb_addr', dtb_addr, MTK_DTB_ADDR),
    ):
        if got != want:
            die(f'vendor_boot.img: {field} {repr_addr(got)}, want {repr_addr(want)}')
    if any(name):
        die(f'vendor_boot.img: board name {name!r} is not empty')
    want_cmd = expected_cmdline.encode()
    got_cmd = cmdline_raw.split(b'\0', 1)[0]
    if got_cmd != want_cmd:
        die(f'vendor_boot.img: vendor_cmdline {got_cmd.decode(errors="replace")!r}, want {expected_cmdline!r}')
    if bootconfig_size != 0:
        die(f'vendor_boot.img: bootconfig_size {bootconfig_size}, want 0')
    if ramdisk_size == 0 or dtb_size == 0:
        die('vendor_boot.img: vendor_ramdisk_size or dtb_size is 0')
    if entry_num != 1 or entry_size != VENDOR_RAMDISK_ENTRY_SIZE or table_size != VENDOR_RAMDISK_ENTRY_SIZE:
        die(f'vendor_boot.img: ramdisk table size={table_size} entries={entry_num} entry_size={entry_size}; '
            f'want one {VENDOR_RAMDISK_ENTRY_SIZE}-byte entry and no recovery fragment')
    dtb_offset = align_up(page_size + ramdisk_size, page_size)
    table_offset = align_up(dtb_offset + dtb_size, page_size)
    expected_size = align_up(table_offset + table_size, page_size)
    if size != expected_size:
        die(f'vendor_boot.img: size {size}, expected {expected_size} (extra data, footer or truncation)')
    ramdisk = data[PAGE:PAGE + ramdisk_size]
    check_lz4_legacy(ramdisk, 'vendor_boot.img platform ramdisk', payload='fragment')
    if fragment_path:
        want_frag = Path(fragment_path).read_bytes()
        if ramdisk != want_frag:
            die(f'vendor_boot.img: platform ramdisk differs from {fragment_path}')
    e_size, e_offset, e_type = struct.unpack_from('<3I', data, table_offset)
    e_name = data[table_offset + 12:table_offset + 12 + 32]
    e_board = data[table_offset + 44:table_offset + 44 + 64]
    if e_size != ramdisk_size or e_offset != 0:
        die(f'vendor_boot.img: ramdisk entry size={e_size} offset={e_offset}, want {ramdisk_size} and 0')
    if e_type != 1:
        die(f'vendor_boot.img: ramdisk entry type {e_type}, want 1 (platform)')
    if any(e_name):
        die(f'vendor_boot.img: ramdisk entry name {e_name!r} is not empty')
    if any(e_board):
        die('vendor_boot.img: ramdisk entry board_id is not zero')
    dtb = data[dtb_offset:dtb_offset + dtb_size]
    total, dt_page, entries = check_dt_table(dtb, 'vendor_boot.img DTB section')
    if dtb_table_path:
        want_dtb = Path(dtb_table_path).read_bytes()
        if dtb != want_dtb:
            die(f'vendor_boot.img: DTB section differs from {dtb_table_path}')
    print(f'vendor_boot.img: ok (v4, header {header_size}, page {page_size}, '
          f'addrs {repr_addr(kernel_addr)}/{repr_addr(ramdisk_addr)}/{repr_addr(tags_addr)}/{repr_addr(dtb_addr)}, '
          f'cmdline {expected_cmdline!r}, name empty, bootconfig 0)')
    print(f'vendor_boot.img: ok (one platform ramdisk entry name empty size {ramdisk_size}, '
          f'LZ4-legacy, no recovery fragment)')
    print(f'vendor_boot.img: ok (dt_table {total} bytes magic 0x{DT_TABLE_MAGIC:08x}, '
          f'page_size {dt_page}, {len(entries)} FDT entr{"y" if len(entries) == 1 else "ies"}, no footer)')


def cmd_validate(args):
    img = Path(args.images_dir)
    if not img.is_dir():
        die(f'{args.images_dir}: not a directory')
    for forbidden in ('dtbo.img', 'vbmeta.img', 'vbmeta_system.img', 'preloader.img',
                      'vendor_kernel_boot.img'):
        if (img / forbidden).exists():
            die(f'{img}: {forbidden} must not be built for mtk-lk')
    if (img / 'overlays').exists():
        die(f'{img}: overlays/ must not be left among the mtk-lk images')
    dtbos = sorted(img.rglob('*.dtbo'))
    if dtbos:
        die(f'{img}: dtbo artifacts must not be left among the mtk-lk images: '
            f'{dtbos[0].relative_to(img)}')
    for name in ('boot.img', 'init_boot.img', 'vendor_boot.img'):
        if not (img / name).is_file():
            die(f'{img}: missing {name}')
    check_boot_image(img / 'boot.img', args.compression)
    check_init_boot_image(img / 'init_boot.img')
    check_vendor_boot_image(img / 'vendor_boot.img', args.cmdline,
                            args.dtb_table, args.fragment)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)

    q = sub.add_parser('wrap-dtb', help='wrap an FDT in a dt_table')
    q.add_argument('fdt')
    q.add_argument('out')
    q.set_defaults(func=cmd_wrap_dtb)

    q = sub.add_parser('extract-dtb', help='extract the dt_table from a stock vendor_boot.img')
    q.add_argument('vendor_boot')
    q.add_argument('out')
    q.set_defaults(func=cmd_extract_dtb)

    q = sub.add_parser('empty-cpio', help='write a deterministic empty newc cpio')
    q.add_argument('out')
    q.set_defaults(func=cmd_empty_cpio)

    q = sub.add_parser('check-payload', help='validate a compressed kernel, initramfs or fragment')
    q.add_argument('path')
    q.add_argument('--compression', choices=('gzip', 'lz4-legacy'), required=True)
    q.add_argument('--payload', choices=('kernel', 'initramfs', 'fragment'), required=True)
    q.set_defaults(func=cmd_check_payload)

    q = sub.add_parser('validate', help='check the mtk-lk boot images')
    q.add_argument('images_dir')
    q.add_argument('--cmdline', required=True)
    q.add_argument('--dtb-table')
    q.add_argument('--fragment')
    q.add_argument('--compression', choices=('gzip', 'lz4-legacy'))
    q.set_defaults(func=cmd_validate)

    args = p.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
