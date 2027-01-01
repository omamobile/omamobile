#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""npu-bench.py - offline-validated test matrix, preflight, NPU-vs-CPU output
comparison and perf/power measurement for the oulu (MT6878) NPU.

Subcommands:
  list                         print the model/test matrix (JSON)
  preflight                    read-only host/kernel/NPU readiness (JSON)
  compare                      run cpu-cmd and npu-cmd for one model, compare
                               outputs, time repeats, read APU PM/thermal data
  selftest                     offline simulation of compare (no NPU needed)

compare runs commands with placeholders {model} {input} {output} {repeat}.
Only standard library Python is used. No phone/USB access, no vendor code.
"""
import argparse
import json
import math
import os
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.realpath(__file__))
MATRIX = os.path.join(HERE, "model-matrix.json")
DEFAULT_MODEL_DIR = os.path.expanduser("~/android/reference/oulu-npu-models")


def emit(obj):
    json.dump(obj, sys.stdout, indent=2)
    sys.stdout.write("\n")


def cmd_list(_a):
    with open(MATRIX) as f:
        m = json.load(f)
    emit({"ok": True, "matrix": m})


def read_first(paths):
    for p in paths:
        try:
            with open(p) as f:
                return f.read().strip()
        except OSError:
            continue
    return None


def runtime_pm(sysroot="/sys"):
    out = {}
    candidates = []
    bus = os.path.join(sysroot, "bus", "platform", "devices")
    if os.path.isdir(bus):
        try:
            names = sorted(os.listdir(bus))
        except OSError:
            names = []
        for name in names:
            p = os.path.join(bus, name, "power", "runtime_active_time")
            if os.path.isfile(p):
                candidates.append((name, p))
    if not candidates:
        base = os.path.join(sysroot, "devices", "platform")
        for dirpath, _dirs, files in os.walk(base):
            if os.path.basename(dirpath) != "power" or \
                    "runtime_active_time" not in files:
                continue
            dev = os.path.basename(os.path.dirname(dirpath))
            candidates.append((dev, os.path.join(dirpath,
                                                  "runtime_active_time")))
    for name, p in sorted(candidates):
        low = name.lower()
        if "apu-top" in low or "apu_top" in low:
            key = "apu_top_3"
        elif "apusys-rv" in low or "apusys_rv" in low:
            key = "apusys_rv"
        else:
            continue
        if key in out:
            continue
        try:
            with open(p) as f:
                out[key] = {"path": p, "active_ms": int(f.read().strip())}
        except (OSError, ValueError):
            continue
    return out


def apu_thermal_mc():
    import glob
    for t in glob.glob("/sys/class/thermal/thermal_zone*/type"):
        try:
            if open(t).read().strip() != "apu":
                continue
            temp = t[:-len("type")] + "temp"
            return int(open(temp).read().strip())
        except OSError:
            continue
    return None


def cmd_preflight(_a):
    compat = read_first(["/proc/device-tree/compatible"])
    is_oulu = bool(compat and ("motorola,oulu" in compat or
                               "mediatek,MT6878" in compat or
                               "mediatek,mt6878" in compat))
    devs = {}
    for n in ("apusys", "apuext", "mdlactl", "dma_heap/system"):
        p = "/dev/" + n
        try:
            st = os.stat(p)
            import stat
            devs[n] = {"exists": True, "char": stat.S_ISCHR(st.st_mode),
                       "mode": oct(st.st_mode & 0o777)}
        except OSError as e:
            devs[n] = {"exists": False, "errno": e.errno}
    root = os.environ.get("OMAMOBILE_NPU_ROOT",
                          "/var/lib/omamobile-npu/chroot")
    tree = os.path.isfile(os.path.join(root, "apex/com.android.runtime/bin/linker64"))
    kmsg_ok = os.access("/dev/kmsg", os.R_OK)
    result = {
        "ok": is_oulu and devs["apusys"].get("exists", False),
        "offline_preflight": True,
        "compatible": compat,
        "is_oulu": is_oulu,
        "devices": devs,
        "runtime_tree_present": tree,
        "runtime_pm": runtime_pm(),
        "apu_thermal_mc": apu_thermal_mc(),
        "kmsg_readable": kmsg_ok,
    }
    emit(result)


def p95_ms(times):
    """Nearest-rank 95th percentile (ceil(0.95*N)-th sample)."""
    if not times:
        return None
    ordered = sorted(times)
    idx = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return ordered[idx]


def format_command(template, **values):
    """Substitute placeholders with shell-quoted values (paths may have spaces)."""
    quoted = {k: shlex.quote(str(v)) for k, v in values.items()}
    return template.format(**quoted)


def time_command(cmd, repeat, timeout, warmup=10):
    times = []
    rc = 0
    error = None
    warmup = max(0, warmup)
    warmup_done = 0
    for _ in range(warmup):
        try:
            p = subprocess.run(cmd, shell=True, timeout=timeout,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except subprocess.TimeoutExpired:
            rc = 124
            error = "warmup timeout after %ss" % timeout
            break
        except OSError as e:
            rc = 1
            error = "warmup failed: %s" % e
            break
        if p.returncode != 0:
            rc = p.returncode
            error = "warmup failed rc=%d" % p.returncode
            break
        warmup_done += 1
    if error is None:
        for _ in range(repeat):
            t0 = time.perf_counter()
            try:
                p = subprocess.run(cmd, shell=True, timeout=timeout,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            except subprocess.TimeoutExpired:
                rc = 124
                error = "timeout after %ss" % timeout
                break
            except OSError as e:
                rc = 1
                error = str(e)
                break
            dt = (time.perf_counter() - t0) * 1000.0
            times.append(dt)
            if p.returncode != 0:
                rc = p.returncode
                break
    out = {"cmd": cmd, "repeat": repeat, "warmup": warmup,
           "warmup_done": warmup_done, "returncode": rc,
           "times_ms": times,
           "mean_ms": round(statistics.mean(times), 3) if times else None,
           "median_ms": round(statistics.median(times), 3) if times else None,
           "min_ms": round(min(times), 3) if times else None,
           "max_ms": round(max(times), 3) if times else None,
           "p95_ms": round(p95_ms(times), 3) if times else None}
    if error:
        out["error"] = error
    return out


def compare_raw_bytes(a_path, b_path, dtype, max_print=5):
    try:
        with open(a_path, "rb") as fa:
            a = fa.read()
        with open(b_path, "rb") as fb:
            b = fb.read()
    except OSError as e:
        return {"equal_bytes": False, "error": "cannot read output: %s" % e}
    out = {"cpu_bytes": len(a), "npu_bytes": len(b),
           "equal_bytes": a == b}
    if len(a) != len(b):
        out["error"] = "output size mismatch"
        return out
    if dtype in ("uint8", "int8"):
        vals_a = list(a) if dtype == "uint8" else [x - 256 if x > 127 else x for x in a]
        vals_b = list(b) if dtype == "uint8" else [x - 256 if x > 127 else x for x in b]
        diffs = [abs(x - y) for x, y in zip(vals_a, vals_b)]
        out["max_abs_diff"] = max(diffs) if diffs else 0
        out["mismatched_elements"] = sum(1 for d in diffs if d)
        out["top1_cpu"] = max(range(len(vals_a)), key=vals_a.__getitem__) if vals_a else None
        out["top1_npu"] = max(range(len(vals_b)), key=vals_b.__getitem__) if vals_b else None
        out["top1_match"] = out["top1_cpu"] == out["top1_npu"]
    elif dtype == "float32":
        import struct
        if len(a) % 4 or len(b) % 4:
            out["error"] = "float32 output size not a multiple of 4"
            return out
        fa = struct.unpack("<%df" % (len(a) // 4), a)
        fb = struct.unpack("<%df" % (len(b) // 4), b)
        diffs = [abs(x - y) for x, y in zip(fa, fb)]
        out["max_abs_diff"] = max(diffs) if diffs else 0.0
        out["mean_abs_diff"] = (sum(diffs) / len(diffs)) if diffs else 0.0
        out["top1_match"] = (max(range(len(fa)), key=fa.__getitem__) ==
                             max(range(len(fb)), key=fb.__getitem__)) if fa else False
    else:
        out["note"] = "unknown dtype; byte comparison only"
    return out


def default_max_diff(dtype):
    return 0.01 if dtype == "float32" else 1.0


def comparison_ok(comparison, dtype, max_diff):
    if comparison.get("error"):
        return False
    if comparison.get("equal_bytes"):
        return True
    if "max_abs_diff" not in comparison:
        return False
    if comparison["max_abs_diff"] > max_diff:
        return False
    if dtype in ("uint8", "int8"):
        return bool(comparison.get("top1_match", True))
    return True


def cmd_compare(a):
    model = os.path.expanduser(a.model)
    inp = os.path.expanduser(a.input)
    if not os.path.isfile(model) or not os.path.isfile(inp):
        emit({"ok": False, "error": "model/input not found",
              "model": model, "input": inp})
        return 1
    max_diff = a.max_diff if a.max_diff is not None else default_max_diff(a.dtype)
    if max_diff < 0:
        emit({"ok": False, "error": "--max-diff must be non-negative"})
        return 2
    if a.repeat < 1 or a.warmup < 0:
        emit({"ok": False, "error": "--repeat must be >= 1 and --warmup >= 0"})
        return 2
    cpu_out = os.path.expanduser(a.cpu_out) if a.cpu_out else None
    npu_out = os.path.expanduser(a.npu_out) if a.npu_out else None
    tmp = None
    if not cpu_out or not npu_out:
        tmp = tempfile.mkdtemp(prefix="npu-bench-")
        cpu_out = cpu_out or os.path.join(tmp, "cpu.bin")
        npu_out = npu_out or os.path.join(tmp, "npu.bin")
    try:
        ctx = {"model": model, "input": inp, "repeat": a.repeat,
               "output": None}
        cpu_cmd = (format_command(a.cpu_cmd, **{**ctx, "output": cpu_out})
                   if a.cpu_cmd else None)
        npu_cmd = (format_command(a.npu_cmd, **{**ctx, "output": npu_out})
                   if a.npu_cmd else None)
        if a.dry_run:
            emit({"ok": True, "dry_run": True, "cpu_cmd": cpu_cmd,
                  "npu_cmd": npu_cmd, "cpu_output": cpu_out,
                  "npu_output": npu_out})
            return 0
        if not cpu_cmd or not npu_cmd:
            emit({"ok": False, "error": "--cpu-cmd and --npu-cmd are required "
                  "unless --dry-run"})
            return 2
        pm0, th0 = runtime_pm(), apu_thermal_mc()
        # correctness first (1 repeat), then timing (repeat)
        try:
            p_cpu = subprocess.run(cpu_cmd, shell=True, timeout=a.timeout,
                                   stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE)
            p_npu = subprocess.run(npu_cmd, shell=True, timeout=a.timeout,
                                   stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE)
        except subprocess.TimeoutExpired as e:
            emit({"ok": False, "error": "runner timeout after %ss" % a.timeout,
                  "cpu_cmd": cpu_cmd, "npu_cmd": npu_cmd, "command": str(e.cmd)})
            return 1
        except OSError as e:
            emit({"ok": False, "error": "runner failed to start: %s" % e,
                  "cpu_cmd": cpu_cmd, "npu_cmd": npu_cmd})
            return 1
        res = {"ok": False, "cpu_cmd": cpu_cmd, "npu_cmd": npu_cmd,
               "cpu_rc": p_cpu.returncode, "npu_rc": p_npu.returncode,
               "cpu_stderr": p_cpu.stderr.decode(errors="replace")[-500:],
               "npu_stderr": p_npu.stderr.decode(errors="replace")[-500:]}
        if p_cpu.returncode or p_npu.returncode:
            res["error"] = "runner failed"
            emit(res)
            return 1
        res["comparison"] = compare_raw_bytes(cpu_out, npu_out, a.dtype)
        res["max_diff"] = max_diff
        res["cpu_timing"] = time_command(cpu_cmd, a.repeat, a.timeout,
                                         a.warmup)
        res["npu_timing"] = time_command(npu_cmd, a.repeat, a.timeout,
                                         a.warmup)
        pm1, th1 = runtime_pm(), apu_thermal_mc()
        res["power"] = {"runtime_pm_before": pm0, "runtime_pm_after": pm1,
                        "thermal_before_mc": th0, "thermal_after_mc": th1}
        for k in ("apu_top_3", "apusys_rv"):
            if k in pm0 and k in pm1:
                res["power"][k + "_active_ms_delta"] = (
                    pm1[k]["active_ms"] - pm0[k]["active_ms"])
        ok = comparison_ok(res["comparison"], a.dtype, max_diff)
        timing_ok = all(
            t.get("returncode") == 0 and not t.get("error")
            for t in (res["cpu_timing"], res["npu_timing"]))
        res["ok"] = bool(ok and timing_ok)
        emit(res)
        return 0 if res["ok"] else 1
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


def cmd_selftest(_a):
    """Offline simulation of compare_raw_bytes on tiny uint8/int8/float32."""
    import struct
    d = tempfile.mkdtemp(prefix="npu-bench-selftest-")
    try:
        p = os.path.join(d, "a.bin")
        q = os.path.join(d, "b.bin")
        open(p, "wb").write(bytes([1, 2, 3, 4]))
        open(q, "wb").write(bytes([1, 2, 4, 4]))
        r = compare_raw_bytes(p, q, "uint8")
        assert r["max_abs_diff"] == 1 and r["equal_bytes"] is False, r
        open(q, "wb").write(bytes([1, 2, 3, 4]))
        r = compare_raw_bytes(p, q, "uint8")
        assert r["equal_bytes"] is True and r["max_abs_diff"] == 0, r
        qf = os.path.join(d, "f.bin")
        open(p, "wb").write(struct.pack("<3f", 0.1, 0.5, 0.2))
        open(qf, "wb").write(struct.pack("<3f", 0.1, 0.5 + 1e-4, 0.2))
        r = compare_raw_bytes(p, qf, "float32")
        assert abs(r["max_abs_diff"] - 1e-4) < 1e-6 and r["top1_match"], r
        open(p, "wb").write(b"abc")
        open(qf, "wb").write(b"abd")
        r = compare_raw_bytes(p, qf, "float32")
        assert "multiple of 4" in r.get("error", ""), r
        assert p95_ms(list(range(1, 11))) == 10, p95_ms(list(range(1, 11)))
        assert p95_ms([]) is None
        assert default_max_diff("float32") == 0.01, default_max_diff("float32")
        assert default_max_diff("int8") == 1.0 and default_max_diff("uint8") == 1.0
        r = compare_raw_bytes(os.path.join(d, "missing-a"),
                              os.path.join(d, "missing-b"), "float32")
        assert r.get("error") and r.get("equal_bytes") is False, r
        open(p, "wb").write(struct.pack("<1f", 0.0))
        open(q, "wb").write(struct.pack("<1f", 0.5))
        r = compare_raw_bytes(p, q, "float32")
        assert comparison_ok(r, "float32", default_max_diff("float32")) is False, r
        assert comparison_ok(r, "float32", 1.0) is True, r
        open(p, "wb").write(b"1234")
        open(q, "wb").write(b"12345678")
        r = compare_raw_bytes(p, q, "float32")
        assert "size mismatch" in r.get("error", ""), r
        assert comparison_ok(r, "float32", 1000.0) is False, r
        cnt = os.path.join(d, "counts")
        t = time_command("printf 'x\\n' >> " + shlex.quote(cnt), 2, 10,
                         warmup=3)
        assert t["returncode"] == 0 and len(t["times_ms"]) == 2 and \
            t["warmup_done"] == 3, t
        assert open(cnt).read().count("x") == 5
        fake_sys = os.path.join(d, "sys")
        for rel, val in (("devices/platform/soc/1c000000.apu-top", 111),
                         ("devices/platform/soc/190e1000.apusys-rv", 222)):
            pp = os.path.join(fake_sys, rel, "power", "runtime_active_time")
            os.makedirs(os.path.dirname(pp), exist_ok=True)
            with open(pp, "w") as f:
                f.write("%d\n" % val)
        pm = runtime_pm(fake_sys)
        assert pm["apu_top_3"]["active_ms"] == 111 and \
            pm["apusys_rv"]["active_ms"] == 222, pm
        cases = ["uint8 diff", "uint8 equal", "float32 top1/absdiff",
                 "float32 non-multiple-of-4", "nearest-rank p95",
                 "dtype default tolerance", "missing output handled",
                 "float32 default tolerance", "comparison error rejected",
                 "warmups before timing", "platform device discovery"]
        emit({"ok": True, "selftest": cases, "passed": len(cases)})
        return 0
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    sub.add_parser("preflight").set_defaults(fn=cmd_preflight)
    sub.add_parser("selftest").set_defaults(fn=cmd_selftest)
    c = sub.add_parser("compare")
    c.add_argument("--model", required=True)
    c.add_argument("--input", required=True)
    c.add_argument("--cpu-cmd", default="")
    c.add_argument("--npu-cmd", default="")
    c.add_argument("--cpu-out", default="")
    c.add_argument("--npu-out", default="")
    c.add_argument("--dtype", choices=["uint8", "int8", "float32", "raw"],
                   default="uint8")
    c.add_argument("--repeat", type=int, default=10)
    c.add_argument("--warmup", type=int, default=10)
    c.add_argument("--timeout", type=int, default=120)
    c.add_argument("--max-diff", type=float, default=None)
    c.add_argument("--dry-run", action="store_true")
    c.set_defaults(fn=cmd_compare)
    a = ap.parse_args()
    sys.exit(a.fn(a) or 0)


if __name__ == "__main__":
    main()
