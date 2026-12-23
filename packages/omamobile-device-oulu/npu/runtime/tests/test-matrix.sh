#!/bin/bash
# SPDX-License-Identifier: MIT
# test-matrix.sh - gated test driver for the oulu NPU runtime PoC.
#
#   test-matrix.sh selftest       offline: native tests, qemu probe, bench selftest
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
NPU_ROOT=${OMAMOBILE_NPU_ROOT:-/tmp/opencode/npu-runtime/root}
OUT=${OUT:-/tmp/opencode/npu-runtime/build}

case "${1:-selftest}" in
selftest)
  echo "== native client unit + mock tests"
  OUT="$OUT" "$RT/native/test-apu-mdw.sh"
  echo "== npu-probe build (NDK)"
  make -C "$RT/bionic" OUT="$OUT" >/dev/null
  if [ -x "$RT/omamobile-npu-exec" ] && [ -f "$NPU_ROOT/apex/com.android.runtime/bin/linker64" ]; then
    echo "== bionic dlopen probe under qemu-aarch64-static (no phone)"
    cp "$OUT/npu-probe" "$NPU_ROOT/system/bin/npu-probe"
    OMAMOBILE_NPU_ROOT="$NPU_ROOT" "$RT/omamobile-npu-exec" qemu --timeout 30 \
      /system/bin/npu-probe --json > "$OUT/npu-probe-qemu.json" 2>"$OUT/npu-probe-qemu.log"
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
  [ -f "$NPU_ROOT/apex/com.android.runtime/bin/linker64" ] ||
    { echo "no runtime tree at $NPU_ROOT (run extract-npu-runtime.py)" >&2; exit 2; }
  make -C "$RT/bionic" OUT="$OUT" >/dev/null
  cp "$OUT/npu-probe" "$NPU_ROOT/system/bin/npu-probe"
  OMAMOBILE_NPU_ROOT="$NPU_ROOT" exec "$RT/omamobile-npu-exec" qemu --timeout 30 \
    /system/bin/npu-probe --json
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
