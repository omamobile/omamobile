# SPDX-License-Identifier: MIT
"""The Edge TPU from the host: compile a model, run a compiled graph.

Google's runtime is bionic and lives in the TPU's chroot
(/var/lib/omamobile-tpu/chroot, set up by tools/tpu-provision). Two of our
programs do the work there (omamobile-tpu-exec runs them in the stack's
namespaces, as the package's system user omamobile-tpu):

- /vendor/bin/tpu-compile MODEL OUT (bionic/tpu-compile.c): Google's compiler
  (libedgetpu_tflite_compiler.so, CPU only) turns a quantized TFLite model
  into a graph for the TPU, or fails when the TPU can't run all of it;
- /vendor/bin/tpu-server GRAPH (bionic/tpu-server.c): registers the graph
  with Google's runtime (libedgetpu_util) and answers requests on fd 3 and 4,
  little-endian:
    hello   "TPUS" u32 version(1) u32 input_bytes u32 n_outputs
            u32 output_bytes[n_outputs]
    request "TREQ" u64 seq u32 length, then the input bytes
    reply   "TRSP" u64 seq i32 status u32 device_us, then (status 0) every
            output tensor in order

The kernel powers the TPU up for a request and down when the server has been
idle for a second (TPU_IDLE_MS). Any number of servers can run at once; the
driver shares the TPU between them.
"""
import hashlib
import os
from pathlib import Path
import select
import signal
import stat
import struct
import subprocess
import sys
import time

import numpy as np

HELLO = struct.Struct("<4sIII")
REQUEST = struct.Struct("<4sQI")
REPLY = struct.Struct("<4sQiI")

ROOT = os.environ.get("OMAMOBILE_TPU_ROOT", "/var/lib/omamobile-tpu/chroot")
LIB = os.environ.get("OMAMOBILE_TPU_LIB", "/usr/lib/omamobile-tpu")
RUN = os.environ.get("OMAMOBILE_TPU_RUN", "/run/omamobile-tpu")
SERVER = "/vendor/bin/tpu-server"
COMPILER = "/vendor/bin/tpu-compile"
PRELOAD = "/system/lib64/liblogstderr.so"
# Inside the chroot: where root puts models and graphs for the vendor programs
# (root's, read-only to them), and the one folder the compiler writes (its
# user's; root takes the output from it by descriptor, never by path).
CACHE = "/data/omamobile-tpu/cache"
OWN = "/data/omamobile-tpu"
WORK = OWN + "/work"
# The runtime's per-request power state; the firmware sets the TPU clock from
# it (measured on gs201). Without one the TPU runs at its lowest clock.
POWER_STATES = {"min": 3, "low": 5, "medium": 6, "max": 7}
DEFAULT_POWER = "max"


class TpuError(RuntimeError):
    pass


GraphServerError = TpuError


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def check_ready(root=ROOT):
    """Raise TpuError unless the stack is up with a provisioned chroot."""
    if os.geteuid() != 0:
        raise TpuError("the TPU runtime runs in its chroot: run as root")
    if not os.path.exists(f"{root}/vendor/lib64/libedgetpu_util.so"):
        raise TpuError(f"no TPU runtime at {root} (tools/tpu-provision sets it up)")
    if not os.path.exists("/dev/janeiro") or not os.path.exists(f"{RUN}/ns.pid"):
        raise TpuError("the TPU stack is not running (systemctl start omamobile-tpu-stack)")


def own_dir(root, inside):
    """Open INSIDE (a folder in the chroot) for root's writes; return its descriptor.

    Every component from the chroot down is opened without following a
    symlink, made if it is missing, and must belong to us (root) and be
    writable by no one else: the vendor programs run as another user, and a
    link or a folder of theirs would turn root's writes into theirs."""
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in [p for p in inside.split("/") if p]:
            try:
                os.mkdir(part, 0o755, dir_fd=fd)
            except FileExistsError:
                pass
            try:
                sub = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            except OSError as error:
                raise TpuError(f"{root}{inside}: {part} is not a folder of root's "
                               f"(a link?), refusing: {error.strerror}") from None
            os.close(fd)
            fd = sub
            st = os.fstat(fd)
            if st.st_uid != os.geteuid() or st.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
                raise TpuError(f"{root}{inside}: {part} is not root's alone, refusing")
        return fd
    except BaseException:
        os.close(fd)
        raise


