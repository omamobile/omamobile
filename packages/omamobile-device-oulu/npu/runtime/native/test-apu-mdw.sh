#!/bin/bash
# SPDX-License-Identifier: MIT
# test-apu-mdw.sh - offline compile + unit + mock tests for apu-mdw-client
# and mdw_proto (wire/v4/MDLA builders). No phone, USB, kernel driver or
# /dev/apusys needed.
#
#   OUT=${HOME}/.cache/omamobile/npu-bringup/build ./test-apu-mdw.sh
set -euo pipefail
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
ABI=${ABI_DIR:-$HERE/../../user-tools}
OUT=${OUT:-${HOME}/.cache/omamobile/npu-runtime/build}
mkdir -p "$OUT"
CC=${CC:-gcc}
PY=python3

echo "== compile x86_64 ($CC): client + mdw_proto + proto test"
"$CC" -O2 -g -std=c11 -Wall -Wextra -Werror -I"$ABI" -I"$HERE" \
	-o "$OUT/apu-mdw-client" "$HERE/apu-mdw-client.c" "$HERE/mdw_proto.c"
"$CC" -O2 -g -std=c11 -Wall -Wextra -Werror -I"$ABI" -I"$HERE" \
	-o "$OUT/test-mdw-proto" "$HERE/test-mdw-proto.c" "$HERE/mdw_proto.c"
"$CC" -O2 -g -std=c11 -Wall -Wextra -Werror -I"$ABI" -I"$HERE" \
	-o "$OUT/mdw-proto-tool" "$HERE/mdw-proto-tool.c" "$HERE/mdw_proto.c"
if command -v clang >/dev/null 2>&1; then
	clang -O2 -g -std=c11 -Wall -Wextra -Werror -I"$ABI" -I"$HERE" \
		-o "$OUT/apu-mdw-client.clang" "$HERE/apu-mdw-client.c" "$HERE/mdw_proto.c"
	clang -O2 -g -std=c11 -Wall -Wextra -Werror -I"$ABI" -I"$HERE" \
		-o "$OUT/test-mdw-proto.clang" "$HERE/test-mdw-proto.c" "$HERE/mdw_proto.c"
fi

echo "== compile check aarch64 LP64 ABI (clang freestanding)"
if command -v clang >/dev/null 2>&1; then
	printf '%s\n' '/* SPDX-License-Identifier: GPL-2.0-or-later */' \
		'#include "apu-mdw-abi.h"' \
		'int abi_aarch64(void) { return (int)sizeof(union mdw_cmd_args); }' \
		> "$OUT/abi-layout-check.c"
	clang --target=aarch64-linux-gnu -ffreestanding -nostdinc \
		-isystem "$(clang -print-resource-dir)/include" -I"$ABI" \
		-c "$OUT/abi-layout-check.c" -o "$OUT/abi-layout-check-aarch64.o"
	echo "   ok aarch64 _Static_asserts"
	NDK=${ANDROID_NDK:-/opt/android-sdk/ndk/28.2.13676358}
	NDK_CLANG="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang"
	if [ -x "$NDK_CLANG" ]; then
		"$NDK_CLANG" -O2 -std=c11 -Wall -Wextra -Werror -I"$ABI" -I"$HERE" \
			-c "$HERE/apu-mdw-client.c" -o "$OUT/apu-mdw-client-aarch64.o"
		"$NDK_CLANG" -O2 -std=c11 -Wall -Wextra -Werror -I"$ABI" -I"$HERE" \
			-c "$HERE/mdw_proto.c" -o "$OUT/mdw_proto-aarch64.o"
		echo "   ok aarch64 client+proto objects (NDK clang)"
	fi
else
	echo "   skipped (clang not installed)"
fi

BIN="$OUT/apu-mdw-client"

run_json() {
	local name=$1; shift
	"$BIN" "$@" > "$OUT/$name.json" || true
	$PY - "$OUT/$name.json" "$name" <<'PYEOF'
import json, sys
p, name = sys.argv[1], sys.argv[2]
try:
    json.load(open(p))
except Exception as e:
    sys.exit("%s: invalid JSON: %s" % (name, e))
PYEOF
}

