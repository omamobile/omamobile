#!/bin/bash
# SPDX-License-Identifier: MIT
# test-matrix.sh - gated test driver for the oulu NPU runtime PoC.
#
#   test-matrix.sh selftest       offline: native tests, optional qemu probe, bench selftest
#   test-matrix.sh list           print the model/inference matrix JSON
#   test-matrix.sh preflight      read-only device/kernel/sysfs probe (JSON)
#   test-matrix.sh native         run apu-mdw-client tests (live if /dev/apusys)
#   test-matrix.sh qemu-probe     offline bionic dlopen probe in the runtime tree
#   test-matrix.sh compare ...    pass through to npu-bench.py compare
#
# Nothing here flashes, writes partitions, or starts a vendor service.
set -euo pipefail
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
RT=$(cd -- "$HERE/.." && pwd)
NPU_ROOT=${OMAMOBILE_NPU_ROOT:-${HOME}/android/reference/oulu-npu-runtime/root}
OUT=${OUT:-${HOME}/.cache/omamobile/npu-bringup/build}
NDK=${ANDROID_NDK:-/opt/android-sdk/ndk/28.2.13676358}
NDK_CLANG="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang"
PROBE_STAGED=""
trap 'rm -f "$PROBE_STAGED"' EXIT

have_ndk() { [ -x "$NDK_CLANG" ]; }

build_probe() {
  make -C "$RT/bionic" OUT="$OUT" NDK="$NDK" >/dev/null
}

run_probe() { # staged copy inside the runtime tree, cleaned up on exit
  local rel="/system/bin/npu-probe-test-$$"
  local dst="$NPU_ROOT$rel"
  mkdir -p "$NPU_ROOT/system/bin"
  cp "$OUT/npu-probe" "$dst"
  PROBE_STAGED=$dst
  local rc=0
  OMAMOBILE_NPU_ROOT="$NPU_ROOT" "$RT/omamobile-npu-exec" qemu --timeout 30 \
    "$rel" --json > "$OUT/npu-probe-qemu.json" 2>"$OUT/npu-probe-qemu.log" || rc=$?
  rm -f "$dst"
  PROBE_STAGED=""
  return "$rc"
}

case "${1:-selftest}" in
selftest)
  echo "== native client unit + mock tests"
  OUT="$OUT" "$RT/native/test-apu-mdw.sh"
  echo "== npu-probe build (NDK)"
  if have_ndk; then
    build_probe
    if [ -x "$RT/omamobile-npu-exec" ] && [ -f "$NPU_ROOT/apex/com.android.runtime/bin/linker64" ]; then
      echo "== bionic dlopen probe under qemu-aarch64-static (no phone)"
      if ! run_probe; then
        echo "qemu probe failed; see $OUT/npu-probe-qemu.log" >&2
        cat "$OUT/npu-probe-qemu.log" >&2 || true
        exit 1
      fi
      python3 - "$OUT/npu-probe-qemu.json" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
ok = [p["library"] for p in d["probes"] if p["loaded"]]
assert "libapu_mdw.so" in ok and "libneuron_adapter_mgvi.so" in ok, d
print("   loaded:", ", ".join(ok))
PYEOF
    else
      echo "   skipped qemu probe (set OMAMOBILE_NPU_ROOT to an extracted tree)"
    fi
  else
    echo "   skipped npu-probe/qemu stage (NDK clang not installed at $NDK_CLANG)"
  fi
  echo "== npu-bench offline tests"
  python3 "$HERE/npu-bench.py" selftest
  python3 "$HERE/npu-bench.py" list | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["ok"] and len(d["matrix"]["tests"])>=6; print("   matrix:", len(d["matrix"]["tests"]), "tests")'
  echo "SELFTEST OK"
  ;;
list)
  exec python3 "$HERE/npu-bench.py" list
  ;;
preflight)
  exec python3 "$HERE/npu-bench.py" preflight
  ;;
native)
  OUT="$OUT" exec "$RT/native/test-apu-mdw.sh"
  ;;
qemu-probe)
  have_ndk || { echo "skipped qemu-probe (NDK clang not installed at $NDK_CLANG)" >&2; exit 0; }
  [ -f "$NPU_ROOT/apex/com.android.runtime/bin/linker64" ] ||
    { echo "no runtime tree at $NPU_ROOT (run extract-npu-runtime.py and stage OUT/root there)" >&2; exit 2; }
  build_probe
  run_probe
  ;;
compare)
  shift
  exec python3 "$HERE/npu-bench.py" compare "$@"
  ;;
*)
  echo "usage: test-matrix.sh selftest|list|preflight|native|qemu-probe|compare ..." >&2
  exit 2
  ;;
esac