def write_file(dir_fd, name, source):
    """Write NAME in the folder DIR_FD from SOURCE (bytes or a readable descriptor).

    A new file is made beside it (never one that exists, never through a link),
    synced, and renamed over NAME, so a crash cannot leave it half written."""
    tmp = f".{name}.tmp{os.getpid()}"
    try:
        os.unlink(tmp, dir_fd=dir_fd)
    except FileNotFoundError:
        pass
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=dir_fd)
    try:
        with os.fdopen(fd, "wb") as out:
            if isinstance(source, (bytes, bytearray, memoryview)):
                out.write(source)
            else:
                while block := os.read(source, 1 << 20):
                    out.write(block)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
    except BaseException:
        try:
            os.unlink(tmp, dir_fd=dir_fd)
        except OSError:
            pass
        raise


def open_regular(path, dir_fd=None):
    """Open a regular file for reading without following a link at its name."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode):
        os.close(fd)
        raise TpuError(f"{path} is not a regular file")
    return fd


def resolve(path, base):
    """PATH with its links followed (as os.path.realpath), refusing any link in BASE.

    BASE is the chroot (a real path). Everything in it outside root's folders
    is the vendor user's, so a link there is theirs, and following it as root
    could lead anywhere on the host: a model named through one is refused."""
    parts = path.split("/") if path.startswith("/") else os.getcwd().split("/") + path.split("/")
    todo = [part for part in reversed(parts) if part]
    done, links = "", 0
    while todo:
        part = todo.pop()
        if part == ".":
            continue
        if part == "..":
            done = done.rsplit("/", 1)[0]
            continue
        candidate = f"{done}/{part}"
        try:
            st = os.lstat(candidate)
        except FileNotFoundError:
            done = candidate
            continue
        if not stat.S_ISLNK(st.st_mode):
            done = candidate
            continue
        if candidate.startswith(base + "/"):
            raise TpuError(f"{path}: {candidate} is a link in the TPU's chroot, refusing")
        links += 1
        if links > 40:
            raise TpuError(f"{path}: too many links")
        target = os.readlink(candidate)
        if target.startswith("/"):
            done = ""
        todo.extend(part for part in reversed(target.split("/")) if part)
    return done or "/"


def open_beneath(base, inside):
    """Open the regular file INSIDE (a path in the chroot BASE) for reading.

    Every component is opened from the chroot down without following a link,
    so a folder of the vendor user's swapped for a link after resolve() looked
    at it is refused, not followed."""
    parts = [part for part in inside.split("/") if part]
    fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parts[:-1]:
            try:
                sub = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            except OSError as error:
                raise TpuError(f"{base}{inside}: {part} is not a folder (a link?), "
                               f"refusing: {error.strerror}") from None
            os.close(fd)
            fd = sub
        try:
            return open_regular(parts[-1], dir_fd=fd)
        except OSError as error:
            raise TpuError(f"{base}{inside}: not a regular file (a link?), "
                           f"refusing: {error.strerror}") from None
    finally:
        os.close(fd)


def in_chroot(path, root=ROOT, suffix=None):
    """Return PATH as seen inside the chroot, copying it into the cache if needed.

    A file already in one of root's folders there (the cache, the self-test's)
    is used where it is; anything else is copied into the cache under its
    SHA-256, since a file elsewhere in the chroot is the vendor user's. A
    path through a link in the chroot is refused, and a file in the vendor
    user's folders is opened from the chroot down without following links."""
    base = os.path.realpath(root).rstrip("/")
    real = resolve(path, base)
    if real.startswith(base + "/"):
        inside = real[len(base):]
        if inside.startswith(OWN + "/") and not inside.startswith(WORK + "/"):
            os.close(own_dir(root, os.path.dirname(inside)))
            return inside
        fd = open_beneath(base, inside)
    else:
        fd = open_regular(real)
    try:
        digest = hashlib.sha256()
        while block := os.read(fd, 1 << 20):
            digest.update(block)
        name = digest.hexdigest() + (suffix or Path(real).suffix)
        cache = own_dir(root, CACHE)
        try:
            try:
                present = stat.S_ISREG(os.stat(name, dir_fd=cache, follow_symlinks=False).st_mode)
            except FileNotFoundError:
                present = False
            if not present:
                os.lseek(fd, 0, os.SEEK_SET)
                write_file(cache, name, fd)
        finally:
            os.close(cache)
    finally:
        os.close(fd)
    return f"{CACHE}/{name}"


