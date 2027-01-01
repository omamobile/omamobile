#!/bin/bash
# SPDX-License-Identifier: MIT
# on-device-validate.sh - opt-in validation for the oulu (MT6878) APU/MDLA
# bring-up. Run on the Omarchy device itself; no adb/fastboot/USB.
#
# Default: read-only checks only. No device node is opened, no memory is
# allocated, no command is submitted. Expected state is the T1/T2 post-probe
# state (drivers bound, APU left off, LK firmware/mblocks present). It also
# accepts an already-booted APU (T3+) and reports the handshake/channel state.
# Explicit opt-in stages:
#   --handshake   /dev/apusys BASIC/DEV/MEM/UTIL + nr0 probe; /dev/apuext HS
#   --mem         4 KiB MDW dma-buf ALLOC/mmap/MAP pattern test + UNMAP
#   --smoke       RV33/MDW handshake + dma-buf + 5-cmdbuf MDLA probe
#                 (add --code FILE for an owner-compiled MDLA code buffer)
#   --expect-booted  require powered/booted/handshake/rpmsg channels (T3+);
#                    fails/refuses live stages if not actually booted
#   --mock        use apu-mdw-client's in-process mock backend (offline test)
#   --plan        print the stage plan and exit without touching anything
#
# Output uses [PASS]/[FAIL]/[SKIP]/[INFO] markers and a RESULT line.
# JSON logs go to a temporary directory outside the repository.
set -u

HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
NPU_DIR=$(cd -- "$HERE/../.." && pwd)
ROOT=${NPU_VALIDATE_ROOT:-}
FW_LOADER=${NPU_FW_LOADER:-$NPU_DIR/firmware-tools/load_apusys_segments.py}
CLIENT=${NPU_CLIENT:-}

DO_HANDSHAKE=0
DO_MEM=0
DO_SMOKE=0
MOCK=0
PLAN=0
STRICT=0
EXPECT_BOOTED=0
TIMEOUT_MS=${NPU_TIMEOUT_MS:-5000}
SMOKE_CODE=""
FW_IMAGE=""
LOGDIR=""

usage() {
	cat <<'EOF'
usage: on-device-validate.sh [options]
  (no stage flag)        read-only sysfs/debugfs/devnode/firmware checks
  --handshake            live /dev/apusys handshake + /dev/apuext HS (opt-in)
  --mem                  live 4 KiB DMA-buf alloc/map/unmap test (opt-in)
  --smoke                RV33/MDW + DMA-buf + minimal MDLA command probe (opt-in)
  --code FILE            with --smoke: owner-compiled MDLA code buffer
  --expect-booted        require powered=yes booted=yes handshake=yes + rpmsg
  --fw-image PATH        validate this apusys.img as kernel-staged (inner
                         0x58901690 container) with firmware-tools loader
  --timeout-ms N         client poll/command timeout (default 5000)
  --log-dir DIR          directory for JSON logs (default mktemp)
  --mock                 offline test: client mock backend, missing files SKIP
  --plan                 print stage plan only
  --strict               treat SKIP as failure in the final result
  -h,--help              show this help
EOF
}

while [ $# -gt 0 ]; do
	case "$1" in
	--handshake) DO_HANDSHAKE=1 ;;
	--mem) DO_MEM=1 ;;
	--smoke) DO_SMOKE=1 ;;
	--expect-booted) EXPECT_BOOTED=1 ;;
	--mock) MOCK=1 ;;
	--plan) PLAN=1 ;;
	--strict) STRICT=1 ;;
	--code)
		[ $# -ge 2 ] || { echo "--code needs a path" >&2; exit 2; }
		SMOKE_CODE=$2; shift ;;
	--fw-image)
		[ $# -ge 2 ] || { echo "--fw-image needs a path" >&2; exit 2; }
		FW_IMAGE=$2; shift ;;
	--timeout-ms)
		[ $# -ge 2 ] || { echo "--timeout-ms needs a number" >&2; exit 2; }
		TIMEOUT_MS=$2; shift ;;
	--log-dir)
		[ $# -ge 2 ] || { echo "--log-dir needs a value" >&2; exit 2; }
		LOGDIR=$2; shift ;;
	-h|--help) usage; exit 0 ;;
	*) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
	esac
	shift
done

