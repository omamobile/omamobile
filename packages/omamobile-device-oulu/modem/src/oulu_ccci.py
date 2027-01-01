#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CCCI packet, FS and RPC server codecs for MT6878/oulu mainline driver.

Protocol facts come from the owner's vendor-interface observations and the
Plinius/CMF MT6878 mainline references. This file is licensed
GPL-2.0-or-later because it was written while using those GPL protocol
references; it contains no vendor code, no blob or NV data.

Safety properties of FsServer (enforced in code, tested offline):
  * base snapshot (`root`) is only ever opened read-only; every create,
    write, truncate, rename, delete, mkdir or rmdir lands in `overlay`
    (tmpfs in production) - never in the base tree;
  * OTP ops (0x101d-0x1020) return FS_UNSUPPORTED_DRIVER_FUNCTION;
  * `..`/relative traversal and paths outside a drive root are refused;
  * log messages never include file contents or identity data.

RpcServer safety:
  * stock 0x4015 (mdcap/AAC) writes /dev/block/by-name/para; this server
    refuses it (-1) and never opens block devices;
  * 0x4014 DRDI copy reads a staged user-supplied regular file image
    (never a block device) and writes only the RPC DRDI mmap/buffer.
"""
from __future__ import annotations

import errno
import os
import stat
import struct
import tempfile
import time
from dataclasses import dataclass, field

CCCI_HDR_LEN = 16
CCCI_HDR_FMT = "<IIHHI"  # data0, len, channel, seq, slot
FS_MORE = 1 << 31
FS_RESP = 0xFFFF0000
FS_FRAG_DATA = 0xD80
READ_MAX = 1 << 24
MAX_PARAM_COUNT = 0x1000
MAX_PARAM_LEN = READ_MAX
FS_PARTIAL_MAX_BYTES = 64 * 1024
FS_PARTIAL_MAX_SLOTS = 64
FS_PARTIAL_TTL = 5.0

# FS error codes (MediaTek fs_errcode.h, via Plinius modemd/fs.rs spec)
FS_ERROR_RESERVED = -1
FS_PARAM_ERROR = -2
FS_DRIVE_NOT_FOUND = -4
FS_TOO_MANY_FILES = -5
FS_NO_MORE_FILES = -6
FS_FILE_NOT_FOUND = -9
FS_INVALID_FILE_HANDLE = -10
FS_UNSUPPORTED = -12
FS_ACCESS_DENIED = -16
FS_GENERAL_FAILURE = -18
FS_PATH_NOT_FOUND = -19
FS_READ_ONLY = -45
FS_PATH_OVER_LEN = -49

# FS open flags
FS_OPEN_READ_ONLY = 0x100
FS_OPEN_CREATE = 0x10000
FS_OPEN_CREATE_ALWAYS = 0x20000
FS_OPEN_COMMITTED = 0x1000000
FS_OPEN_NONBLOCK = 0x10000000
FSYNC_ON_CLOSE = FS_OPEN_CREATE | FS_OPEN_CREATE_ALWAYS | FS_OPEN_COMMITTED

# FS attribute / search / move
FS_ATTR_READ_ONLY = 0x01
FS_ATTR_DIR = 0x10
FS_SEARCH_FILE = 0x04
FS_SEARCH_DIR = 0x08
FS_SEARCH_RECURSIVE = 0x10
FS_MOVE_COPY = 0x1
FS_MOVE_KILL = 0x2
FS_MOVE_OVERWRITE = 0x10000

FS_MAX_HANDLE = 0x80
PATH_MAX = 0x1000
DOS_DIR_ENTRY_SIZE = 0x34
DISK_INFO_SIZE = 0x54

# CMPT opid bits
CMPT_OPEN = 0x01
CMPT_GETSIZE = 0x02
CMPT_SEEK = 0x04
CMPT_READ = 0x08
CMPT_CLOSE = 0x10
CMPT_WRITE = 0x20

DRIVE_DIRS = {
    ord("Z"): "nvdata/md",
    ord("X"): "protect_f/md",
    ord("Y"): "protect_s/md",
    ord("W"): "firmware",
    ord("V"): "nvdata/md_cmn",
    ord("U"): "mdlpm",
    ord("T"): "mdota",
    ord("S"): "nvcfg",
    ord("R"): "etc_md",
    ord("Q"): "data_de_md",
}


class CcciError(ValueError):
    pass


@dataclass
class CcciHeader:
    data0: int = 0
    len: int = 0
    channel: int = 0
    seq: int = 0
    slot: int = 0

    def pack(self) -> bytes:
        return struct.pack(CCCI_HDR_FMT, self.data0, self.len, self.channel, self.seq, self.slot)

    @classmethod
    def unpack(cls, data: bytes) -> "CcciHeader":
        if len(data) < CCCI_HDR_LEN:
            raise CcciError("short CCCI header")
        return cls(*struct.unpack_from(CCCI_HDR_FMT, data, 0))


def u32_at(b: bytes, off: int = 0) -> int | None:
    if off < 0 or off + 4 > len(b):
        return None
    return struct.unpack_from("<I", b, off)[0]


def s32_at(b: bytes, off: int = 0) -> int | None:
    v = u32_at(b, off)
    if v is None:
        return None
    return struct.unpack("<i", struct.pack("<I", v))[0]


def u32p(v: int) -> bytes:
    return struct.pack("<I", v & 0xFFFFFFFF)


def i32p(v: int) -> bytes:
    return struct.pack("<i", v if -0x80000000 <= v <= 0x7FFFFFFF else -0x80000000)


def build_params(op: int, params: list[bytes]) -> bytes:
    out = bytearray()
    out += u32p(op)
    out += u32p(len(params))
    for p in params:
        p = bytes(p)
        out += u32p(len(p))
        out += p
        out += b"\x00" * ((4 - len(p) % 4) % 4)
    return bytes(out)


def parse_params(buf: bytes, *, strict: bool = True) -> tuple[int, list[bytes]]:
    if len(buf) < 8:
        if strict:
            raise CcciError("short param header")
        return (u32_at(buf, 0) or 0), []
    op = struct.unpack_from("<I", buf, 0)[0]
    n = struct.unpack_from("<I", buf, 4)[0]
    if strict and n > MAX_PARAM_COUNT:
        raise CcciError("unreasonable param count")
    args: list[bytes] = []
    off = 8
    for _ in range(n):
        if off + 4 > len(buf):
            if strict:
                raise CcciError("truncated param length")
            break
        ln = struct.unpack_from("<I", buf, off)[0]
        if strict and ln > MAX_PARAM_LEN:
            raise CcciError("unreasonable param length")
        start = off + 4
        end = start + ln
        if strict and end > len(buf):
            raise CcciError("truncated param value")
        if not strict:
            end = min(end, len(buf))
        args.append(bytes(buf[start:end]))
        off = start + ((ln + 3) & ~3)
        if strict and off > len(buf):
            raise CcciError("truncated param padding")
    return op, args


def parse_header(pkt: bytes) -> CcciHeader | None:
    try:
        return CcciHeader.unpack(pkt)
    except CcciError:
        return None


def make_header_packet(header: CcciHeader, body: bytes) -> bytes:
    h = CcciHeader(
        data0=header.data0,
        len=CCCI_HDR_LEN + len(body),
        channel=header.channel,
        seq=header.seq,
        slot=header.slot,
    )
    return h.pack() + body


def _cstr(b: bytes) -> str:
    end = b.find(b"\x00")
    if end >= 0:
        b = b[:end]
    return b.decode("utf-8", "replace")


def _fs_err(e: OSError) -> int:
    code = e.errno
    if code in (errno.EMFILE, errno.ENFILE):
        return FS_TOO_MANY_FILES
    if code in (errno.EACCES, errno.EPERM):
        return FS_ACCESS_DENIED
    if code == errno.ENOENT:
        return FS_FILE_NOT_FOUND
    if code == errno.EROFS:
        return FS_READ_ONLY
    if code == errno.ENAMETOOLONG:
        return FS_PATH_OVER_LEN
    return FS_GENERAL_FAILURE


def _pat_match(pat: bytes, name: bytes) -> bool:
    # Iterative wildcard match for '*' and '?' (stock pattern matcher).
    pi = ni = 0
    star = -1
    match = 0
    while ni < len(name):
        if pi < len(pat) and pat[pi] in (ord("?"), name[ni]):
            pi += 1
            ni += 1
        elif pi < len(pat) and pat[pi] == ord("*"):
            star = pi
            match = ni
            pi += 1
        elif star != -1:
            pi = star + 1
            match += 1
            ni = match
        else:
            return False
    while pi < len(pat) and pat[pi] == ord("*"):
        pi += 1
    return pi == len(pat)


def _dos_datetime(ts: float) -> int:
    try:
        tm = time.localtime(ts)
        year = max(0, tm.tm_year - 1980) & 0x7F
        v = ((tm.tm_sec // 2) & 0x1F)
        v |= (tm.tm_min & 0x3F) << 5
        v |= (tm.tm_hour & 0x1F) << 11
        v |= (tm.tm_mday & 0x1F) << 16
        v |= (tm.tm_mon & 0x0F) << 21
        v |= year << 25
        return v & 0xFFFFFFFF
    except (OverflowError, OSError, ValueError):
        return 0


def _is_block(path: str | bytes) -> bool:
    try:
        return stat.S_ISBLK(os.stat(path).st_mode)
    except OSError:
        return False


def paths_overlap(a, b) -> bool:
    """True if two absolute paths are equal or one contains the other."""
    if a == b:
        return True
    slash = b"/" if isinstance(a, bytes) else "/"
    a_prefix = a.rstrip(slash) + slash
    b_prefix = b.rstrip(slash) + slash
    return a.startswith(b_prefix) or b.startswith(a_prefix)


@dataclass
class _Handle:
    kind: str  # "file" or "search"
    path: bytes = b""
    fd: int = -1
    flags: int = 0
    dirty: bool = False
    # search state
    entries: list[bytes] = field(default_factory=list)
    index: int = 0
    dir_b: bytes = b""
    dir_o: bytes = b""
    pattern: bytes = b""
    attr: int = 0
    mask: int = 0


class FsServer:
    """RAM-overlay FS server."""

    def __init__(self, root: str, overlay: str | None = None, *,
                 log=None, debug: bool = False):
        if _is_block(root):
            raise ValueError("FS root must not be a block device")
        root = os.path.realpath(root)
        if not os.path.isdir(root):
            raise ValueError(f"FS root is not a directory: {root}")
        if overlay is not None:
            if _is_block(overlay):
                raise ValueError("FS overlay must not be a block device")
            overlay = os.path.realpath(overlay)
            if paths_overlap(root, overlay):
                raise ValueError("FS overlay must not equal or be nested with FS root")
            os.makedirs(overlay, exist_ok=True)
            if not os.path.isdir(overlay):
                raise ValueError(f"FS overlay is not a directory: {overlay}")
            if paths_overlap(root, overlay):
                raise ValueError("FS overlay must not equal or be nested with FS root")
        self.root = root
        self.overlay = overlay
        self.log = log or (lambda msg: None)
        self.debug = debug
        self.handles: dict[int, _Handle] = {}

    # ----------------------------------------------------------- paths
    @staticmethod
    def _wcs_to_cs(raw: bytes) -> bytes:
        out = bytearray()
        i = 0
        n = len(raw)
        while i + 1 < n:
            c = raw[i]
            i += 2
            if c == 0:
                break
            if len(out) >= PATH_MAX - 4:
                break
            if c == ord("\\"):
                c = ord("/")
            if c == ord(".") and out and out[-1] == ord("."):
                raise CcciError("relative path refused")
            out.append(c)
        z = out.find(0)
        if z >= 0:
            del out[z:]
        return bytes(out)

    def _drive_bases(self, letter: int) -> tuple[bytes, bytes | None]:
        sub = DRIVE_DIRS.get(letter)
        if sub is None:
            raise KeyError(letter)
        b = os.path.join(self.root.encode(), sub.encode())
        o = os.path.join(self.overlay.encode(), sub.encode()) if self.overlay else None
        return b, o

    def _host_path(self, raw: bytes) -> tuple[bytes, bytes | None, int]:
        try:
            path = self._wcs_to_cs(raw)
        except CcciError:
            raise _FsCode(FS_ACCESS_DENIED)
        if len(path) < 2 or path[1:2] != b":" or path[0] not in DRIVE_DIRS:
            raise _FsCode(FS_PATH_NOT_FOUND)
        letter = path[0]
        base, over = self._drive_bases(letter)
        rel = path[2:]
        # Defense in depth: never allow .. components or NUL.
        if b"\x00" in rel or any(part == b".." for part in rel.split(b"/")):
            raise _FsCode(FS_ACCESS_DENIED)
        hb = base + rel
        ho = (over + rel) if over is not None else None
        # Resolve symlink escape on the base snapshot (read-only check).
        base_real = os.path.realpath(base)
        if os.path.exists(hb):
            rb = os.path.realpath(hb)
        else:
            rb = os.path.join(os.path.realpath(os.path.dirname(hb)), os.path.basename(hb))
        if not (rb == base_real or rb.startswith(base_real + b"/")):
            raise _FsCode(FS_ACCESS_DENIED)
        return hb, ho, letter

    def _ov_parent(self, ho: bytes) -> None:
        parent = os.path.dirname(ho)
        if self.overlay is not None:
            # create parent dirs inside overlay only
            ov_real = os.path.realpath(self.overlay.encode())
            # find directory part relative to overlay
            rel = parent
            os.makedirs(parent, mode=0o770, exist_ok=True)
            if not os.path.realpath(parent).startswith(ov_real):
                raise _FsCode(FS_ACCESS_DENIED)

    def _ov_realpath_ok(self, ho: bytes) -> bool:
        if self.overlay is None:
            return False
        ov_real = os.path.realpath(self.overlay.encode())
        p = ho
        # Resolve nearest existing ancestor.
        while not os.path.lexists(p):
            parent = os.path.dirname(p)
            if parent == p:
                break
            p = parent
        rp = os.path.realpath(p)
        return rp == ov_real or rp.startswith(ov_real + b"/")

    def _exists_pair(self, hb: bytes, ho: bytes | None) -> tuple[bool, bool]:
        return os.path.lexists(hb), (ho is not None and os.path.lexists(ho))

    def _stat_path(self, hb: bytes, ho: bytes | None) -> os.stat_result:
        if ho is not None and os.path.lexists(ho):
            return os.lstat(ho)
        return os.lstat(hb)

    def _choose_existing(self, hb: bytes, ho: bytes | None) -> bytes | None:
        if ho is not None and os.path.lexists(ho):
            return ho
        if os.path.lexists(hb):
            return hb
        return None

    # ----------------------------------------------------------- handles
    def _alloc_handle(self) -> int | None:
        for h in range(1, FS_MAX_HANDLE + 1):
            if h not in self.handles:
                return h
        return None

    def _get(self, h: int) -> _Handle:
        if h not in self.handles or h > FS_MAX_HANDLE:
            raise _FsCode(FS_INVALID_FILE_HANDLE)
        return self.handles[h]

    # ----------------------------------------------------------- dispatch
    def handle(self, op: int, args: list[bytes]) -> list[bytes]:
        try:
            res = self._handle(op, args)
        except _FsCode as e:
            res = [i32p(e.code)]
        except _Missing:
            self.log(f"fs: op 0x{op:x}: too few parameters ({len(args)})")
            res = [i32p(FS_PARAM_ERROR)]
        except OSError as e:
            res = [i32p(_fs_err(e))]
        self.log(f"fs: op 0x{op:x} args={len(args)} -> {len(res)} params")
        return res

    def _handle(self, op: int, args: list[bytes]) -> list[bytes]:
        a = _Args(args)
        if op == 0x1001:
            return [i32p(self._open(a.raw(0), a.u32(1)))]
        if op == 0x1002:
            return [i32p(self._seek(a.u32(0), a.s32(1), a.u32(2)))]
        if op == 0x1003:
            ret, data = self._read(a.u32(0), a.u32(1))
            return [i32p(ret), u32p(len(data)), data]
        if op == 0x1004:
            ln = a.u32(2)
            data = a.raw(1)[:ln]
            ret, n = self._write(a.u32(0), data)
            return [i32p(ret), i32p(n)]
        if op == 0x1005:
            return [i32p(self._close(a.u32(0)))]
        if op == 0x1006:
            return [i32p(self._close_all())]
        if op == 0x1007:
            return [i32p(self._create_dir(a.raw(0)))]
        if op == 0x1008:
            return [i32p(self._remove_dir(a.raw(0)))]
        if op == 0x1009:
            ret, size = self._file_size(a.u32(0))
            return [i32p(ret), u32p(size)]
        if op == 0x100A:
            return [i32p(self._folder_size(a.raw(0), a.u32(1)))]
        if op == 0x100B:
            return [i32p(self._rename(a.raw(0), a.raw(1)))]
        if op == 0x100C:
            return [i32p(self._move(a.raw(0), a.raw(1), a.u32(2)))]
        if op == 0x100D:
            return [i32p(self._count(a.raw(0), a.u32(1)))]
        if op == 0x100E:
            return self._disk_info()
        if op == 0x100F:
            return [i32p(self._delete(a.raw(0)))]
        if op == 0x1010:
            return [i32p(self._attributes(a.raw(0)))]
        if op == 0x1011:
            raw_path = a.raw(0)
            flags = a.u32(1)
            raw_hint = a.raw(2)
            ret = self._open(raw_path, flags)
            hint = raw_hint[:8].ljust(8, b"\x00")
            return [i32p(ret), hint]
        if op == 0x1012:
            return self._find_first(a.raw(0), a.u8(1), a.u8(2), a.u32(3))
        if op == 0x1013:
            return self._find_next(a.u32(0), a.u32(1))
        if op == 0x1014:
            return [i32p(self._find_close(a.u32(0)))]
        if op in (0x1015, 0x1019, 0x101C):
            return [i32p(0)]
        if op == 0x1016:
            return [i32p(1)]
        if op == 0x1017:
            self._close_all()
            return []
        if op == 0x1018:
            return [i32p(self._xdelete(a.raw(0), a.u32(1)))]
        if op == 0x101A:
            return [i32p(self._get_drive(a.u32(0), a.u32(1), a.u32(2)))]
        if op == 0x101B:
            return [i32p(self._cluster_size(a.u32(0)))]
        if op in (0x101D, 0x1020):
            return [i32p(FS_UNSUPPORTED)]
        if op == 0x101E:
            ln = min(a.u32(2), READ_MAX)
            return [i32p(FS_UNSUPPORTED), b"\x00" * ln]
        if op == 0x101F:
            return [i32p(FS_UNSUPPORTED), i32p(0)]
        if op == 0x1021:
            return [i32p(FS_GENERAL_FAILURE)]
        if op == 0x1022:
            return self._cmpt_read(a.raw(0), a.raw(1))
        if op == 0x1023:
            return [i32p(FS_PARAM_ERROR)]
        if op == 0x1024:
            return self._cmpt_write(a.raw(0), a.raw(1), a.raw(2, b""))
        if op == 0x1025:
            return self._get_file_detail(a.raw(0))
        if op == 0x1026:
            return self._cmpt_read_ex(a.raw(0), a.raw(1))
        self.log(f"fs: unknown op 0x{op:x}")
        return [i32p(FS_PARAM_ERROR)]

    # ----------------------------------------------------------- file ops
    def _open(self, raw: bytes, flags: int) -> int:
        try:
            hb, ho, _ = self._host_path(raw)
        except _FsCode as e:
            return e.code
        ro = bool(flags & FS_OPEN_READ_ONLY)
        if ho is not None and not self._ov_realpath_ok(ho):
            return FS_ACCESS_DENIED
        if ro:
            target = self._choose_existing(hb, ho)
            if target is None:
                return FS_FILE_NOT_FOUND
            if os.path.isdir(target):
                return FS_GENERAL_FAILURE
            try:
                fd = os.open(target, os.O_RDONLY | os.O_CLOEXEC)
            except OSError as e:
                return _fs_err(e)
            h = self._alloc_handle()
            if h is None:
                os.close(fd)
                return FS_TOO_MANY_FILES
            self.handles[h] = _Handle(kind="file", path=target, fd=fd, flags=flags)
            return h
        # Any write path goes to the RAM overlay only.
        if ho is None:
            return FS_READ_ONLY
        exists_b = os.path.lexists(hb)
        exists_o = os.path.lexists(ho)
        try:
            if not exists_o:
                if exists_b:
                    if os.path.isdir(hb):
                        return FS_GENERAL_FAILURE
                    self._ov_parent(ho)
                    fd = os.open(ho, os.O_RDWR | os.O_CREAT | os.O_TRUNC, 0o660)
                    try:
                        if not (flags & FS_OPEN_CREATE_ALWAYS):
                            with open(hb, "rb") as src:
                                while True:
                                    chunk = src.read(65536)
                                    if not chunk:
                                        break
                                    os.write(fd, chunk)
                            os.lseek(fd, 0, os.SEEK_SET)
                        h = self._alloc_handle()
                        if h is None:
                            os.close(fd)
                            return FS_TOO_MANY_FILES
                        self.handles[h] = _Handle(kind="file", path=ho, fd=fd, flags=flags)
                        return h
                    except Exception:
                        try:
                            os.close(fd)
                        except OSError:
                            pass
                        raise
                if not (flags & (FS_OPEN_CREATE | FS_OPEN_CREATE_ALWAYS)):
                    return FS_FILE_NOT_FOUND
                self._ov_parent(ho)
                fd = os.open(ho, os.O_RDWR | os.O_CREAT, 0o660)
            else:
                if os.path.isdir(ho):
                    return FS_GENERAL_FAILURE
                oflags = os.O_RDWR | os.O_CLOEXEC
                if flags & FS_OPEN_CREATE_ALWAYS:
                    oflags |= os.O_TRUNC
                if flags & FS_OPEN_CREATE and not (flags & FS_OPEN_CREATE_ALWAYS):
                    oflags |= os.O_CREAT
                fd = os.open(ho, oflags, 0o660)
            if flags & FS_OPEN_CREATE_ALWAYS:
                os.ftruncate(fd, 0)
            h = self._alloc_handle()
            if h is None:
                os.close(fd)
                return FS_TOO_MANY_FILES
            self.handles[h] = _Handle(kind="file", path=ho, fd=fd, flags=flags)
            return h
        except OSError as e:
            return _fs_err(e)

    def _seek(self, h: int, offset: int, whence: int) -> int:
        try:
            hd = self._get(h)
        except _FsCode as e:
            return e.code
        if hd.kind != "file":
            return FS_GENERAL_FAILURE
        if whence >= 3:
            return FS_PARAM_ERROR
        try:
            return os.lseek(hd.fd, offset, whence)
        except OSError as e:
            return _fs_err(e)

    def _read(self, h: int, length: int) -> tuple[int, bytes]:
        try:
            hd = self._get(h)
        except _FsCode as e:
            return e.code, b""
        if hd.kind != "file":
            return FS_GENERAL_FAILURE, b""
        try:
            return 0, os.read(hd.fd, min(length, READ_MAX))
        except OSError as e:
            return _fs_err(e), b""

    def _write(self, h: int, data: bytes) -> tuple[int, int]:
        try:
            hd = self._get(h)
        except _FsCode as e:
            return e.code, 0
        if hd.kind != "file":
            return FS_GENERAL_FAILURE, -1
        try:
            n = os.write(hd.fd, data)
            if n < 0:
                n = 0
            hd.dirty = True
            return 0, n
        except OSError as e:
            return _fs_err(e), -1

    def _file_size(self, h: int) -> tuple[int, int]:
        try:
            hd = self._get(h)
        except _FsCode as e:
            return e.code, 0
        if hd.kind != "file":
            return FS_GENERAL_FAILURE, 0
        try:
            return 0, os.fstat(hd.fd).st_size
        except OSError as e:
            return _fs_err(e), 0

    def _close(self, h: int) -> int:
        try:
            hd = self._get(h)
        except _FsCode as e:
            return e.code
        self.handles.pop(h, None)
        if hd.kind == "file":
            if hd.fd >= 0:
                try:
                    if hd.dirty or (hd.flags & FSYNC_ON_CLOSE):
                        os.fsync(hd.fd)
                    os.close(hd.fd)
                except OSError as e:
                    return _fs_err(e)
        return 0

    def _close_all(self) -> int:
        ret = 0
        for h in sorted(list(self.handles)):
            hd = self.handles.pop(h, None)
            if hd and hd.kind == "file" and hd.fd >= 0:
                try:
                    os.close(hd.fd)
                except OSError as e:
                    ret = _fs_err(e)
        return ret

    # ----------------------------------------------------------- namespace
    def _path_error(self, fn) -> int:
        try:
            return fn()
        except _FsCode as e:
            return e.code
        except OSError as e:
            return _fs_err(e)

    def _create_dir(self, raw: bytes) -> int:
        def run():
            hb, ho, _ = self._host_path(raw)
            if ho is None:
                return FS_READ_ONLY
            if not self._ov_realpath_ok(ho):
                return FS_ACCESS_DENIED
            self._ov_parent(ho)
            os.mkdir(ho, 0o770)
            return 0
        return self._path_error(run)

    def _remove_dir(self, raw: bytes) -> int:
        def run():
            hb, ho, _ = self._host_path(raw)
            if ho is None or not os.path.lexists(ho):
                return FS_READ_ONLY if os.path.lexists(hb) else FS_FILE_NOT_FOUND
            os.rmdir(ho)
            return 0
        return self._path_error(run)

    def _delete(self, raw: bytes) -> int:
        def run():
            hb, ho, _ = self._host_path(raw)
            if ho is None or not os.path.lexists(ho):
                return FS_READ_ONLY if os.path.lexists(hb) else FS_FILE_NOT_FOUND
            os.unlink(ho)
            return 0
        return self._path_error(run)

    def _rename(self, raw_src: bytes, raw_dst: bytes) -> int:
        def run():
            hb_s, ho_s, _ = self._host_path(raw_src)
            hb_d, ho_d, _ = self._host_path(raw_dst)
            if ho_s is None or not os.path.lexists(ho_s):
                return FS_READ_ONLY if os.path.lexists(hb_s) else FS_FILE_NOT_FOUND
            if ho_d is None:
                return FS_READ_ONLY
            self._ov_parent(ho_d)
            os.rename(ho_s, ho_d)
            return 0
        return self._path_error(run)

    def _move(self, raw_src: bytes, raw_dst: bytes, flag: int) -> int:
        def run():
            hb_s, ho_s, _ = self._host_path(raw_src)
            hb_d, ho_d, _ = self._host_path(raw_dst)
            if ho_s is None or ho_d is None:
                return FS_READ_ONLY
            # Collapse "." and duplicate "/" aliases before any comparison or
            # host operation, so two spellings of one entry stay one entry.
            hb_s = os.path.normpath(hb_s)
            ho_s = os.path.normpath(ho_s)
            hb_d = os.path.normpath(hb_d)
            ho_d = os.path.normpath(ho_d)
            allowed = FS_MOVE_COPY | FS_MOVE_KILL | FS_MOVE_OVERWRITE
            if (flag & (FS_MOVE_COPY | FS_MOVE_KILL)) == 0 or flag & ~allowed:
                return FS_PARAM_ERROR
            src = self._choose_existing(hb_s, ho_s)
            if src is None:
                return FS_FILE_NOT_FOUND
            src_is_overlay = src == ho_s and os.path.lexists(ho_s)
            if src == ho_s and not self._ov_realpath_ok(ho_s):
                return FS_ACCESS_DENIED
            src_paths = (hb_s, ho_s)
            dst_paths = (hb_d, ho_d)
            for a in src_paths:
                ra = os.path.realpath(a)
                for b in dst_paths:
                    if a == b or ra == os.path.realpath(b):
                        return FS_PARAM_ERROR
            if flag & FS_MOVE_KILL:
                if not src_is_overlay:
                    return FS_READ_ONLY
                if self._is_read_only(src) > 0:
                    return FS_READ_ONLY
            if os.path.isdir(src):
                return FS_GENERAL_FAILURE
            if not self._ov_realpath_ok(ho_d):
                return FS_ACCESS_DENIED
            dst_exists_b = os.path.lexists(hb_d)
            dst_exists_o = os.path.lexists(ho_d)
            if dst_exists_b or dst_exists_o:
                if not (flag & FS_MOVE_OVERWRITE):
                    return FS_ACCESS_DENIED
                if not dst_exists_o:
                    return FS_READ_ONLY
                if self._is_read_only(ho_d) > 0:
                    return FS_READ_ONLY
            try:
                with open(src, "rb") as f:
                    data = f.read()
            except OSError as e:
                return _fs_err(e)
            self._ov_parent(ho_d)
            dest_dir = os.path.dirname(ho_d)
            tmp = None
            try:
                fd, tmp = tempfile.mkstemp(prefix=b".oulu-move-", dir=dest_dir)
                try:
                    os.fchmod(fd, 0o660)
                    view = memoryview(data)
                    while view:
                        n = os.write(fd, view)
                        if n <= 0:
                            raise OSError(errno.EIO, "short write")
                        view = view[n:]
                finally:
                    os.close(fd)
                if os.path.lexists(ho_d):
                    if os.path.isdir(ho_d):
                        ret = self._xdelete(raw_dst, 0x1C)
                        if ret < 0:
                            return ret
                    elif not (flag & FS_MOVE_OVERWRITE):
                        return FS_ACCESS_DENIED
                os.replace(tmp, ho_d)
                tmp = None
            except OSError as e:
                return _fs_err(e)
            finally:
                if tmp is not None:
                    try:
                        os.unlink(tmp)
                    except OSError:
                        pass
            if flag & FS_MOVE_KILL:
                try:
                    os.unlink(ho_s)
                except OSError as e:
                    return _fs_err(e)
            return 0
        return self._path_error(run)

    def _is_read_only(self, path: bytes) -> int:
        try:
            mode = os.stat(path).st_mode
        except OSError as e:
            return _fs_err(e)
        if mode & 0o222 or mode & 0o111:
            return 0
        return 1 if mode & 0o444 else 0

    def _attributes_path(self, hb: bytes, ho: bytes | None) -> int:
        try:
            p = self._choose_existing(hb, ho)
            if p is None:
                return FS_FILE_NOT_FOUND
            st = os.lstat(p)
            ro = 1 if ((st.st_mode & 0o222) == 0 and (st.st_mode & 0o444)) else 0
            attr = (FS_ATTR_READ_ONLY if ro else 0)
            if stat.S_ISDIR(st.st_mode):
                attr |= FS_ATTR_DIR
            return attr
        except OSError as e:
            return _fs_err(e)

    def _attributes(self, raw: bytes) -> int:
        def run():
            hb, ho, _ = self._host_path(raw)
            return self._attributes_path(hb, ho)
        return self._path_error(run)

    def _get_file_detail(self, raw: bytes) -> list[bytes]:
        detail = b"\x00" * 0x18
        try:
            hb, ho, _ = self._host_path(raw)
            p = self._choose_existing(hb, ho)
            if p is None:
                return [i32p(FS_FILE_NOT_FOUND), detail]
            st = os.lstat(p)
            detail = b"".join(struct.pack("<Q", int(t)) for t in (st.st_mtime, st.st_atime, st.st_ctime))
            return [i32p(0), detail]
        except _FsCode as e:
            return [i32p(e.code), detail]
        except OSError as e:
            return [i32p(_fs_err(e)), detail]

    # ----------------------------------------------------------- search
    def _listdir_union(self, dir_b: bytes, dir_o: bytes | None) -> list[bytes]:
        names: set[bytes] = set()
        for d in (dir_b, dir_o):
            if d is None:
                continue
            try:
                with os.scandir(d) as it:
                    for ent in it:
                        names.add(ent.name if isinstance(ent.name, bytes) else ent.name.encode())
            except OSError:
                pass
        return sorted(names)

    def _recursive_search(self, hb: bytes, ho: bytes | None, mode: int, depth: int = 0) -> tuple[int, int]:
        if depth > 64:
            return FS_GENERAL_FAILURE, 0
        cs = self._cluster_size(ord("Z"))
        if cs < 0:
            cs = 0
        count = 0
        clusters = 0
        for name in self._listdir_union(hb, ho):
            child_b = hb + b"/" + name
            child_o = (ho + b"/" + name) if ho is not None else None
            if len(child_b) >= PATH_MAX - 1:
                return FS_PATH_OVER_LEN, clusters
            p = self._choose_existing(child_b, child_o)
            if p is None:
                continue
            try:
                st = os.lstat(p)
            except OSError:
                continue
            if stat.S_ISDIR(st.st_mode):
                if mode & FS_SEARCH_DIR:
                    count += 1
                if mode & FS_SEARCH_RECURSIVE:
                    n, c = self._recursive_search(child_b, child_o, mode, depth + 1)
                    if n < 0:
                        return n, clusters
                    count += n
                    clusters += c
            elif stat.S_ISREG(st.st_mode) and (mode & FS_SEARCH_FILE):
                if st.st_size > 0 and cs > 0:
                    clusters += st.st_size // cs + 1
                count += 1
        return count, clusters

    def _count(self, raw: bytes, mode: int) -> int:
        def run():
            hb, ho, _ = self._host_path(raw)
            p = self._choose_existing(hb, ho)
            if p is None:
                return FS_FILE_NOT_FOUND
            if not os.path.isdir(p):
                return FS_PARAM_ERROR
            return self._recursive_search(hb, ho, mode)[0]
        return self._path_error(run)

    def _folder_size(self, raw: bytes, flag: int) -> int:
        def run():
            hb, ho, letter = self._host_path(raw)
            p = self._choose_existing(hb, ho)
            if p is None:
                return FS_FILE_NOT_FOUND
            if not os.path.isdir(p):
                return FS_PARAM_ERROR
            cs = self._cluster_size(letter)
            if cs < 0:
                cs = 0
            n, clusters = self._recursive_search(
                hb, ho, FS_SEARCH_FILE | FS_SEARCH_DIR | FS_SEARCH_RECURSIVE)
            if n < 0:
                return n
            return clusters if flag == 2 else clusters * cs
        return self._path_error(run)

    def _recursive_delete(self, hb: bytes, ho: bytes | None, flag: int, depth: int = 0) -> int:
        if depth > 64:
            return FS_GENERAL_FAILURE
        if ho is None:
            return FS_READ_ONLY
        n = 0
        for name in self._listdir_union(hb, ho):
            child_b = hb + b"/" + name
            child_o = ho + b"/" + name
            if len(child_b) >= PATH_MAX - 1:
                return FS_PATH_OVER_LEN
            p = self._choose_existing(child_b, child_o)
            if p is None:
                continue
            st = os.lstat(p)
            if stat.S_ISDIR(st.st_mode):
                if flag & FS_SEARCH_RECURSIVE:
                    r = self._recursive_delete(child_b, child_o, flag, depth + 1)
                    if r < 0:
                        return r
                    n += r
                if flag & FS_SEARCH_DIR:
                    if os.path.lexists(child_o):
                        os.rmdir(child_o)
                        n += 1
                    else:
                        return FS_READ_ONLY
            elif stat.S_ISREG(st.st_mode) and (flag & FS_SEARCH_FILE):
                if not os.path.lexists(child_o):
                    return FS_READ_ONLY
                os.unlink(child_o)
                n += 1
        return n

    def _xdelete(self, raw: bytes, flag: int) -> int:
        def run():
            hb, ho, _ = self._host_path(raw)
            p = self._choose_existing(hb, ho)
            if p is None:
                return FS_FILE_NOT_FOUND
            if not os.path.isdir(p):
                return FS_PARAM_ERROR
            if flag & 0x1C == 0 or flag & ~0x1C:
                return FS_PARAM_ERROR
            n = self._recursive_delete(hb, ho, flag)
            if n < 0:
                return n
            if (flag & (FS_SEARCH_DIR | FS_SEARCH_RECURSIVE)) == (FS_SEARCH_DIR | FS_SEARCH_RECURSIVE):
                if ho is not None and os.path.lexists(ho):
                    os.rmdir(ho)
                    n += 1
                else:
                    return FS_READ_ONLY
            return n
        return self._path_error(run)

    def _next_match(self, hd: _Handle, maxlen: int) -> tuple[int, bytes, bytes]:
        empty = b"\x00" * DOS_DIR_ENTRY_SIZE
        if hd.kind != "search":
            return FS_INVALID_FILE_HANDLE, empty, b""
        while hd.index < len(hd.entries):
            name = hd.entries[hd.index]
            hd.index += 1
            if not _pat_match(hd.pattern, name):
                continue
            child_b = hd.dir_b + b"/" + name
            child_o = (hd.dir_o + b"/" + name) if hd.dir_o is not None else None
            attr = self._attributes_path(child_b, child_o)
            if attr < 0:
                continue
            if hd.attr & (~attr & 0xFF) != 0 or (hd.mask & attr) != 0:
                continue
            p = self._choose_existing(child_b, child_o)
            try:
                st = os.lstat(p) if p else None
            except OSError:
                st = None
            mtime = st.st_mtime if st else 0
            size = st.st_size if st else 0
            entry = bytearray(DOS_DIR_ENTRY_SIZE)
            entry[0x0B] = attr & 0xFF
            entry[0x0C] = 1 if len(name) < maxlen else 0
            dt = _dos_datetime(mtime).to_bytes(4, "little")
            entry[0x0E:0x12] = dt
            entry[0x16:0x1A] = dt
            entry[0x1C:0x20] = (size & 0xFFFFFFFF).to_bytes(4, "little")
            if maxlen == 0:
                wname = b""
            else:
                count = len(name) if len(name) < maxlen else maxlen - 1
                if count <= 0:
                    wname = b""
                else:
                    wname = b"".join(
                        bytes([c, 0]) for c in name[:count]).replace(b"/\x00", b"\\\x00") + b"\x00\x00"
            hd.path = child_b
            return 0, bytes(entry), wname
        return FS_NO_MORE_FILES, empty, b""

    def _find_first(self, raw: bytes, attr: int, mask: int, maxlen: int) -> list[bytes]:
        empty = b"\x00" * DOS_DIR_ENTRY_SIZE
        try:
            hb, ho, _ = self._host_path(raw)
        except _FsCode as e:
            return [i32p(e.code), empty, b""]
        slash = hb.rfind(b"/")
        if slash < 1:
            return [i32p(FS_PATH_NOT_FOUND), empty, b""]
        dir_b, pattern = hb[:slash], hb[slash + 1:]
        if len(pattern) >= 0x100:
            return [i32p(FS_PATH_OVER_LEN), empty, b""]
        dir_o = None
        if ho is not None:
            slash_o = ho.rfind(b"/")
            dir_o = ho[:slash_o] if slash_o >= 1 else ho
        # A search needs a real directory in overlay or base.
        if not (os.path.isdir(dir_b) or (dir_o and os.path.isdir(dir_o))):
            return [i32p(FS_PATH_NOT_FOUND), empty, b""]
        hd = _Handle(
            kind="search",
            entries=self._listdir_union(dir_b, dir_o),
            dir_b=dir_b, dir_o=dir_o, pattern=pattern, attr=attr, mask=mask,
        )
        ret, entry, name = self._next_match(hd, maxlen)
        if ret < 0:
            return [i32p(ret), entry, b""]
        h = self._alloc_handle()
        if h is None:
            return [i32p(FS_TOO_MANY_FILES), empty, b""]
        self.handles[h] = hd
        return [i32p(h), entry, name]

    def _find_next(self, h: int, maxlen: int) -> list[bytes]:
        empty = b"\x00" * DOS_DIR_ENTRY_SIZE
        try:
            hd = self._get(h)
        except _FsCode as e:
            return [i32p(e.code), empty, b""]
        ret, entry, name = self._next_match(hd, maxlen)
        return [i32p(ret), entry, name]

    def _find_close(self, h: int) -> int:
        try:
            hd = self._get(h)
        except _FsCode as e:
            return e.code
        self.handles.pop(h, None)
        if hd.kind == "file" and hd.fd >= 0:
            try:
                os.close(hd.fd)
            except OSError as e:
                return _fs_err(e)
        return 0

    # ----------------------------------------------------------- volume
    def _cluster_size(self, letter: int) -> int:
        if not (ord("A") <= letter <= ord("Z")) or letter not in DRIVE_DIRS:
            return FS_DRIVE_NOT_FOUND
        base, over = self._drive_bases(letter)
        p = over if (over is not None and os.path.isdir(over)) else base
        try:
            return os.statvfs(p).f_bsize
        except OSError:
            if p != self.overlay and self.overlay:
                try:
                    return os.statvfs(self.overlay).f_bsize
                except OSError:
                    pass
            return FS_GENERAL_FAILURE

    def _disk_info(self) -> list[bytes]:
        info = bytearray(DISK_INFO_SIZE)
        base, over = self._drive_bases(ord("Z"))
        p = over if (over is not None and os.path.isdir(over)) else base
        if not os.path.isdir(p):
            p = self.overlay or self.root
        try:
            st = os.statvfs(p)
        except OSError:
            return [i32p(FS_ERROR_RESERVED), bytes(info)]
        def put(off, val):
            info[off:off + 4] = (val & 0xFFFFFFFF).to_bytes(4, "little")
        put(0x30, 0x200)
        put(0x34, st.f_bsize >> 9)
        put(0x38, st.f_blocks)
        put(0x40, 0x200)
        return [i32p(0), bytes(info)]

    def _get_drive(self, typ: int, serial: int, alt: int) -> int:
        invalid = (
            typ & 0x1C == 0
            or typ & 0xFFFFFFE3 != 0
            or (typ != 0x10 and serial > 2)
            or serial == 0
            or (typ == 0x10 and serial != 1)
            or (alt != 1 and alt & 1 != 0)
            or (alt != 2 and alt & 2 != 0)
        )
        if invalid or typ != 4:
            return FS_PARAM_ERROR
        return ord("Z")

    # ----------------------------------------------------------- CMPT
    @staticmethod
    def _words(raw: bytes) -> list[int]:
        w = [0] * 16
        for i, chunk in enumerate([raw[j:j + 4] for j in range(0, min(len(raw), 64), 4)]):
            w[i] = int.from_bytes(chunk.ljust(4, b"\x00"), "little")
        return w

    @staticmethod
    def _done_err(done: int, err: int) -> bytes:
        return struct.pack("<Ii", done & 0xFFFFFFFF, err)

    def _cmpt_read_steps(self, h: int, w: list[int], done: int):
        size = w[4]
        data = b""
        for bit in (CMPT_GETSIZE, CMPT_SEEK, CMPT_READ):
            if not (w[0] & bit):
                continue
            if bit == CMPT_GETSIZE:
                ret, size = self._file_size(h)
            elif bit == CMPT_SEEK:
                ret = self._seek(h, struct.unpack("<i", struct.pack("<I", w[5]))[0], w[6])
            else:
                ret, data = self._read(h, w[8])
            if ret < 0:
                self._close(h)
                return False, done, ret, size, b""
            done |= bit
        return True, done, 0, size, data

    def _cmpt_read(self, raw_path: bytes, raw_req: bytes, *, ex: bool = False) -> list[bytes]:
        w = self._words(raw_req)
        size, data, done, err = w[4], b"", 0, FS_GENERAL_FAILURE
        h_out = -1
        if ex:
            if w[0] & CMPT_OPEN:
                h = self._open(raw_path, w[3])
                done = CMPT_OPEN
            else:
                h = w[10] if w[10] < 0x80000000 else w[10] - 0x100000000
            err = FS_ERROR_RESERVED
            if h < 0:
                done = 0
                err = h if (w[0] & CMPT_OPEN) else FS_ERROR_RESERVED
            else:
                ok, done, err, size, data = self._cmpt_read_steps(h, w, done)
                if ok and (w[0] & CMPT_CLOSE):
                    ret = self._close(h)
                    if ret < 0:
                        ok = False
                        err = ret
                    else:
                        done |= CMPT_CLOSE
                h_out = h if ok else -1
            return [
                self._done_err(done, err),
                u32p(size),
                u32p(len(data)),
                data,
                i32p(h_out),
            ]
        if not (w[0] & CMPT_OPEN):
            return [self._done_err(0, FS_GENERAL_FAILURE), u32p(w[4]), u32p(0), b""]
        h = self._open(raw_path, w[3])
        if h < 0:
            return [self._done_err(0, h), u32p(w[4]), u32p(0), b""]
        ok, done, err, size, data = self._cmpt_read_steps(h, w, CMPT_OPEN)
        if ok:
            ret = self._close(h)
            if not (w[0] & CMPT_CLOSE):
                pass
            elif ret < 0:
                err = ret
            else:
                done |= CMPT_CLOSE
        n = len(data)
        return [self._done_err(done, err), u32p(size), u32p(n), data]

    def _cmpt_read_ex(self, raw_path: bytes, raw_req: bytes) -> list[bytes]:
        return self._cmpt_read(raw_path, raw_req, ex=True)

    def _cmpt_write(self, raw_path: bytes, raw_req: bytes, payload: bytes) -> list[bytes]:
        w = self._words(raw_req)
        h_signed = w[8] if w[8] < 0x80000000 else w[8] - 0x100000000
        written = 0
        done = 0
        if h_signed < 0:
            if not (w[0] & CMPT_OPEN):
                return [self._done_err(0, FS_PARAM_ERROR), i32p(-1), i32p(0)]
            h = self._open(raw_path, w[3])
            if h < 0:
                return [self._done_err(0, h), i32p(-1), i32p(0)]
            done = CMPT_OPEN
        else:
            h = h_signed
        if w[0] & CMPT_SEEK:
            ret = self._seek(h, struct.unpack("<i", struct.pack("<I", w[4]))[0], w[5])
            if ret < 0:
                self._close(h)
                return [self._done_err(done, ret), i32p(h), i32p(0)]
            done |= CMPT_SEEK
        if w[0] & CMPT_WRITE:
            ret, written = self._write(h, payload[:w[7]])
            if ret < 0:
                self._close(h)
                return [self._done_err(done, ret), i32p(h), i32p(written)]
            done |= CMPT_WRITE
        if w[0] & CMPT_CLOSE:
            ret = self._close(h)
            if ret < 0:
                return [self._done_err(done, ret), i32p(h), i32p(written)]
            done |= CMPT_CLOSE
        return [self._done_err(done, 0), i32p(h), i32p(written)]


class _FsCode(Exception):
    def __init__(self, code: int):
        super().__init__(code)
        self.code = code


class _Missing(Exception):
    pass


class _Args:
    def __init__(self, args: list[bytes]):
        self.args = args

    def raw(self, i: int, default=None) -> bytes:
        if i >= len(self.args):
            if default is not None:
                return default
            raise _Missing()
        return self.args[i]

    def u32(self, i: int) -> int:
        b = self.raw(i)
        return int.from_bytes(b[:4].ljust(4, b"\x00"), "little")

    def s32(self, i: int) -> int:
        return struct.unpack("<i", struct.pack("<I", self.u32(i)))[0]

    def u8(self, i: int) -> int:
        b = self.raw(i)
        return b[0] if b else 0


class FsChannel:
    """Fragmented FS request/reply handler over raw packets."""

    def __init__(self, server: FsServer, log=None):
        self.server = server
        self.partial: dict[int, bytearray] = {}
        self._partial_ts: dict[int, float] = {}
        self.log = log or (lambda msg: None)

    def _drop_partial(self, slot: int) -> None:
        self.partial.pop(slot, None)
        self._partial_ts.pop(slot, None)

    def _expire_partials(self, now: float) -> None:
        cutoff = now - FS_PARTIAL_TTL
        for slot in [s for s, ts in self._partial_ts.items() if ts < cutoff]:
            self._drop_partial(slot)

    def handle_packet(self, pkt: bytes) -> list[bytes]:
        h = parse_header(pkt)
        if h is None:
            self.log(f"fs: short packet ({len(pkt)} bytes)")
            return []
        now = time.monotonic()
        self._expire_partials(now)
        end = min(max(h.len, CCCI_HDR_LEN), len(pkt)) if h.len >= CCCI_HDR_LEN else len(pkt)
        body = pkt[CCCI_HDR_LEN:end]
        if h.slot not in self.partial:
            if len(self.partial) >= FS_PARTIAL_MAX_SLOTS:
                self.log(f"fs: too many pending fragment slots ({len(self.partial)})")
                return []
            if len(body) > FS_PARTIAL_MAX_BYTES:
                self.log("fs: initial fragment exceeds reassembly limit")
                return []
            self.partial[h.slot] = bytearray(body)
            self._partial_ts[h.slot] = now
        else:
            if len(body) < 4:
                self.log("fs: continuation fragment missing op id")
                self._drop_partial(h.slot)
                return []
            add = body[4:]
            if len(self.partial[h.slot]) + len(add) > FS_PARTIAL_MAX_BYTES:
                self.log(f"fs: fragment reassembly limit exceeded for slot {h.slot}")
                self._drop_partial(h.slot)
                return []
            self.partial[h.slot].extend(add)
            self._partial_ts[h.slot] = now
        if h.data0 & FS_MORE:
            return []
        req = bytes(self.partial.pop(h.slot))
        self._partial_ts.pop(h.slot, None)
        try:
            op, args = parse_params(req, strict=True)
        except CcciError as e:
            self.log(f"fs: malformed request rejected: {e}")
            return []
        params = self.server.handle(op, args)
        return self.make_reply(op | FS_RESP, params, h.slot)

    def make_reply(self, op: int, params: list[bytes], slot: int) -> list[bytes]:
        stream = build_params(op, params)
        opb, rest = stream[:4], stream[4:]
        chunks = [rest[i:i + FS_FRAG_DATA] for i in range(0, len(rest), FS_FRAG_DATA)] or [b""]
        last = len(chunks) - 1
        packets = []
        for i, chunk in enumerate(chunks):
            data0 = FS_MORE if i < last else 0
            body = opb + chunk
            h = CcciHeader(data0=data0, len=CCCI_HDR_LEN + len(body), channel=0, seq=0, slot=slot)
            packets.append(h.pack() + body)
        return packets

    @staticmethod
    def reassemble(packets: list[bytes]) -> tuple[int, list[bytes]]:
        """Test/mock helper: decode a fragmented FS reply stream."""
        stream = bytearray()
        slot = None
        for i, pkt in enumerate(packets):
            h = parse_header(pkt)
            if h is None:
                raise CcciError("short FS reply")
            if slot is None:
                slot = h.slot
            elif slot != h.slot:
                raise CcciError("slot changed in reply stream")
            body = pkt[CCCI_HDR_LEN:min(max(h.len, CCCI_HDR_LEN), len(pkt))]
            if i == 0:
                stream += body
            else:
                stream += body[4:]
            if i < len(packets) - 1 and not (h.data0 & FS_MORE):
                raise CcciError("missing FS_MORE between fragments")
        return parse_params(bytes(stream), strict=True)


# ---------------------------------------------------------------------------
# RPC server
# ---------------------------------------------------------------------------

RPC_GET_GPIO_NUM = 0x4002
RPC_GET_EINT_ATTR = 0x4005
RPC_GPIO_ADC = 0x4009
RPC_LHIF_MAPPING = 0x400D
RPC_DTSI_QUERY = 0x400E
RPC_QUERY_AP_SYS_PROPERTY = 0x400F
RPC_SAR_TABLE_IDX_QUERY = 0x4010
RPC_AMMS_DRDI = 0x4014
RPC_MDCAP_AAC = 0x4015
RPC_QUERY_0X4016 = 0x4016
RPC_UNSET = 0x0F0F0F0F
DRDI_SMEM_SIZE = 0x10000

# Provisional MT6878 gpio/EINT tables (from the MT6878 Plinius reference;
# oulu DT overlay values must be confirmed read-only in T2 before relying on
# them for SIM hot-plug). Marked [I] in the report.
GPIO_NUMS = {
    "GPIO_SIM1_HOT_PLUG": 46,
    "GPIO_SIM2_HOT_PLUG": 47,
    "GPIO_SIM1_SCLK": 83,
    "GPIO_SIM1_SRST": 84,
    "GPIO_SIM1_SIO": 85,
    "GPIO_SIM2_SCLK": 86,
    "GPIO_SIM2_SRST": 87,
    "GPIO_SIM2_SIO": 88,
    "GPIO_FDD_BAND_SUPPORT_DETECT_1ST_PIN": 114,
    "GPIO_FDD_BAND_SUPPORT_DETECT_2ND_PIN": 9,
}
EINTS = {
    "MD1_SIM1_HOT_PLUG_EINT": [0, 10, 0, 0, 0, 0, 1],
    "MD1_SIM2_HOT_PLUG_EINT": [1, 10, 0, 0, 0, 0, 2],
}
GPIO_ADC_NAMES = {
    "GPIO_FDD_Band_Support_Detection_1": (114, 114),
    "GPIO_FDD_Band_Support_Detection_2": (9, 9),
}
DEFAULT_AP_PROPS = {
    "ro.product.device": "oulu",
    "ro.carrier": "unknown",
    "ro.vendor.mtk_mipc_support": "1",
    "ro.vendor.md.state.path1": "/sys/kernel/ccci/boot",
    "ro.vendor.md.state.path2": "/sys/kernel/ccci/boot",
    "ro.vendor.md.state.ready": "md1:4",
    "ro.vendor.mtk_thin_md_telephony_support_mode": "0",
}


def find_md_subimage(data: bytes, name: bytes) -> tuple[int, int] | None:
    """Walk MTK part_hdr container: header magic 0x58881688, hdr 0x200."""
    off = 0
    n = len(data)
    while off + 0x200 <= n:
        magic, size = struct.unpack_from("<II", data, off)
        if magic != 0x58881688:
            return None
        raw_name = data[off + 8:off + 40]
        end = raw_name.find(0)
        if end >= 0:
            raw_name = raw_name[:end]
        if raw_name == name:
            if off + 0x200 + size > n:
                return None
            return off + 0x200, size
        off = (off + 0x200 + size + 15) & ~15
    return None


def _find_md_subimage_fh(fh) -> tuple[int, int] | None:
    """Streaming container walk (bounded memory; regular file only)."""
    fh.seek(0, os.SEEK_END)
    total = fh.tell()
    off = 0
    while off + 0x200 <= total:
        fh.seek(off)
        hdr = fh.read(0x200)
        if len(hdr) < 0x200:
            return None
        magic, size = struct.unpack_from("<II", hdr, 0)
        if magic != 0x58881688:
            return None
        raw_name = hdr[8:40].split(b"\x00", 1)[0]
        if raw_name == b"md1drdi":
            if off + 0x200 + size > total:
                return None
            return off + 0x200, size
        off = (off + 0x200 + size + 15) & ~15
    return None


class DrdiSource:
    """Read-only source of md1drdi slices from a staged regular image file."""

    DRDI_INIT = 1
    DRDI_COPY = 2
    DRDI_VERSION = 3
    DRDI_SET_MAX = 16
    DRDI_LEN_MAX = 0x10000

    def __init__(self, image_path: str | None = None, *, image_bytes: bytes | None = None,
                 out=None):
        self.path = image_path
        self._bytes = image_bytes
        self._fh = None
        self.img_off = None
        self.img_size = 0
        self.nsets = 0
        self.copied = False
        if image_path is not None and image_bytes is None:
            if _is_block(image_path):
                raise ValueError("DRDI source must be a staged regular image, not a block device")
            st = os.stat(image_path)
            if not stat.S_ISREG(st.st_mode):
                raise ValueError("DRDI source must be a regular file")
            self._fh = open(image_path, "rb")
            found = _find_md_subimage_fh(self._fh)
            if found is not None:
                self.img_off, self.img_size = found
        elif image_bytes is not None:
            found = find_md_subimage(image_bytes, b"md1drdi")
            if found is not None:
                self.img_off, self.img_size = found
        self.out = out if out is not None else bytearray(DRDI_SMEM_SIZE)

    def close(self) -> None:
        if self._fh is not None:
            self._fh.close()
            self._fh = None

    def _read(self, off: int, length: int) -> bytes:
        if self.img_off is None or off < 0 or length < 0 or off + length > self.img_size:
            raise ValueError("DRDI source read out of range")
        if self._bytes is not None:
            start = self.img_off + off
            return self._bytes[start:start + length]
        assert self._fh is not None
        self._fh.seek(self.img_off + off)
        data = self._fh.read(length)
        if len(data) != length:
            raise ValueError("short DRDI read")
        return data

    def _write_at(self, dst: int, data: bytes) -> None:
        if dst < 0 or dst + len(data) > DRDI_SMEM_SIZE:
            raise ValueError("DRDI destination out of range")
        if hasattr(self.out, "write_at"):
            self.out.write_at(dst, data)
        else:
            self.out[dst:dst + len(data)] = data

    def read_out(self, off: int, length: int) -> bytes:
        return bytes(self.out[off:off + length])

    def handle(self, req: bytes) -> tuple[int, bytes]:
        out = bytearray(8)
        if len(req) != 0xBC:
            return -1, bytes(out)
        cmd, seq = req[0], req[1]
        out[1] = seq
        if self.img_off is None:
            out[0] = 0xFF
            return -1, bytes(out)
        if cmd == self.DRDI_INIT:
            out[4] = self.DRDI_VERSION
            ver, n = req[4], req[5]
            if ver != self.DRDI_VERSION or n >= self.DRDI_SET_MAX:
                out[0] = 0xFF
                out[6] = 0xFF
                return -1, bytes(out)
            for i in range(n):
                start = u32_at(req, 8 + i * 8)
                size = u32_at(req, 12 + i * 8)
                if start is None or size is None or start + size > self.img_size:
                    out[0] = 0xFE
                    out[6] = 0xFF
                    return -1, bytes(out)
            self.nsets = n
            self.copied = False
            return 0, bytes(out)
        if cmd == self.DRDI_COPY:
            if self.copied:
                return 0, bytes(out)
            sets = []
            for i in range(self.nsets):
                o = 8 + i * 12
                src = u32_at(req, o)
                dst = u32_at(req, o + 4)
                ln = u32_at(req, o + 8)
                if src is None or dst is None or ln is None:
                    out[0] = 0xFF
                    return -1, bytes(out)
                sets.append((src, dst, ln))
            bad = any(
                ln != 0 and (ln > self.DRDI_LEN_MAX
                             or src + ln > self.img_size
                             or dst + ln > DRDI_SMEM_SIZE)
                for src, dst, ln in sets)
            if bad:
                out[0] = 0xFF
                return -1, bytes(out)
            try:
                for src, dst, ln in sets:
                    if ln:
                        self._write_at(dst, self._read(src, ln))
            except (OSError, ValueError):
                out[0] = 0xFF
                return -1, bytes(out)
            last = req[4] == 1
            self.copied = last
            out[4] = 0 if last else 0xFF
            return 0, bytes(out)
        if cmd == self.DRDI_VERSION:
            out[4] = self.DRDI_VERSION
            return 0, bytes(out)
        out[0] = 0xFF
        return -1, bytes(out)


class RpcServer:
    """RPC server, read-only and block-device free."""

    def __init__(self, drdi: DrdiSource | None = None, *, props: dict[str, str] | None = None,
                 log=None):
        self.drdi = drdi
        self.props = dict(DEFAULT_AP_PROPS)
        if props:
            self.props.update(props)
        self.log = log or (lambda msg: None)

    def handle(self, op: int, args: list[bytes]) -> list[bytes]:
        if op == RPC_GET_GPIO_NUM:
            if len(args) < 1:
                return [i32p(FS_PARAM_ERROR)]
            name = _cstr(args[0])
            num = GPIO_NUMS.get(name)
            if num is None:
                return [i32p(-5), i32p(-5)]
            return [i32p(0), i32p(num)]
        if op == RPC_GET_EINT_ATTR:
            if len(args) < 3:
                return [i32p(FS_PARAM_ERROR)]
            name = _cstr(args[0]).replace("-", "_")
            attr = u32_at(args[2], 0)
            vals = EINTS.get(name)
            if attr is None or vals is None or attr >= len(vals):
                return [i32p(-11), i32p(-11)]
            return [i32p(0), i32p(vals[attr])]
        if op == RPC_GPIO_ADC:
            return self._gpio_adc(args)
        if op == RPC_LHIF_MAPPING:
            if len(args) >= 1 and len(args[0]) >= 8:
                return [i32p(0), i32p(0)]
            return [i32p(-1)]
        if op == RPC_DTSI_QUERY:
            if len(args) < 1:
                return [i32p(FS_PARAM_ERROR)]
            out = b"".join(u32p(RPC_UNSET) for _ in range(17))
            return [i32p(0), out]
        if op == RPC_QUERY_AP_SYS_PROPERTY:
            if len(args) < 1:
                return [i32p(FS_PARAM_ERROR)]
            key = _cstr(args[0])
            val = self.props.get(key, "")
            return [i32p(len(val)), val.encode("utf-8") + b"\x00"]
        if op == RPC_SAR_TABLE_IDX_QUERY:
            return [i32p(0), i32p(0)]
        if op == RPC_AMMS_DRDI:
            if len(args) < 1 or len(args[0]) != 0xBC:
                return [i32p(-1), b"\x00" * 8]
            if self.drdi is None:
                return [i32p(-1), b"\x00" * 8]
            ret, out = self.drdi.handle(args[0])
            return [i32p(ret), out]
        if op == RPC_MDCAP_AAC:
            # Stock ccci_rpcd opens /dev/block/by-name/para and writes 24 B at
            # 0x28000. This server never opens block devices: fail closed.
            self.log("rpc: 0x4015 mdcap refused (block-device write disabled)")
            return [i32p(-1), i32p(FS_ERROR_RESERVED)]
        if op == RPC_QUERY_0X4016:
            return [i32p(0), i32p(0)]
        self.log(f"rpc: unhandled op 0x{op:x} args={len(args)}")
        return [i32p(-1)]

    GPIO_ADC_NAME_LEN = 34
    GPIO_ADC_BLOCK_LEN = 38

    def _gpio_adc(self, args: list[bytes]) -> list[bytes]:
        if not args:
            return [i32p(-1), i32p(-1)]
        req = args[0]
        expected = 4 + 10 * self.GPIO_ADC_BLOCK_LEN + 33 + 8
        if len(req) != expected:
            self.log(f"rpc: unexpected GPIO_ADC request size {len(req)}")
            return [i32p(-1), i32p(-1)]
        mask, valid = struct.unpack_from("<HH", req, 0)
        nums = [RPC_UNSET] * 10
        vals = [RPC_UNSET] * 10
        for i in range(10):
            if not (valid & (1 << i)):
                continue
            off = 4 + i * self.GPIO_ADC_BLOCK_LEN
            name = _cstr(req[off:off + self.GPIO_ADC_NAME_LEN])
            if name not in GPIO_ADC_NAMES:
                continue
            ap, md = GPIO_ADC_NAMES[name]
            if mask & 0x1:
                nums[i] = md
            if mask & 0x2:
                # No AP GPIO read on offline/no-hardware path: report 0.
                vals[i] = 0
        out = b"".join(u32p(v) for v in nums + vals + [RPC_UNSET, RPC_UNSET])
        return [u32p(0), out]


class RpcChannel:
    """Single-packet RPC request/reply over /dev/ccci_rpc."""

    def __init__(self, server: RpcServer, log=None):
        self.server = server
        self.log = log or (lambda msg: None)

    def handle_packet(self, pkt: bytes) -> bytes | None:
        h = parse_header(pkt)
        if h is None:
            self.log(f"rpc: short packet ({len(pkt)} bytes)")
            return None
        end = min(max(h.len, CCCI_HDR_LEN), len(pkt)) if h.len >= CCCI_HDR_LEN else len(pkt)
        try:
            op, args = parse_params(pkt[CCCI_HDR_LEN:end], strict=True)
        except CcciError as e:
            self.log(f"rpc: malformed request rejected: {e}")
            return None
        params = self.server.handle(op, args)
        body = build_params(op | FS_RESP, params)
        rh = CcciHeader(data0=h.data0, len=CCCI_HDR_LEN + len(body),
                        channel=0, seq=0, slot=h.slot)
        return rh.pack() + body
