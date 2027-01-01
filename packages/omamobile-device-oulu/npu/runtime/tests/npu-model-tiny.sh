#!/bin/bash
# SPDX-License-Identifier: MIT
# npu-model-tiny.sh - gated NPU-vs-CPU tiny-model validation on the oulu
# rootfs (owner rootfs with the confined bionic NPU chroot).
#
# SAFE OPT-IN: without --execute this only prints the exact commands/checks
# (dry run, no hardware operation). With --execute it runs the CPU reference
# on the original model and the NPU compiled model through LiteRT run_model
# inside the owner-local bionic chroot, copies the .raw outputs back with the
# static npu-file helper, compares them with npu-bench.py compare_raw_bytes,
# and records APU runtime_active_time/thermal/dmesg evidence.
#
# Owner-local inputs (never committed, staged into the chroot tree before
# starting the stack; see ../README.md and HARDWARE-BRINGUP.md):
#   <root>/vendor/bin/litert/run_model
#   <root>/vendor/bin/litert/libLiteRt.so
#   <root>/vendor/bin/litert/libLiteRtDispatch_MediaTek.so
#   <root>/vendor/bin/litert/npu-file  (copy of /usr/bin/npu-file built by the package)
#   <root>/vendor/bin/litert/tiny_mlp_int8.tflite        (CPU reference)
#   <root>/vendor/bin/litert/model_MediaTek_MT6878.tflite (AOT compiled)
#   <root>/vendor/bin/litert/inputs/<signature>.raw       (T2 [1,8] int8)
#
# Usage:
#   npu-model-tiny.sh --dry-run-plan
#   npu-model-tiny.sh --execute [--dtype int8 --max-diff 1 --repeat 10]
#
# Never writes partitions, firmware, RPMB or NV; no module load; no root
# required in the chroot (exec drops to the unprivileged omamobile-npu user).

set -u
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
BENCH="$HERE/npu-bench.py"
ROOT=${OMAMOBILE_NPU_ROOT:-/var/lib/omamobile-npu/chroot}
NPU_EXEC=${OMAMOBILE_NPU_EXEC:-omamobile-npu-exec}
NPU_STACK=${OMAMOBILE_NPU_STACK:-omamobile-npu-stack}
LTDIR=/vendor/bin/litert
RUN_MODEL=$LTDIR/run_model
LIBS="$LTDIR:/apex/com.android.runtime/lib64/bionic:/vendor/lib64/mt6878:/vendor/lib64:/system_ext/lib64:/system/lib64"
MODEL_CPU=$LTDIR/tiny_mlp_int8.tflite
MODEL_NPU=$LTDIR/model_MediaTek_MT6878.tflite
INPUT_DIR=$LTDIR/inputs
NPU_FILE=$LTDIR/npu-file
OUT_DIR=/tmp/oulu-npu-model
DTYPE=int8
MAX_DIFF=""
REPEAT=10
TIMEOUT=120
EXECUTE=0

usage() {
	cat <<'EOF'
usage: npu-model-tiny.sh --dry-run-plan | --execute [options]
  --root DIR         chroot root (default /var/lib/omamobile-npu/chroot)
  --model-cpu PATH   CPU reference model inside chroot (default
                     /vendor/bin/litert/tiny_mlp_int8.tflite)
  --model-npu PATH   compiled NPU model inside chroot (default
                     /vendor/bin/litert/model_MediaTek_MT6878.tflite)
  --input-dir PATH   input .raw dir inside chroot (default
                     /vendor/bin/litert/inputs)
  --run-model PATH   run_model inside chroot (default /vendor/bin/litert/run_model)
  --npu-file PATH    static ls/cat helper inside chroot (default
                     /vendor/bin/litert/npu-file)
  --dtype D          int8|uint8|float32 (default int8)
  --max-diff N       allowed max abs diff (default 1; float32 default 1e-2)
  --repeat N         NPU timing iterations (default 10)
  --timeout SEC      per-exec timeout (default 120)
  --out-dir DIR      host output/log dir (default /tmp/oulu-npu-model)
  --execute          actually run (default prints the plan only)
  --dry-run-plan     print the plan only
EOF
}