if [ -z "$CLIENT" ]; then
	if [ -x "$NPU_DIR/runtime/native/apu-mdw-client" ]; then
		CLIENT="$NPU_DIR/runtime/native/apu-mdw-client"
	elif command -v apu-mdw-client >/dev/null 2>&1; then
		CLIENT=$(command -v apu-mdw-client)
	elif [ -x ${HOME}/.cache/omamobile/npu-bringup/build/apu-mdw-client ]; then
		CLIENT=${HOME}/.cache/omamobile/npu-bringup/build/apu-mdw-client
	fi
fi

if [ "$PLAN" = 1 ]; then
	cat <<EOF
on-device-validate.sh plan (nothing executed)
  stage 0 (always, read-only):
    compatible /proc/device-tree/compatible (oulu/MT6878 identity)
    /dev/apusys, /dev/apuext char nodes (+ /dev/mdlactl info)
    debugfs mount check (mounted read-only if root; no hardware write)
    /sys/kernel/debug/apusys/{info,firmware}; /sys/kernel/debug/mdla/info;
      /sys/kernel/debug/aputop/status
    DT mblock nodes mediatek,apu_apusys-rv_secure / aee-coredump (LK fixup)
    rpmsg channels apu-mdw-rpmsg, mdla-tx-rpmsg, mdla-rx-rpmsg (post-T3)
    thermal zone apu; firmware check /lib/firmware/updates/mediatek/apusys.img
  stage 1 (opt-in --handshake, requires T3 booted):
    $CLIENT handshake --json; $CLIENT ext-hs
  stage 2 (opt-in --mem, requires T3 booted):
    $CLIENT mem --size 4096 --align 4096 --json
  stage 3 (opt-in --smoke, requires T3 booted):
    $CLIENT smoke --timeout-ms $TIMEOUT_MS [--code FILE] --json
EOF
	exit 0
fi

PASS=0
FAIL=0
SKIP=0
pass() { echo "[PASS] $*"; PASS=$((PASS + 1)); }
fail() { echo "[FAIL] $*"; FAIL=$((FAIL + 1)); }
skip() { echo "[SKIP] $*"; SKIP=$((SKIP + 1)); }
info() { echo "[INFO] $*"; }

rp() { printf '%s%s' "$ROOT" "$1"; }
has_python=0
command -v python3 >/dev/null 2>&1 && has_python=1

if [ -z "$LOGDIR" ]; then
	LOGDIR=$(mktemp -d "${TMPDIR:-/tmp}/oulu-npu-validate.XXXXXX")
fi
mkdir -p "$LOGDIR" || { echo "cannot create log dir $LOGDIR" >&2; exit 2; }
echo "[INFO] log dir: $LOGDIR"
[ "$MOCK" = 1 ] && echo "[INFO] mock mode: client stages use --mock; missing hardware files become SKIP"

# Host/rootfs check: debugfs is normally mounted by systemd; mount it only if
# missing and we are root (benign local mount; no APU hardware access).
if [ -z "$ROOT" ] && [ "$MOCK" != 1 ] && [ ! -d /sys/kernel/debug/apusys ]; then
	if [ "$(id -u)" = 0 ] && command -v mount >/dev/null 2>&1; then
		mkdir -p /sys/kernel/debug
		mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
	fi
fi

# ---------- stage 0: read-only checks ----------
compat_file=$(rp /proc/device-tree/compatible)
IDENTITY_OK=0
if [ -r "$compat_file" ]; then
	compat=$(tr '\0' ' ' <"$compat_file" 2>/dev/null)
	if printf '%s' "$compat" | grep -Eq 'motorola,oulu|mediatek,MT6878|mediatek,mt6878'; then
		pass "device.compatible: oulu/MT6878"
		IDENTITY_OK=1
	else
		fail "device.compatible: not oulu/MT6878 (got: $compat)"
	fi
elif [ "$MOCK" = 1 ]; then
	skip "device.compatible: missing under mock root"
	IDENTITY_OK=1
else
	fail "device.compatible: $compat_file not readable"
fi

for node in apusys apuext; do
	p=$(rp "/dev/$node")
	if [ -c "$p" ]; then
		mode=$(stat -c '%a %U:%G' "$p" 2>/dev/null || echo '?')
		pass "/dev/$node present char device ($mode)"
	elif [ -e "$p" ] && [ "$MOCK" = 1 ]; then
		pass "/dev/$node present (mock root regular file)"
	elif [ -e "$p" ]; then
		fail "/dev/$node is not a char device"
	elif [ "$MOCK" = 1 ]; then
		skip "/dev/$node missing under mock root"
	else
		fail "/dev/$node missing"
	fi