echo "== proto unit tests (120 checks: wire, v4 layout/build, MDLA buffers)"
"$OUT/test-mdw-proto" > "$OUT/proto.json"
$PY - "$OUT/proto.json" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
assert d["ok"] is True and d["failed"] == 0 and d["checks"] >= 120, d
print("   %d proto checks passed" % d["checks"])
PYEOF

echo "== proto tool emit checks (ipi 72 B, v4 4096 B, mdla entry 448 B)"
"$OUT/mdw-proto-tool" ipi-basic --out "$OUT/ipi-basic.bin" 2>/dev/null
"$OUT/mdw-proto-tool" v4 --out "$OUT/v4.bin" 2>/dev/null
"$OUT/mdw-proto-tool" mdla-entry --out "$OUT/mdla-entry.bin" 2>/dev/null
$PY - "$OUT" <<'PYEOF'
import os, sys
d = sys.argv[1]
assert os.path.getsize(os.path.join(d, "ipi-basic.bin")) == 72
assert os.path.getsize(os.path.join(d, "v4.bin")) == 4096
assert os.path.getsize(os.path.join(d, "mdla-entry.bin")) == 0x1c0
b = open(os.path.join(d, "ipi-basic.bin"), "rb").read()
assert int.from_bytes(b[8:12], "little") == 2
b = open(os.path.join(d, "mdla-entry.bin"), "rb").read()
assert int.from_bytes(b[0x70:0x74], "little") & (1 << 12)
print("   proto tool output sizes/fields ok")
PYEOF

echo "== selftest (struct sizes, ioctl words, layout)"
"$BIN" selftest > "$OUT/selftest.json"
$PY - "$OUT/selftest.json" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
assert d["ok"] is True, d
assert d["failed"] == 0, d
assert d["checks"] >= 36, d
print("   %d checks passed" % d["checks"])
PYEOF

echo "== layout"
run_json layout layout --subcmds 2 --cmdbufs 3 --links 1 --exec-size 0x78
$PY - "$OUT/layout.json" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
assert d["ok"] is True, d
l = d["layout"]
assert l["subcmds"]["offset"] == 0x80, l
assert l["cmdbuf_infos"]["offset"] == 0x120, l
assert l["apummu_tbl"]["offset"] == 0x150, l
assert l["exec_infos"]["offset"] == 0x15c, l
assert l["links"]["offset"] == 0x1d4, l
assert l["total"] == 0x1f8, l
assert d["exec_size_valid"] is True
print("   layout offsets match mdw_rv_cmd_v4.c")
PYEOF

echo "== mock handshake / ext-hs (--json accepted)"
run_json hs-mock handshake --mock --json
$PY - "$OUT/hs-mock.json" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
assert d["ok"] is True and d["backend"] == "mock", d
assert d["basic"]["version"] == 4
assert int(d["basic"]["dev_bitmask"], 16) & (1 << 2)
assert d["probe_nr0_expected_enotty"] is True, d
assert any(x["type"] == 2 and x["name"] == "MDLA" and x["num"] == 1
           for x in d["devices"]), d["devices"]
assert len(d["memories"]) == 6, d["memories"]
assert d["util"]["ret"] == 0
print("   BASIC/DEV/MEM/UTIL/nr0 mock ok")
PYEOF
run_json ext-mock ext-hs --mock --json
$PY - "$OUT/ext-mock.json" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
assert d["ok"] is True and d["version"] == 4 and d["expect_version_4"] is True, d
print("   /dev/apuext HS mock ok (version 4)")
PYEOF

echo "== mock mem alloc/map/unmap + VLM/highaddr errors"
run_json mem-mock mem --mock --type main --size 4096 --align 4096
$PY - "$OUT/mem-mock.json" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
assert d["ok"] is True, d
assert d["mapped"] is True and d["pattern_ok"] is True, d
assert int(d["device_va"], 16) == 0x20000000, d
assert d["alloc_size"] == 4096, d
assert d["sync_start_ret"] in (0, -25), d  # memfd: ENOTTY expected offline
print("   ALLOC/MAP/UNMAP + pattern ok (mock)")
PYEOF
run_json mem-unaligned mem --mock --type main --size 100 --align 4096
$PY - "$OUT/mem-unaligned.json" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
assert d["ok"] is True, d
assert d["size"] == 100 and d["alloc_size"] == 4096, d
assert d["pattern_ok"] is True, d
print("   unaligned logical size=100 backed by PAGE_ALIGN=4096 ok (fixed ABI)")
PYEOF
run_json mem-vlm mem --mock --type vlm --size 4096
$PY - "$OUT/mem-vlm.json" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
assert d["ok"] is False and d["errno_name"] == "EOPNOTSUPP", d
print("   VLM alloc rejected EOPNOTSUPP (matches kernel)")
PYEOF
run_json mem-highaddr mem --mock --type main --size 4096 --map-flags 4
$PY - "$OUT/mem-highaddr.json" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
assert d["ok"] is False and d["stage"] == "map" and d["errno_name"] == "EINVAL", d
print("   HIGHADDR parity mismatch rejected EINVAL (matches kernel)")
PYEOF