while [ $# -gt 0 ]; do
	case "$1" in
	--execute) EXECUTE=1 ;;
	--dry-run-plan) EXECUTE=0 ;;
	--root) ROOT=$2; shift ;;
	--model-cpu) MODEL_CPU=$2; shift ;;
	--model-npu) MODEL_NPU=$2; shift ;;
	--input-dir) INPUT_DIR=$2; shift ;;
	--run-model) RUN_MODEL=$2; shift ;;
	--npu-file) NPU_FILE=$2; shift ;;
	--dtype) DTYPE=$2; shift ;;
	--max-diff) MAX_DIFF=$2; shift ;;
	--repeat) REPEAT=$2; shift ;;
	--timeout) TIMEOUT=$2; shift ;;
	--out-dir) OUT_DIR=$2; shift ;;
	-h|--help) usage; exit 0 ;;
	*) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
	esac
	shift
done
case "$DTYPE" in int8|uint8|float32) ;; *) echo "bad --dtype $DTYPE" >&2; exit 2 ;; esac
[ -n "$ROOT" ] || { echo "empty --root" >&2; exit 2; }
if [ -z "$MAX_DIFF" ]; then
	case "$DTYPE" in float32) MAX_DIFF=0.01 ;; *) MAX_DIFF=1 ;; esac
fi
if ! [[ $MAX_DIFF =~ ^([0-9]+(\.[0-9]*)?|\.[0-9]+)([eE][+-]?[0-9]+)?$ ]]; then
	echo "bad --max-diff $MAX_DIFF (must be a non-negative number)" >&2
	exit 2
fi

TAG=$(date +%s)-$$
# ./data is a private tmpfs created by omamobile-npu-chroot; only
# /data/omamobile-npu, /data/local/tmp and /data/vendor/nn are chowned to the
# unprivileged runner. Use the writable omamobile-npu dir below.
CHROOT_DATA=/data/omamobile-npu/npu_validate/$TAG
CPU_DATA=$CHROOT_DATA/cpu
NPU_DATA=$CHROOT_DATA/npu

cpu_cmd=("$NPU_EXEC" run --timeout "$TIMEOUT" --env "LD_LIBRARY_PATH=$LIBS" \
	"$RUN_MODEL" "--graph=$MODEL_CPU" --accelerator=cpu \
	"--input_dir=$INPUT_DIR" "--output_dir=$CPU_DATA" --iterations=1)
npu_cmd=("$NPU_EXEC" run --timeout "$TIMEOUT" --env "LD_LIBRARY_PATH=$LIBS" \
	"$RUN_MODEL" "--graph=$MODEL_NPU" --accelerator=npu \
	"--dispatch_library_dir=$LTDIR" "--input_dir=$INPUT_DIR" \
	"--output_dir=$NPU_DATA" "--iterations=$REPEAT")

if [ "$EXECUTE" != 1 ]; then
	echo "PLAN ONLY (pass --execute to run; no hardware touched)"
	echo "chroot root: $ROOT"
	echo "required owner-local files under $ROOT:"
	for f in "$RUN_MODEL" "$LTDIR/libLiteRt.so" "$LTDIR/libLiteRtDispatch_MediaTek.so" "$NPU_FILE" "$MODEL_CPU" "$MODEL_NPU"; do
		echo "  $ROOT$f"
	done
	echo "  $ROOT$INPUT_DIR/*.raw (input signature raw files)"
	echo "CPU reference: ${cpu_cmd[*]}"
	echo "NPU run:       ${npu_cmd[*]}"
	echo "outputs copied with: $NPU_EXEC run $NPU_FILE ls $CPU_DATA / $NPU_DATA and cat -> $OUT_DIR/{cpu,npu}"
	echo "comparison: $BENCH compare_raw_bytes dtype=$DTYPE max_diff=$MAX_DIFF"
	echo "evidence: APU runtime_active_time delta, thermal zone apu, dmesg APU error scan"
	exit 0
fi

mkdir -p "$OUT_DIR"
PASS=0; FAIL=0
pass() { echo "[PASS] $*"; PASS=$((PASS + 1)); }
fail() { echo "[FAIL] $*"; FAIL=$((FAIL + 1)); }
info() { echo "[INFO] $*"; }