done
[ -e "$(rp /dev/mdlactl)" ] && info "/dev/mdlactl present (legacy validation/forwarding path)" || info "/dev/mdlactl absent (expected for stock microP)"

# DT base (also needed for the MDLA disabled-state expectation below)
dtbase=""
if [ -d "$(rp /sys/firmware/devicetree/base)" ]; then
	dtbase=$(rp /sys/firmware/devicetree/base)
elif [ -d "$(rp /proc/device-tree)" ]; then
	dtbase=$(rp /proc/device-tree)
fi
MDLA_DT_STATUS=""
MDLA_DISABLED=0
if [ -n "$dtbase" ]; then
	for p in "$dtbase/mdla/status" "$dtbase/soc/mdla/status"; do
		if [ -r "$p" ]; then
			MDLA_DT_STATUS=$(tr -d '\0' <"$p" 2>/dev/null)
			break
		fi
	done
	if [ "$MDLA_DT_STATUS" = disabled ]; then
		MDLA_DISABLED=1
		info "DT /mdla status=disabled (MDLA node disabled, expected on this split)"
	fi
fi

# debugfs apusys/info (read before rpmsg so booted state decides expectations)
BOOTED_STATE=unknown
apu_info=$(rp /sys/kernel/debug/apusys/info)
if [ -r "$apu_info" ]; then
	cat "$apu_info" >"$LOGDIR/apusys-info.txt" 2>/dev/null || true
	if grep -q '^powered: ' "$apu_info"; then
		state_line=$(head -1 "$apu_info")
		if grep -q '^powered: yes booted: yes' "$apu_info"; then
			BOOTED_STATE=yes
			pass "apusys: powered=yes booted=yes"
		elif grep -q '^powered: \(no\|yes\) booted: no' "$apu_info"; then
			BOOTED_STATE=no
			info "apusys: drivers probed, APU not booted yet ($state_line)"
		else
			fail "apusys: unexpected state line: $state_line"
		fi
	else
		fail "apusys/info unreadable or wrong driver: $(head -1 "$apu_info" 2>/dev/null)"
	fi
	if grep -Eq 'mdw: ready=yes handshake=yes rv_version=[0-9]+' "$apu_info"; then
		pass "apusys mdw: ready=yes handshake=yes ($(grep -m1 '^mdw:' "$apu_info"))"
	elif grep -q '^mdw: ' "$apu_info"; then
		if [ "$BOOTED_STATE" = yes ] || [ "$EXPECT_BOOTED" = 1 ] || [ "$MOCK" = 1 ] || \
		   [ $((DO_HANDSHAKE + DO_MEM + DO_SMOKE)) -gt 0 ]; then
			fail "apusys mdw handshake not ready ($(grep -m1 '^mdw:' "$apu_info"))"
		else
			info "apusys mdw: not ready yet (expected before T3 boot; $(grep -m1 '^mdw:' "$apu_info"))"
		fi
	else
		fail "apusys mdw line missing"
	fi
	if grep -Eq 'mblocks: secure=yes\([^)]*\) aee=yes\([^)]*\)' "$apu_info"; then
		pass "apusys mblocks: secure+aee present"
	else
		fail "apusys mblocks missing ($(grep -m1 '^mblocks:' "$apu_info" 2>/dev/null || echo missing))"
	fi
	if [ "$MDLA_DISABLED" = 1 ]; then
		if grep -q '^mdla: not probed' "$apu_info"; then
			info "apusys mdla: not probed (MDLA node disabled, expected on this split)"
		else
			info "apusys mdla (MDLA node disabled): $(grep -m1 '^mdla:' "$apu_info" 2>/dev/null || echo missing)"
		fi
	elif grep -Eq 'mdla: version=0x68780305 cores=[0-9]+ rpmsg_ready=yes' "$apu_info"; then
		pass "apusys mdla: version=0x68780305 rpmsg_ready=yes"
	elif grep -Eq 'mdla: version=0x68780305 cores=[0-9]+ rpmsg_ready=no' "$apu_info"; then
		if [ "$BOOTED_STATE" = yes ] || [ "$EXPECT_BOOTED" = 1 ]; then
			fail "apusys mdla rpmsg_ready=no after boot"
		else
			pass "apusys mdla: version=0x68780305 (rpmsg pending T3 boot)"
		fi
	elif grep -q '^mdla: not probed' "$apu_info"; then
		fail "apusys mdla: not probed"
	else
		fail "apusys mdla info mismatch ($(grep -m1 '^mdla:' "$apu_info" 2>/dev/null || echo missing))"
	fi
