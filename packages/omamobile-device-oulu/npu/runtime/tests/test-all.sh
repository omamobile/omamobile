#!/bin/bash
# SPDX-License-Identifier: MIT
# test-all.sh - offline regression suite for the oulu NPU bring-up package.
# No phone/USB/adb/fastboot is used. All scratch output goes to OUT.
set -euo pipefail
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
RT=$(cd -- "$HERE/.." && pwd)
NPU=$(cd -- "$RT/.." && pwd)
OUT=${OUT:-/tmp/opencode/npu-bringup/build}
export OUT
mkdir -p "$OUT"

echo "=== 1/6 build native tools"
OUT="$OUT" "$RT/build.sh"

echo "=== 2/6 firmware segment loader selftest"
python3 "$NPU/firmware-tools/load_apusys_segments.py" --selftest

echo "=== 3/6 kernel ABI parity audit"
OUT="$OUT" "$HERE/check-kernel-abi.sh"

echo "=== 4/6 native client + proto unit/mock tests"
OUT="$OUT" "$RT/native/test-apu-mdw.sh"

echo "=== 5/6 on-device validation script offline tests + mock stages"
OUT="$OUT" NPU_CLIENT="$OUT/apu-mdw-client" "$HERE/test-validate-script.sh"
"$HERE/test-stream-validate.sh"
"$HERE/on-device-validate.sh" --plan > "$OUT/validate-plan.txt"
NPU_CLIENT="$OUT/apu-mdw-client" "$HERE/on-device-validate.sh" --mock \
	--handshake --mem --smoke --log-dir "$OUT/validate-mock" \
	> "$OUT/validate-mock.log"
grep -q 'RESULT: PASS' "$OUT/validate-mock.log"

echo "=== 6/6 npu-bench offline selftest + matrix parse"
python3 "$HERE/npu-bench.py" selftest
python3 "$HERE/npu-bench.py" list > "$OUT/model-matrix.out"
python3 - "$OUT/model-matrix.out" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
assert d["ok"] and len(d["matrix"]["tests"]) >= 6, d
print("   matrix tests:", len(d["matrix"]["tests"]))
PYEOF

echo "ALL OFFLINE TESTS PASSED"