read_runtime_pm() {
	local d name out=""
	for d in /sys/bus/platform/devices/*/power/runtime_active_time; do
		[ -r "$d" ] || continue
		name=${d#/sys/bus/platform/devices/}
		name=${name%%/*}
		case "$name" in
		*apu-top*|*apu_top*|*apusys-rv*|*apusys_rv*)
			out+="${out:+ }$name=$(cat "$d" 2>/dev/null)" ;;
		esac
	done
	if [ -z "$out" ]; then
		while IFS= read -r d; do
			[ -r "$d" ] || continue
			out+="${out:+ }${d#/sys/devices/platform/}=$(cat "$d" 2>/dev/null)"
		done < <(find /sys/devices/platform -path '*[Aa]pu*/power/runtime_active_time' 2>/dev/null)
	fi
	printf '%s' "$out"
}

compat=$(tr '\0' ' ' < /proc/device-tree/compatible 2>/dev/null || true)
case "$compat" in *motorola,oulu*|*mediatek,MT6878*|*mediatek,mt6878*) pass "identity oulu/MT6878" ;; *) fail "not oulu/MT6878"; esac
[ -c /dev/apusys ] && pass "/dev/apusys present" || fail "/dev/apusys missing"
command -v "$NPU_EXEC" >/dev/null || fail "missing $NPU_EXEC"
command -v python3 >/dev/null || fail "missing python3"
if command -v "$NPU_STACK" >/dev/null; then
	if "$NPU_STACK" status 2>/dev/null | grep -q 'stack: *running'; then
		pass "NPU chroot stack running"
	else
		fail "NPU chroot stack not running (create /etc/omamobile/npu-enable and run omamobile-npu-stack start)"
	fi
fi
for f in "$RUN_MODEL" "$LTDIR/libLiteRt.so" "$LTDIR/libLiteRtDispatch_MediaTek.so" "$NPU_FILE" "$MODEL_CPU" "$MODEL_NPU"; do
	if [ -e "$ROOT$f" ]; then pass "staged $f"; else fail "missing $ROOT$f"; fi
done
if compgen -G "$ROOT$INPUT_DIR/*.raw" >/dev/null; then
	pass "input .raw present in $ROOT$INPUT_DIR"
else
	fail "no .raw inputs found in $ROOT$INPUT_DIR (names must match model input signature)"
fi
[ "$FAIL" -eq 0 ] || { echo "RESULT: FAIL (preconditions)"; exit 1; }

pm_before=$(read_runtime_pm)
th_before=""
for t in /sys/class/thermal/thermal_zone*/type; do
	[ -r "$t" ] && [ "$(cat "$t" 2>/dev/null)" = apu ] && th_before=$(cat "${t%type}temp" 2>/dev/null || true)
done
info "before: runtime_active_time=[$pm_before] apu_thermal_mC=${th_before:-n/a}"

# create the writable /data/omamobile-npu/npu_validate/$TAG tree as the runner
# (npu-file mkdir is recursive)
if ! "$NPU_EXEC" run --timeout 30 "$NPU_FILE" mkdir "$CPU_DATA" >/dev/null 2>"$OUT_DIR/mkdir-cpu.log"; then
	fail "could not create $CPU_DATA in chroot (see $OUT_DIR/mkdir-cpu.log)"
fi
if ! "$NPU_EXEC" run --timeout 30 "$NPU_FILE" mkdir "$NPU_DATA" >/dev/null 2>"$OUT_DIR/mkdir-npu.log"; then
	fail "could not create $NPU_DATA in chroot (see $OUT_DIR/mkdir-npu.log)"
fi

echo "== CPU reference"
"${cpu_cmd[@]}" > "$OUT_DIR/cpu.log" 2>&1
rc=$?
if [ $rc -eq 0 ]; then pass "CPU run_model rc=0"; else fail "CPU run_model rc=$rc (see $OUT_DIR/cpu.log)"; fi

echo "== NPU run"
"${npu_cmd[@]}" > "$OUT_DIR/npu.log" 2>&1
rc=$?
if [ $rc -eq 0 ]; then pass "NPU run_model rc=0"; else fail "NPU run_model rc=$rc (see $OUT_DIR/npu.log)"; fi
if grep -q 'libneuronusdk_adapter.mtk.so' "$OUT_DIR/npu.log"; then
	pass "NPU log loads libneuronusdk_adapter.mtk.so"
elif grep -q 'libneuron_adapter_mgvi.so' "$OUT_DIR/npu.log"; then
	info "NPU log loads libneuron_adapter_mgvi.so (v7 bytecode compatibility risk)"
else
	info "NPU adapter-load log line not found; inspect $OUT_DIR/npu.log"