else
	if [ "$MOCK" = 1 ] || [ ! -d "$(rp /sys/kernel/debug)" ]; then
		skip "debugfs apusys/info not available (mount debugfs to check firmware handshake)"
	else
		fail "debugfs apusys/info missing: driver not probed or wrong path"
	fi
fi

if [ "$BOOTED_STATE" = yes ] || [ "$EXPECT_BOOTED" = 1 ] || [ "$MOCK" = 1 ]; then
	NEED_BOOTED=1
else
	NEED_BOOTED=0
fi

# rpmsg channels (present only after RV33 firmware boots and announces NS)
rpdir=$(rp /sys/bus/rpmsg/devices)
if [ -d "$rpdir" ]; then
	rpnames=$(find "$rpdir" -maxdepth 2 -type f -name name -exec sh -c 'for f; do cat "$f"; echo; done' _ {} + 2>/dev/null)
	rpdirs=$(find "$rpdir" -mindepth 1 -maxdepth 1 -type d -printf '%f\n' 2>/dev/null)
	rpall="$rpnames
$rpdirs"
	check_rpmsg() { # label regex
		if printf '%s\n' "$rpall" | grep -Eq "(^|[^a-z0-9_-])$2([^a-z0-9_-]|$)"; then
			pass "rpmsg channel $1 present"
		elif [ "$NEED_BOOTED" = 1 ]; then
			fail "rpmsg channel $1 missing"
		else
			skip "rpmsg channel $1 not present yet (expected before T3 boot)"
		fi
	}
	check_rpmsg apu-mdw-rpmsg 'apu-mdw-rpmsg|apu-mdw'
	check_rpmsg mdla-tx-rpmsg 'mdla-tx-rpmsg|apu-mdla-tx'
	check_rpmsg mdla-rx-rpmsg 'mdla-rx-rpmsg|apu-mdla-rx'
elif [ "$MOCK" = 1 ]; then
	skip "rpmsg sysfs directory missing under mock root"
else
	fail "rpmsg sysfs directory $rpdir missing"
fi

# DT mblock nodes (LK fixup; present once LK loads the apusys partition)
if [ -n "$dtbase" ] && [ "$has_python" = 1 ]; then
	mb=$(python3 - "$dtbase" <<'PY'
import os, sys
root = sys.argv[1]
want = {b"mediatek,apu_apusys-rv_secure": "secure",
        b"mediatek,apu_apusys-rv_aee-coredump": "aee"}
found = []
for dirpath, dirnames, filenames in os.walk(root):
    if "compatible" in filenames:
        try:
            data = open(os.path.join(dirpath, "compatible"), "rb").read()
        except OSError:
            continue
        vals = [x for x in data.split(b"\0") if x]
        for w, name in want.items():
            if w in vals:
                found.append(name)
print(" ".join(sorted(set(found))))
PY
)
	if printf '%s' "$mb" | grep -qw secure; then pass "DT mblock mediatek,apu_apusys-rv_secure present"; else fail "DT mblock mediatek,apu_apusys-rv_secure missing"; fi
	if printf '%s' "$mb" | grep -qw aee; then pass "DT mblock mediatek,apu_apusys-rv_aee-coredump present"; else fail "DT mblock mediatek,apu_apusys-rv_aee-coredump missing"; fi
elif [ -n "$dtbase" ]; then
	info "python3 unavailable; skipping mblock DT scan"
else
	[ "$MOCK" = 1 ] && skip "device-tree base missing under mock root" || fail "device-tree base not readable"
fi

# aputop status (read-only power state)
aputop_info=$(rp /sys/kernel/debug/aputop/status)
if [ -r "$aputop_info" ]; then
	cat "$aputop_info" >"$LOGDIR/aputop-status.txt" 2>/dev/null || true
	if grep -Eq '^powered: (yes|no)$' "$aputop_info"; then
		pass "aputop: $(head -1 "$aputop_info") ($(grep -m1 '^last_smc_op:' "$aputop_info"))"
	else
		fail "aputop/status malformed"
	fi
	if grep -Eq '^vapu: (claimed|absent) vcore: (claimed|absent) vsram: (claimed|absent)' "$aputop_info"; then
		pass "aputop supplies: optional (absent tolerated by int4 P0 fix)"
	fi
