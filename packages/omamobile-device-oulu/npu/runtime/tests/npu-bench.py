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
import os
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


def runtime_pm():
    out = {}
    for name, pat in (("apu_top_3",
                       "/sys/devices/platform/*apu_top*/power/runtime_active_time"),
                      ("apusys_rv",
                       "/sys/devices/platform/*apusys-rv*/power/runtime_active_time")):
        import glob
        for p in glob.glob(pat):
            try:
                out[name] = {"path": p, "active_ms": int(open(p).read().strip())}
                break
            except OSError:
                pass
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


def time_command(cmd, repeat, timeout):
    times = []
    rc = 0
    for _ in range(repeat):
        t0 = time.perf_counter()
        p = subprocess.run(cmd, shell=True, timeout=timeout,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        dt = (time.perf_counter() - t0) * 1000.0
        times.append(dt)
        if p.returncode != 0:
            rc = p.returncode
            break
    return {"cmd": cmd, "repeat": repeat, "returncode": rc,
            "times_ms": times,
            "mean_ms": round(statistics.mean(times), 3) if times else None,
            "median_ms": round(statistics.median(times), 3) if times else None,
            "min_ms": round(min(times), 3) if times else None,
            "max_ms": round(max(times), 3) if times else None,
            "p95_ms": round(sorted(times)[max(0, int(0.95 * len(times)) - 1)], 3)
            if times else None}


def compare_raw_bytes(a_path, b_path, dtype, max_print=5):
    a = open(a_path, "rb").read()
    b = open(b_path, "rb").read()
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


def cmd_compare(a):
    model = os.path.expanduser(a.model)
    inp = os.path.expanduser(a.input)
    if not os.path.isfile(model) or not os.path.isfile(inp):
        emit({"ok": False, "error": "model/input not found",
              "model": model, "input": inp})
        return 1
    cpu_out = os.path.expanduser(a.cpu_out) if a.cpu_out else None
    npu_out = os.path.expanduser(a.npu_out) if a.npu_out else None
    tmp = None
    if not cpu_out or not npu_out:
        tmp = tempfile.mkdtemp(prefix="npu-bench-")
        cpu_out = cpu_out or os.path.join(tmp, "cpu.bin")
        npu_out = npu_out or os.path.join(tmp, "npu.bin")
    ctx = {"model": model, "input": inp, "repeat": a.repeat}
    cpu_cmd = a.cpu_cmd.format(output=cpu_out, **ctx) if a.cpu_cmd else None
    npu_cmd = a.npu_cmd.format(output=npu_out, **ctx) if a.npu_cmd else None
    if a.dry_run:
        emit({"ok": True, "dry_run": True, "cpu_cmd": cpu_cmd,
              "npu_cmd": npu_cmd, "cpu_output": cpu_out,
              "npu_output": npu_out})
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        return 0
    if not cpu_cmd or not npu_cmd:
        emit({"ok": False, "error": "--cpu-cmd and --npu-cmd are required "
              "unless --dry-run"})
        return 2
    pm0, th0 = runtime_pm(), apu_thermal_mc()
    # correctness first (1 repeat), then timing (repeat)
    p_cpu = subprocess.run(cpu_cmd, shell=True, timeout=a.timeout,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    p_npu = subprocess.run(npu_cmd, shell=True, timeout=a.timeout,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    res = {"ok": False, "cpu_cmd": cpu_cmd, "npu_cmd": npu_cmd,
           "cpu_rc": p_cpu.returncode, "npu_rc": p_npu.returncode,
           "cpu_stderr": p_cpu.stderr.decode(errors="replace")[-500:],
           "npu_stderr": p_npu.stderr.decode(errors="replace")[-500:]}
    if p_cpu.returncode or p_npu.returncode:
        res["error"] = "runner failed"
        emit(res)
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        return 1
    res["comparison"] = compare_raw_bytes(cpu_out, npu_out, a.dtype)
    res["cpu_timing"] = time_command(cpu_cmd, a.repeat, a.timeout)
    # NPU timing command should not overwrite correctness output: run with
    # the same output file, then re-run correctness if needed.
    res["npu_timing"] = time_command(npu_cmd, a.repeat, a.timeout)
    pm1, th1 = runtime_pm(), apu_thermal_mc()
    res["power"] = {"runtime_pm_before": pm0, "runtime_pm_after": pm1,
                    "thermal_before_mc": th0, "thermal_after_mc": th1}
    for k in ("apu_top_3", "apusys_rv"):
        if k in pm0 and k in pm1:
            res["power"][k + "_active_ms_delta"] = (
                pm1[k]["active_ms"] - pm0[k]["active_ms"])
    ok = res["comparison"].get("equal_bytes") or \
        res["comparison"].get("max_abs_diff", 999) <= a.max_diff
    if a.dtype == "uint8" or a.dtype == "int8":
        ok = ok and res["comparison"].get("top1_match", True)
    res["ok"] = bool(ok)
    emit(res)
    if tmp:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0 if res["ok"] else 1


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
        emit({"ok": True, "selftest": ["uint8 diff", "uint8 equal",
                                       "float32 top1/absdiff"], "passed": 3})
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
    c.add_argument("--timeout", type=int, default=120)
    c.add_argument("--max-diff", type=float, default=1.0)
    c.add_argument("--dry-run", action="store_true")
    c.set_defaults(fn=cmd_compare)
    a = ap.parse_args()
    sys.exit(a.fn(a) or 0)


if __name__ == "__main__":
    main()