def compiler_errors(text, limit=8):
    """The compiler's own diagnosis: its error lines and the unsupported ops."""
    keep, seen = [], set()
    lines = text.splitlines()
    for index, line in enumerate(lines):
        line = line.strip()
        if "error:" in line:
            if "unsupported ops" in line and index + 1 < len(lines):
                line += " " + lines[index + 1].strip()
            line = line if len(line) <= 300 else line[:300] + "..."
            if line not in seen:
                seen.add(line)
                keep.append("  " + line)
    return "\n".join(keep[:limit]) or "  (no diagnosis in the compiler's output)"


def compile_model(model, root=ROOT, log=None):
    """Compile a TFLite model for the TPU; return the graph's path on the host.

    The graph is cached in root's cache in the chroot, keyed by the model's
    SHA-256, so a model is compiled once."""
    inside = in_chroot(model, root, ".tflite")
    with open(f"{root}{inside}", "rb") as handle:
        name = hashlib.sha256(handle.read()).hexdigest() + ".dgc0"
    graph = Path(f"{root}{CACHE}/{name}")
    cache = own_dir(root, CACHE)
    try:
        try:
            st = os.stat(name, dir_fd=cache, follow_symlinks=False)
            if stat.S_ISREG(st.st_mode) and st.st_size:
                return str(graph)
        except FileNotFoundError:
            pass
        if log:
            log(f"compiling {model} for the TPU (CPU only)")
        env = {"PATH": "/usr/bin:/bin", "OMAMOBILE_TPU_ROOT": root, "OMAMOBILE_TPU_RUN": RUN,
               "TPU_TIMEOUT": "300"}
        # The compiler runs as the TPU user and writes into its work folder
        # (the stack makes it, theirs alone); root takes the graph from there
        # by descriptor and copies it into its own cache.
        out = f"{name[:-5]}.tmp{os.getpid()}.dgc0"
        result = subprocess.run(
            [sys.executable, "-I", f"{LIB}/omamobile-tpu-exec", "run", COMPILER, inside, f"{WORK}/{out}"],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False)
        work = os.open(f"{root}{WORK}", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            built = None
            try:
                built = open_regular(out, dir_fd=work)
            except (OSError, TpuError):
                pass
            try:
                if result.returncode or built is None or not os.fstat(built).st_size:
                    log_name = name[:-5] + ".compile.log"
                    write_file(cache, log_name, result.stdout.encode())
                    raise TpuError("Google's compiler refused the model (it takes a quantized "
                                   "TFLite model the TPU can run whole):\n"
                                   + compiler_errors(result.stdout)
                                   + f"\n(full log: {root}{CACHE}/{log_name})")
                write_file(cache, name, built)
            finally:
                if built is not None:
                    os.close(built)
                try:
                    os.unlink(out, dir_fd=work)
                except OSError:
                    pass
        finally:
            os.close(work)
    finally:
        os.close(cache)
    return str(graph)


def _read_exact(fd, size, deadline):
    chunks = []
    while size:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("the native server's reply timed out")
        ready, _, _ = select.select([fd], [], [], remaining)
        if not ready:
            continue
        chunk = os.read(fd, min(size, 1 << 20))
        if not chunk:
            raise EOFError("the native server closed its reply pipe")
        chunks.append(chunk)
        size -= len(chunk)
    return b"".join(chunks)


class GraphServer:
    """One native server process for one compiled graph (a path in the chroot)."""

    def __init__(self, graph, root=ROOT, server=SERVER, preload=PRELOAD,
                 log=os.devnull, start_timeout_s=60.0, extra_env=None,
                 power=DEFAULT_POWER):
        if power not in POWER_STATES:
            raise TpuError(f"unknown power state {power!r}; one of {', '.join(POWER_STATES)}")
        self.graph = graph
        self.power = power
        self.root = root
        self.server = server
        self.preload = preload
        self.log = log
        self.start_timeout_s = start_timeout_s
        self.extra_env = dict(extra_env or {})
        self._proc = self._req = self._rsp = None
        self.input_bytes = None
        self.output_bytes = ()
        self._sequence = 0

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.close()

    def _env(self):
        env = {"TPU_POWER_STATE": str(POWER_STATES[self.power])}
        env.update(self.extra_env)
        return env

    def start(self):
        req_r, req_w = os.pipe()
        rsp_r, rsp_w = os.pipe()
        # A fresh launcher joins the stack's namespace and does the chroot;
        # only the bionic server sees the chroot's environment (LD_PRELOAD
        # would break any glibc process).
        command = [sys.executable, "-I", f"{LIB}/omamobile-tpu-exec", "serve", "--log", self.log]
        for key, value in self._env().items():
            command += ["--env", f"{key}={value}"]
        command += ["--", self.server, self.graph]
        env = {"PATH": "/usr/bin:/bin", "OMAMOBILE_TPU_ROOT": self.root, "OMAMOBILE_TPU_RUN": RUN}
        if self.preload:
            env["PRELOAD"] = self.preload
        try:
            self._proc = subprocess.Popen(
                command, stdin=req_r, stdout=rsp_w, stderr=subprocess.DEVNULL,
                env=env, close_fds=True, start_new_session=True,
            )
        finally:
            os.close(req_r)
            os.close(rsp_w)
        self._req, self._rsp = req_w, rsp_r
        deadline = time.monotonic() + self.start_timeout_s
        try:
            magic, version, input_bytes, outputs = HELLO.unpack(
                _read_exact(self._rsp, HELLO.size, deadline))
            if magic != b"TPUS" or version != 1 or not 1 <= outputs <= 8:
                raise TpuError("the native server sent a bad hello")
            sizes = np.frombuffer(_read_exact(self._rsp, 4 * outputs, deadline), "<u4")
        except (TimeoutError, EOFError, OSError) as error:
            self.close()
            raise TpuError(f"the native server did not start: {error}") from error
        except TpuError:
            self.close()
            raise
        self.input_bytes = input_bytes
        self.output_bytes = tuple(int(size) for size in sizes)

    def run(self, data, timeout_s=10.0):
        """Run one input; return ([output byte arrays], device microseconds)."""
        if len(data) != self.input_bytes:
            raise TpuError(
                f"the input is {len(data)} bytes, the graph takes {self.input_bytes}")
        self._sequence += 1
        deadline = time.monotonic() + timeout_s
        try:
            os.write(self._req, REQUEST.pack(b"TREQ", self._sequence, len(data)))
            view = memoryview(data)
            while view:
                view = view[os.write(self._req, view):]
            magic, echoed, status, us = REPLY.unpack(
                _read_exact(self._rsp, REPLY.size, deadline))
            if magic != b"TRSP" or echoed != self._sequence:
                raise TpuError("the native server's reply is out of step")
            if status != 0:
                raise TpuError(f"the TPU request failed with status {status}")
            payload = _read_exact(self._rsp, sum(self.output_bytes), deadline)
        except (TimeoutError, EOFError, OSError) as error:
            self.close()
            raise TpuError(f"the native server was lost: {error}") from error
        except TpuError:
            self.close()
            raise
        outputs, offset = [], 0
        for size in self.output_bytes:
            outputs.append(np.frombuffer(payload, np.uint8, size, offset))
            offset += size
        return outputs, us

    def close(self):
        for fd in (self._req, self._rsp):
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
        self._req = self._rsp = None
        proc, self._proc = self._proc, None
        if proc is not None and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
                proc.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait(timeout=5)
                except (OSError, subprocess.TimeoutExpired):
                    pass