elif [ "$MOCK" = 1 ] || [ ! -d "$(rp /sys/kernel/debug)" ]; then
	skip "debugfs aputop/status not available under mock root"
else
	fail "debugfs aputop/status missing: apu_top probe failed?"
fi

apu_fwdbg=$(rp /sys/kernel/debug/apusys/firmware)
if [ -r "$apu_fwdbg" ]; then
	cat "$apu_fwdbg" >"$LOGDIR/apusys-firmware.txt" 2>/dev/null || true
	if grep -q 'no validated staged firmware' "$apu_fwdbg"; then
		info "kernel staged firmware validator: no staged apusys.img (LK preload still expected)"
	elif grep -Eq 'magic 0x58901690 segments [1-9]' "$apu_fwdbg"; then
		pass "kernel staged firmware: $(head -1 "$apu_fwdbg")"
	else
		fail "kernel staged firmware debugfs unexpected: $(head -1 "$apu_fwdbg")"
	fi
fi

mdla_info=$(rp /sys/kernel/debug/mdla/info)
if [ -r "$mdla_info" ]; then
	cat "$mdla_info" >"$LOGDIR/mdla-info.txt" 2>/dev/null || true
	if grep -Eq '^version: 0x68780305 cores: [0-9]+ boot_method: secure-default' "$mdla_info"; then
		pass "mdla: version 0x68780305 secure-default ($(head -1 "$mdla_info"))"
	else
		fail "mdla: expected secure-default path ($(head -1 "$mdla_info"))"
	fi
	if [ "$NEED_BOOTED" = 1 ]; then
		if grep -Eq '^tx_rpmsg: ready rx_rpmsg: ready' "$mdla_info"; then
			pass "mdla rpmsg: tx+rx ready"
		else
			fail "mdla rpmsg not ready ($(grep -m1 '^tx_rpmsg:' "$mdla_info" 2>/dev/null || echo missing))"
		fi
	else
		if grep -Eq '^tx_rpmsg: absent rx_rpmsg: absent' "$mdla_info"; then
			pass "mdla rpmsg: absent before T3 boot (expected)"
		else
			info "mdla rpmsg state: $(grep -m1 '^tx_rpmsg:' "$mdla_info" 2>/dev/null)"
		fi
	fi
	if grep -q 'cfg0: .*cfg1: .*valid: no' "$mdla_info" && \
	   grep -q 'secure_info default; BOOT/MAIN IPIs skipped' "$mdla_info"; then
		pass "mdla cfg0/cfg1 secure-default (valid=no, BOOT/MAIN skipped)"
	else
		fail "mdla cfg staging not secure-default (unexpected cfg buffers: $(grep -m1 '^cfg0:' "$mdla_info" 2>/dev/null))"
	fi
	if grep -Eq 'mdw: ready=(yes|no) handshake=(yes|no) rv_version=[0-9]+ dev_mask=0x[0-9a-fA-F]+' "$mdla_info"; then
		if [ "$NEED_BOOTED" = 1 ]; then
			if grep -Eq 'mdw: ready=yes handshake=yes rv_version=[0-9]+' "$mdla_info"; then
				pass "mdla sees mdw ready/handshake"
			else
				fail "mdla sees mdw not ready"
			fi
		else
			pass "mdla sees mdw state ($(grep -m1 '^mdw:' "$mdla_info"))"
		fi
	else
		fail "mdla mdw line malformed"
	fi
elif [ "$MDLA_DISABLED" = 1 ]; then
	info "debugfs mdla/info not available (MDLA node disabled, expected on this split)"
elif [ -d "$(rp /sys/kernel/debug)" ] && [ "$MOCK" != 1 ]; then
	fail "debugfs mdla/info missing"
else
	[ "$MOCK" = 1 ] && skip "debugfs mdla/info missing under mock root"
fi

# staged firmware image on disk (optional on initramfs, present on owner rootfs)
fw=""
if [ -n "$FW_IMAGE" ]; then
	fw=$FW_IMAGE
