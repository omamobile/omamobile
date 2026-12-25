#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Pack tissot's Image.gz + appended DTB (Image.gz-dtb) and initramfs into an Android v0 boot image.

Geometry matches device/tissot/device.conf:
  header_version = 0, pagesize = 2048, base = 0x80000000,
  kernel_offset = 0x8000, ramdisk_offset = 0x1000000,
  second_offset = 0xf00000, tags_offset = 0x100.
"""
import argparse
import gzip
import hashlib
import json
import struct
import sys
from pathlib import Path

PAGE = 2048
BASE = 0x80000000
KERNEL_OFF = 0x00008000
RAMDISK_OFF = 0x01000000
SECOND_OFF = 0x00f00000
TAGS_OFF = 0x00000100
HDR_VERSION = 0
CMDLINE = "console=tty0 rdinit=/init panic=10 printk.devkmsg=on rootwait"
BOOT_PARTITION_BYTES = 64 * 1024 * 1024
LK2ND_WINDOW = 42_147_840


def image_size(path: Path) -> int:
    # The arm64 header includes BSS in image_size. The compressed payload
    # can fit the v0 header layout but still overwrite lk2nd's initrd.
    with gzip.open(path, "rb") as image:
        header = image.read(64)
    if header[56:60] != b"ARM\x64":
        raise SystemExit("missing arm64 Image header")
    size, = struct.unpack_from("<Q", header, 16)
    if not 0 < size <= LK2ND_WINDOW:
        raise SystemExit(f"arm64 Image size {size} outside lk2nd window {LK2ND_WINDOW}")
    return size


def pad(b: bytes) -> bytes:
    r = len(b) % PAGE
    return b + (b"\0" * (PAGE - r) if r else b"")


def check_layout(kernel: bytes, ramdisk: bytes) -> None:
    room = RAMDISK_OFF - KERNEL_OFF
    if len(kernel) > room:
        raise SystemExit(
            f"Image.gz-dtb is {len(kernel)} bytes, exceeding {room} bytes "
            f"between kernel_offset {KERNEL_OFF:#x} and ramdisk_offset {RAMDISK_OFF:#x}")
    end = RAMDISK_OFF + len(ramdisk)
    if end > BOOT_PARTITION_BYTES * 4:
        raise SystemExit(f"the loaded image would reach {end:#x}, which is implausible")


def build_header(kernel: bytes, ramdisk: bytes, cmdline: str) -> bytes:
    cmd = cmdline.encode()
    if len(cmd) > 511:
        raise SystemExit(f"cmdline is {len(cmd)} bytes; the v0 header holds 512 with its NUL")
    h = bytearray(PAGE)
    h[0:8] = b"ANDROID!"
    struct.pack_into("<10I", h, 8,
                     len(kernel), BASE + KERNEL_OFF,
                     len(ramdisk), BASE + RAMDISK_OFF,
                     0, BASE + SECOND_OFF,
                     BASE + TAGS_OFF, PAGE, HDR_VERSION, 0)
    h[64:64 + len(cmd)] = cmd
    return bytes(h)


def verify(img: bytes, kernel: bytes, ramdisk: bytes, cmdline: str) -> None:
    if img[:8] != b"ANDROID!":
        raise SystemExit("bad magic in the image we just built")
    ks, ka, rs, ra, ss, sa, tags, ps, hv, _ = struct.unpack_from("<10I", img, 8)
    if (ks, rs, ss) != (len(kernel), len(ramdisk), 0):
        raise SystemExit(f"sizes disagree: {(ks, rs, ss)}")
    if (ka, ra, sa, tags, ps, hv) != (
            BASE + KERNEL_OFF, BASE + RAMDISK_OFF, BASE + SECOND_OFF,
            BASE + TAGS_OFF, PAGE, HDR_VERSION):
        raise SystemExit(f"geometry disagrees with device.conf: {(ka, ra, sa, tags, ps, hv)}")
    if img[64:64 + len(cmdline.encode())].decode() != cmdline:
        raise SystemExit("cmdline did not survive")
    k0 = PAGE
    if img[k0:k0 + len(kernel)] != kernel:
        raise SystemExit("kernel payload misplaced")
    r0 = k0 + len(pad(kernel))
    if img[r0:r0 + len(ramdisk)] != ramdisk:
        raise SystemExit("ramdisk payload misplaced")
    if kernel.rfind(b"\xd0\x0d\xfe\xed") < 0:
        raise SystemExit("no FDT magic in Image.gz-dtb: the DTB was not appended")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kernel", type=Path, required=True, help="Image.gz")
    ap.add_argument("--dtb", type=Path, required=True, help="msm8953-xiaomi-tissot.dtb")
    ap.add_argument("--ramdisk", type=Path, required=True, help="initramfs.cpio.gz")
    ap.add_argument("--out", type=Path, required=True, help="output directory")
    ap.add_argument("--cmdline", default=CMDLINE)
    a = ap.parse_args()

    a.out.mkdir(parents=True, exist_ok=True)
    size = image_size(a.kernel)
    dtb = a.dtb.read_bytes()
    if not dtb.startswith(b"\xd0\x0d\xfe\xed"):
        raise SystemExit("missing FDT magic")
    kernel = a.kernel.read_bytes() + dtb
    ramdisk = a.ramdisk.read_bytes()
    (a.out / "Image.gz-dtb").write_bytes(kernel)

    check_layout(kernel, ramdisk)
    img = build_header(kernel, ramdisk, a.cmdline) + pad(kernel) + pad(ramdisk)
    verify(img, kernel, ramdisk, a.cmdline)
    if len(img) > BOOT_PARTITION_BYTES:
        raise SystemExit(f"image is {len(img)} bytes; tissot's boot partition holds "
                         f"{BOOT_PARTITION_BYTES}")

    out = a.out / "boot.img"
    out.write_bytes(img)
    manifest = {
        "device": "tissot",
        "header_version": HDR_VERSION,
        "pagesize": PAGE,
        "base": hex(BASE),
        "cmdline": a.cmdline,
        "kernel_bytes": len(kernel),
        "arm64_image_size": size,
        "dtb_bytes": a.dtb.stat().st_size,
        "ramdisk_bytes": len(ramdisk),
        "boot_bytes": len(img),
        "boot_partition_bytes": BOOT_PARTITION_BYTES,
        "headroom_bytes": BOOT_PARTITION_BYTES - len(img),
        "kernel_sha256": hashlib.sha256(kernel).hexdigest(),
        "ramdisk_sha256": hashlib.sha256(ramdisk).hexdigest(),
        "boot_sha256": hashlib.sha256(img).hexdigest(),
        "hardware_boot_tested": False,
    }
    (a.out / "BOOT-MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"packed {out} ({len(img)} bytes, {manifest['headroom_bytes']} spare in the partition)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