fi

# copy .raw outputs out of the chroot with the static helper
rm -rf "$OUT_DIR/cpu" "$OUT_DIR/npu"; mkdir -p "$OUT_DIR/cpu" "$OUT_DIR/npu"
for side in cpu npu; do
	if [ "$side" = cpu ]; then dir=$CPU_DATA; else dir=$NPU_DATA; fi
	names=$("$NPU_EXEC" run --timeout 30 "$NPU_FILE" ls "$dir" 2>"$OUT_DIR/$side.ls.err" || true)
	for n in $names; do
		case "$n" in
		*.raw)
			"$NPU_EXEC" run --timeout 60 "$NPU_FILE" cat "$dir/$n" > "$OUT_DIR/$side/$n" 2>"$OUT_DIR/$side.cat.err" ||
				fail "could not copy $dir/$n out of chroot"
			;;
		esac
	done
done
cpu_files=$(find "$OUT_DIR/cpu" -name '*.raw' -type f | sort | head -1)
npu_files=$(find "$OUT_DIR/npu" -name '*.raw' -type f | sort | head -1)
if [ -n "$cpu_files" ] && [ -n "$npu_files" ]; then
	pass "copied CPU/NPU raw outputs ($(basename "$cpu_files") / $(basename "$npu_files"))"
else
	fail "missing copied .raw output (cpu=$cpu_files npu=$npu_files; see $OUT_DIR/*.ls.err)"
fi

pm_after=$(read_runtime_pm)
th_after=""
for t in /sys/class/thermal/thermal_zone*/type; do
	[ -r "$t" ] && [ "$(cat "$t" 2>/dev/null)" = apu ] && th_after=$(cat "${t%type}temp" 2>/dev/null || true)
done
info "after: runtime_active_time=[$pm_after] apu_thermal_mC=${th_after:-n/a}"
if [ -n "$th_after" ] && [ "$th_after" -ge 119000 ] 2>/dev/null; then
	fail "apu thermal >=119000 mC: $th_after"
fi
if [ -n "$pm_before" ] && [ "$pm_after" != "$pm_before" ]; then
	pass "APU runtime_active_time changed (NPU path active); before=[$pm_before] after=[$pm_after]"
else
	info "APU runtime_active_time unchanged or unavailable (check debugfs/dmesg; NPU may still be active)"
fi
if dmesg 2>/dev/null | grep -Eq 'APU watchdog IRQ fired|APU RV33 boot timeout|APU start SMC failed|mdw: handshake failed|APU CE exception IRQ|SMMU.*fault|SError'; then
	fail "dmesg APU/SMMU error markers after NPU run (see $OUT_DIR/dmesg.txt)"
else
	pass "no APU/SMMU/WDT error markers in dmesg after NPU run"
fi
dmesg > "$OUT_DIR/dmesg.txt" 2>/dev/null || true

if [ -n "$cpu_files" ] && [ -n "$npu_files" ]; then
	python3 - "$BENCH" "$cpu_files" "$npu_files" "$DTYPE" "$MAX_DIFF" "$OUT_DIR/summary.json" <<'PY'
import importlib.util, json, sys
bench_path, cpu, npu, dtype, max_diff, out = sys.argv[1:7]
spec = importlib.util.spec_from_file_location("npu_bench", bench_path)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
res = mod.compare_raw_bytes(cpu, npu, dtype)
md = float(max_diff)
if "max_abs_diff" in res:
    res["within_max_diff"] = res["max_abs_diff"] <= md
else:
    res["within_max_diff"] = False
ok = bool(res.get("equal_bytes") or
          (res.get("within_max_diff") and res.get("top1_match", True)))
res["ok"] = ok
open(out, "w").write(json.dumps(res, indent=2) + "\n")
print(json.dumps(res))
raise SystemExit(0 if ok else 1)
PY
	if [ $? -eq 0 ]; then pass "NPU vs CPU output comparison within tolerance (see $OUT_DIR/summary.json)"; else fail "NPU vs CPU output mismatch/error (see $OUT_DIR/summary.json)"; fi
fi

echo "SUMMARY: pass=$PASS fail=$FAIL (logs in $OUT_DIR)"
[ "$FAIL" -eq 0 ] && echo "RESULT: PASS" && exit 0
echo "RESULT: FAIL"; exit 1