else
	for cand in /lib/firmware/updates/mediatek/apusys.img /lib/firmware/mediatek/apusys.img; do
		if [ -r "$(rp "$cand")" ]; then fw=$(rp "$cand"); break; fi
	done
fi
if [ -n "$FW_IMAGE" ] && [ ! -r "$fw" ]; then
	fail "firmware image not readable: $fw"
elif [ -n "$fw" ] && [ -r "$fw" ]; then
	if [ -f "$FW_LOADER" ] && [ "$has_python" = 1 ]; then
		if python3 "$FW_LOADER" "$fw" --check --kernel-staged >"$LOGDIR/fw-check.json" 2>"$LOGDIR/fw-check.err"; then
			pass "firmware image validated as kernel-staged ($fw)"
		else
			fail "firmware image invalid: $(head -c 200 "$LOGDIR/fw-check.json" 2>/dev/null)"
		fi
	else
		info "staged firmware present ($fw) but loader/python3 unavailable"
	fi
elif [ -n "$FW_IMAGE" ]; then
	:
else
	skip "no staged /lib/firmware/updates/mediatek/apusys.img (LK-preloaded firmware is the default path)"
fi
for cfg in mdla_v3_5_cfg0.bin mdla_v3_5_cfg1.bin; do
	[ -r "$(rp /lib/firmware/updates/mediatek/$cfg)" ] && info "owner-staged $cfg present" || true
done

# thermal zone apu (read-only)
if [ -n "$ROOT" ]; then tzglob="$ROOT/sys/class/thermal/thermal_zone*/type"; else tzglob="/sys/class/thermal/thermal_zone*/type"; fi
tz_found=0
for t in $tzglob; do
	[ -r "$t" ] || continue
	if [ "$(cat "$t" 2>/dev/null)" = apu ]; then
		tz_found=1
		tempf=${t%type}temp
		if [ -r "$tempf" ]; then
			temp=$(cat "$tempf" 2>/dev/null)
			if [ -n "$temp" ] && [ "$temp" -ge 119000 ] 2>/dev/null; then
				fail "thermal apu too hot: ${temp} mC (>=119000)"
			else
				pass "thermal apu readable: ${temp} mC"
			fi
		fi
	fi
done
[ "$tz_found" = 0 ] && { [ "$MOCK" = 1 ] && skip "thermal zone apu not found under mock root" || info "thermal zone apu not found"; }

# ---------- opt-in live stages ----------
MOCK_FLAG=()
[ "$MOCK" = 1 ] && MOCK_FLAG=(--mock)
NEED_CLIENT=$((DO_HANDSHAKE + DO_MEM + DO_SMOKE))
REFUSE_LIVE=0

if [ "$NEED_CLIENT" -gt 0 ]; then
	if [ "$MOCK" != 1 ]; then
		if [ "$IDENTITY_OK" != 1 ]; then
			fail "refusing live ioctl stages: device identity is not oulu/MT6878"
			REFUSE_LIVE=1
		fi
		if [ "$BOOTED_STATE" != yes ]; then
			if [ "$EXPECT_BOOTED" = 1 ]; then
				fail "refusing live ioctl stages: --expect-booted requires powered=yes booted=yes (state: $BOOTED_STATE)"
			else
				fail "live ioctl stages need a booted APU (state: $BOOTED_STATE; run apu_ctl boot start T3 first)"
			fi
			REFUSE_LIVE=1
		fi
		if [ "$FAIL" -gt 0 ]; then
			fail "refusing live ioctl stages: read-only readiness checks failed ($FAIL failures)"
			REFUSE_LIVE=1
		fi
	fi
	if [ -z "$CLIENT" ] || [ ! -x "$CLIENT" ]; then
		fail "apu-mdw-client not found/executable (build with: make -C $NPU_DIR/runtime/native OUT=${HOME}/.cache/omamobile/npu-bringup/build)"
		CLIENT=""
		REFUSE_LIVE=1
	fi
fi
if [ "$REFUSE_LIVE" = 1 ]; then
	DO_HANDSHAKE=0
	DO_MEM=0
	DO_SMOKE=0
	NEED_CLIENT=0
	CLIENT=""
fi