echo "== cmd dry-run + live MDLA <2 cmdbuf rejection"
run_json cmd-dry cmd --mock --dry-run
$PY - "$OUT/cmd-dry.json" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
assert d["ok"] is True and d["dry_run"] is True and d["submitted"] is False, d
assert d["layout"]["total"] == 0x138, d
assert d["exec_size"] == 0x4c and d["exec_alloc_size"] == 4096, d
print("   v4 command buffer layout/page-align plan ok")
PYEOF
run_json cmd-live-1cb cmd --submit --device-node /nonexistent/apusys --cmdbuf-size 448
$PY - "$OUT/cmd-live-1cb.json" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
assert d["ok"] is False and d["errno_name"] == "EINVAL", d
assert ">= 2 cmdbufs" in d["error"], d
print("   live MDLA cmd with 1 cmdbuf rejected (MIN_CMDBUF_NUM=2)")
PYEOF

echo "== mock cmd submit with two cmdbufs + mock smoke"
printf 'info-cmdbuf-test' > "$OUT/cb-info.bin"
printf 'code-cmdbuf-test' > "$OUT/cb-code.bin"
run_json cmd-mock cmd --mock --submit --cmdbuf "$OUT/cb-info.bin" --cmdbuf "$OUT/cb-code.bin"
$PY - "$OUT/cmd-mock.json" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
assert d["ok"] is True and d["backend"] == "mock", d
assert d["num_cmdbufs"] == 2, d
assert d["fence_signaled"] is True and d["poll_ret"] == 0, d
assert d["kernel_uapi_version"] == 4, d
assert d["cmd_id"] == 1 and d["ext_id"] == "0x1001", d
assert d["exec_size"] == 76 and d["exec_alloc_size"] == 4096, d
assert d["cmd_exec_info"]["total_us"] == 1234, d
assert d["subcmd_exec_info"][0]["ret"] == 0, d
assert d["subcmd_exec_info"][0]["executed_core_bitmap"] == 1, d
assert d["fence_status_query_ret"] == -25 and d["fence_status"] is None, d
print("   mock CMD RUN (2 cmdbufs) -> pipe fence -> exec info ok")
PYEOF
run_json smoke-mock smoke --mock --json
$PY - "$OUT/smoke-mock.json" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
assert d["ok"] is True and d["backend"] == "mock", d
assert all(d["stages"].values()), d["stages"]
assert d["code_source"] == "handcrafted-probe" and d["code_count"] == 1, d
assert d["cmd_ioctl_ret"] == 0 and d["cmd_ret"] == 0 and d["subcmd_ret"] == 0, d
print("   mock smoke: handshake+mem+5-cmdbuf MDLA probe/fence/exec-info ok")
PYEOF
run_json smoke-code-mock smoke --mock --code "$OUT/cb-code.bin"
$PY - "$OUT/smoke-code-mock.json" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
assert d["ok"] is True and d["code_source"] == "owner-file", d
assert d["code_count"] == 1, d
print("   mock smoke with owner --code file ok")
PYEOF

echo "== live /dev/apusys (optional, only if kernel driver present)"
if [ -c /dev/apusys ]; then
	echo "   /dev/apusys char device present on this host; skipping live writes in offline test"
else
	run_json hs-absent handshake --device-node /nonexistent/apusys
	$PY - "$OUT/hs-absent.json" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
assert d["ok"] is False and d["errno_name"] == "ENOENT", d
print("   no /dev/apusys here; live probing skipped (expected on this host)")
PYEOF
fi

echo "ALL TESTS PASSED"