if [ "$DO_HANDSHAKE" = 1 ] && [ "$NEED_CLIENT" -gt 0 ] && [ -n "$CLIENT" ]; then
	if [ "$FAIL" -eq 0 ]; then
		log="$LOGDIR/handshake.json"
		hs_ok=0
		if timeout "$((TIMEOUT_MS / 1000 + 15))" "$CLIENT" handshake "${MOCK_FLAG[@]}" --json >"$log" 2>"$LOGDIR/handshake.err"; then
			pass "apusys handshake ioctl: BASIC/DEV/MEM/UTIL (log $log)"
			hs_ok=1
		else
			fail "apusys handshake ioctl failed (log $log): $(tail -c 300 "$LOGDIR/handshake.err" 2>/dev/null)"
		fi
		if [ "$hs_ok" = 1 ] && [ "$has_python" = 1 ] && [ -s "$log" ]; then
			if python3 - "$log" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
assert d.get("ok") is True
assert d["basic"]["version"] >= 4
assert int(d["basic"]["dev_bitmask"], 16) & (1 << 2)
assert d.get("probe_nr0_expected_enotty") is True
PY
			then
				pass "handshake content: version>=4, MDLA bit2, nr0 probe ENOTTY"
			else
				fail "handshake content mismatch (see $log)"
			fi
		fi
		if [ "$FAIL" -eq 0 ]; then
			extlog="$LOGDIR/ext-hs.json"
			if timeout 15 "$CLIENT" ext-hs "${MOCK_FLAG[@]}" --json >"$extlog" 2>"$LOGDIR/ext-hs.err"; then
				pass "/dev/apuext HS ioctl: version 4"
			else
				fail "/dev/apuext HS ioctl failed (log $extlog)"
			fi
		fi
	fi
fi

if [ "$DO_MEM" = 1 ] && [ "$NEED_CLIENT" -gt 0 ] && [ -n "$CLIENT" ]; then
	if [ "$FAIL" -eq 0 ]; then
		log="$LOGDIR/mem.json"
		if timeout "$((TIMEOUT_MS / 1000 + 15))" "$CLIENT" mem "${MOCK_FLAG[@]}" --type main --size 4096 --align 4096 --map-flags 2 --json >"$log" 2>"$LOGDIR/mem.err"; then
			pass "MDW memory: ALLOC/mmap/MAP(32-bit)/pattern/UNMAP"
		else
			fail "MDW memory test failed (log $log)"
		fi
	fi
fi

if [ "$DO_SMOKE" = 1 ] && [ "$NEED_CLIENT" -gt 0 ] && [ -n "$CLIENT" ]; then
	if [ "$FAIL" -eq 0 ]; then
		log="$LOGDIR/smoke.json"
		args=(smoke "${MOCK_FLAG[@]}" --map-flags 2 --timeout-ms "$TIMEOUT_MS" --json)
		[ -n "$SMOKE_CODE" ] && args+=(--code "$SMOKE_CODE")
		if timeout "$((TIMEOUT_MS / 1000 + 20))" "$CLIENT" "${args[@]}" >"$log" 2>"$LOGDIR/smoke.err"; then
			pass "MDLA/RV33 smoke: handshake + mem + cmd + poll + exec_info"
		else
			fail "MDLA/RV33 smoke failed (log $log)"
		fi
		if [ "$has_python" = 1 ] && [ -s "$log" ]; then
			python3 - "$log" <<'PY'
import json, sys
try:
    d = json.load(open(sys.argv[1]))
except Exception as e:
    print("[FAIL] smoke JSON unreadable: %s" % e)
    raise SystemExit
st = d.get("stages", {})
for k, v in st.items():
    print("[%s] smoke stage %s" % ("PASS" if v else "FAIL", k))
if not d.get("ok"):
    print("[INFO] smoke cmd_ioctl_ret=%s cmd_ret=%s subcmd_ret=%s" % (
        d.get("cmd_ioctl_ret"), d.get("cmd_ret"), d.get("subcmd_ret")))
    if d.get("hint"):
        print("[INFO] hint: %s" % d["hint"])
PY
		fi
	fi
fi

echo "SUMMARY: pass=$PASS fail=$FAIL skip=$SKIP"
if [ "$FAIL" -gt 0 ]; then
	echo "RESULT: FAIL"
	exit 1
fi
if [ "$STRICT" = 1 ] && [ "$SKIP" -gt 0 ]; then
	echo "RESULT: FAIL (strict: $SKIP skipped)"
	exit 1
fi
echo "RESULT: PASS"
exit 0
