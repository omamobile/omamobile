#!/bin/sh
# SPDX-License-Identifier: MIT
# npu-stream-validate.sh - safe opt-in NPU validation for the streaming
# initramfs (busybox/ash, no python/bash needed) and for the owner rootfs.
#
# Default is read-only: identity, DT node status, /dev nodes, debugfs
# apusys/mdla/aputop state, LK mblocks, firmware file presence/hash, dmesg
# markers. No device node is opened and nothing is powered.
#
# Explicit opt-in stages (each one sends hardware traffic; stop on first FAIL):
#   --power      T2: apu_ctl power on -> checks -> power off
#   --boot       T3: apu_ctl boot start (ONE-SHOT ATF SMC; reboot to retry)
#   --handshake  T4: static apu-mdw-client handshake + /dev/apuext HS
#   --mem        T4: 4 KiB MAIN ALLOC/mmap/MAP/UNMAP pattern test
#   --smoke      T5: RV33/MDW + 5-cmdbuf MDLA command-path probe
#   --fw-load    validate /lib/firmware/updates/mediatek/apusys.img via
#                APU_IOC_FW_LOAD (diagnostic only; never uploads firmware)
#   --log-dir D  directory for logs (default /run/omamobile-npu/logs)
#   --client F   apu-mdw-client path (default /usr/bin/apu-mdw-client, then PATH)
#   --ctl F      external apu_ctl path (not shipped by the package; default
#                /usr/local/bin/apu_ctl, then PATH)
#   --strict     treat SKIP as failure
#   --plan       print the stage plan only
#
# Run as root on the phone. Never writes partitions, firmware, RPMB or NV.
set -u

ROOT=${NPU_VALIDATE_ROOT:-}
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ -n "${NPU_CLIENT:-}" ]; then
	CLIENT=$NPU_CLIENT
elif [ -x /usr/bin/apu-mdw-client ]; then
	CLIENT=/usr/bin/apu-mdw-client
elif command -v apu-mdw-client >/dev/null 2>&1; then
	CLIENT=$(command -v apu-mdw-client)
else
	CLIENT=/usr/bin/apu-mdw-client
fi
if [ -n "${NPU_CTL:-}" ]; then
	CTL=$NPU_CTL
elif [ -x /usr/local/bin/apu_ctl ]; then
	CTL=/usr/local/bin/apu_ctl
elif command -v apu_ctl >/dev/null 2>&1; then
	CTL=$(command -v apu_ctl)
else
	CTL=/usr/local/bin/apu_ctl
fi
LOGDIR=${NPU_LOG_DIR:-}
STRICT=0
PLAN=0
DO_POWER=0
DO_BOOT=0
DO_HANDSHAKE=0
DO_MEM=0
DO_SMOKE=0
DO_FWLOAD=0
FW_SHA=70da4887efc0adc5aa40c2f6c4dcbb2fcdcaaa2bfcff34ba17ec49b38dd37bb4
FW_SIZE=1181632

usage() {
	cat <<'EOF'
usage: npu-stream-validate.sh [options]
  (no stage flag)   read-only NPU probe checks
  --power           T2 apu_ctl power on/off (opt-in, hardware SMC/register traffic)
  --boot            T3 apu_ctl boot start (opt-in, ATF one-shot; reboot to retry)
  --handshake       T4 /dev/apusys handshake + /dev/apuext HS (needs T3 boot)
  --mem             T4 MDW HOME/ALLOC/mmap/MAP/UNMAP test (needs T3 boot)
  --smoke           T5 MDLA/RV33 5-cmdbuf command-path probe (needs T3 boot)
  --fw-load         kernel APU_IOC_FW_LOAD on /lib/firmware/updates/mediatek/apusys.img
  --log-dir DIR     log directory (default /run/omamobile-npu/logs)
  --client FILE     apu-mdw-client path (default /usr/bin/apu-mdw-client or PATH)
  --ctl FILE        external apu_ctl path (not shipped; default /usr/local/bin/apu_ctl or PATH)
  --plan            print the stage plan only
  --strict          treat SKIP as failure
  -h,--help         this help
EOF
}

while [ $# -gt 0 ]; do
	case "$1" in
	--power) DO_POWER=1 ;;
	--boot) DO_BOOT=1 ;;
	--handshake) DO_HANDSHAKE=1 ;;
	--mem) DO_MEM=1 ;;
	--smoke) DO_SMOKE=1 ;;
	--fw-load) DO_FWLOAD=1 ;;
	--log-dir)
		[ $# -ge 2 ] || { echo "--log-dir needs a value" >&2; exit 2; }
		LOGDIR=$2; shift ;;
	--client)
		[ $# -ge 2 ] || { echo "--client needs a value" >&2; exit 2; }
		CLIENT=$2; shift ;;
	--ctl)
		[ $# -ge 2 ] || { echo "--ctl needs a value" >&2; exit 2; }
		CTL=$2; shift ;;
	--strict) STRICT=1 ;;
	--plan) PLAN=1 ;;
	-h|--help) usage; exit 0 ;;
	*) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
	esac
	shift
done

if [ -z "$LOGDIR" ]; then
	if [ -n "$ROOT" ]; then
		LOGDIR="$ROOT/run/omamobile-npu/logs"
	else
		LOGDIR=/run/omamobile-npu/logs
	fi
fi

if [ "$PLAN" = 1 ]; then
	cat <<EOF
npu-stream-validate.sh plan (nothing executed)
  T0/T1 read-only: identity, DT node statuses, /dev/apusys /dev/apuext
    /dev/mdlactl, mblocks secure+aee, debugfs apusys/info + firmware,
    mdla/info (secure-default, valid=no), aputop/status, firmware hash,
    dmesg probe markers/error scan
  opt-in flags (in this order):
    --power     T2 apu_ctl power on / off (non-one-shot PWR_RCX SMC)
    --boot      T3 apu_ctl boot start (ONE-SHOT ATF SMC 7,30,9,10,11)
    --fw-load   APU_IOC_FW_LOAD diagnostic (rootfs firmware file)
    --handshake T4 client handshake + ext-hs
    --mem       T4 client mem ALLOC/mmap/MAP/UNMAP
    --smoke     T5 client smoke (5-cmdbuf MDLA command probe)
  logs -> $LOGDIR
EOF
	exit 0
fi

[ -z "$ROOT" ] || [ -d "$ROOT" ] || { echo "bad NPU_VALIDATE_ROOT" >&2; exit 2; }
mkdir -p "$LOGDIR" 2>/dev/null || { echo "cannot create log dir $LOGDIR" >&2; exit 2; }

PASS=0; FAIL=0; SKIP=0
pass() { echo "[PASS] $*"; PASS=$((PASS + 1)); }
fail() { echo "[FAIL] $*"; FAIL=$((FAIL + 1)); }
skip() { echo "[SKIP] $*"; SKIP=$((SKIP + 1)); }
info() { echo "[INFO] $*"; }
rp() { printf '%s%s' "$ROOT" "$1"; }
save() { # name reads stdin to log
	cat > "$LOGDIR/$1"
}

# Mount debugfs if needed (local, read-only use; no APU register access).
if [ -z "$ROOT" ] && [ ! -r /sys/kernel/debug/apusys/info ]; then
	if [ "$(id -u)" = 0 ] && command -v mount >/dev/null 2>&1; then
		mkdir -p /sys/kernel/debug
		mountpoint -q /sys/kernel/debug 2>/dev/null || \
			mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
	fi
fi
DEBUGFS=0
[ -d "$(rp /sys/kernel/debug)" ] && DEBUGFS=1

# ---------- T0/T1: read-only ----------
compat_f=$(rp /proc/device-tree/compatible)
IDENTITY_OK=0
if [ -r "$compat_f" ]; then
	compat=$(cat "$compat_f" 2>/dev/null | tr '\0' ' ')
	case "$compat" in
	*motorola,oulu*|*mediatek,MT6878*|*mediatek,mt6878*)
		pass "device.compatible: oulu/MT6878" ; IDENTITY_OK=1 ;;
	*) fail "device.compatible: not oulu/MT6878 ($compat)" ;;
	esac
elif [ -n "$ROOT" ]; then
	skip "device.compatible: missing under fake root"; IDENTITY_OK=1
else
	fail "device.compatible: not readable"
fi

for n in apusys apuext; do
	p=$(rp "/dev/$n")
	if [ -c "$p" ]; then pass "/dev/$n char device present"
	elif [ -e "$p" ] && [ -n "$ROOT" ]; then pass "/dev/$n present (fake root)"
	elif [ -e "$p" ]; then fail "/dev/$n not a char device"
	else fail "/dev/$n missing"; fi
done
[ -e "$(rp /dev/mdlactl)" ] && info "/dev/mdlactl present" || info "/dev/mdlactl absent"

dt=$(rp /proc/device-tree)
[ -d "$dt" ] || dt=$(rp /sys/firmware/devicetree/base)
rdprop() { # path prop
	f=$1/prop; [ -f "$f" ] || f=$1/$2
	[ -r "$f" ] && cat "$f" 2>/dev/null | tr -d '\0'
}
check_dt_okay() { # path label
	v=$(cat "$dt/$1/status" 2>/dev/null | tr -d '\0')
	if [ "$v" = "okay" ]; then pass "DT /$1 status=okay"; else fail "DT /$1 status='${v:-missing}'"; fi
}
MDLA_DISABLED=0
MDLA_DT_STATUS=""
for mdla_status_path in "$dt/mdla/status" "$dt/soc/mdla/status"; do
	if [ -r "$mdla_status_path" ]; then
		MDLA_DT_STATUS=$(tr -d '\0' <"$mdla_status_path" 2>/dev/null)
		break
	fi
done
check_dt_okay apusys-rv@190e1000
check_dt_okay soc/apusys-rv@190e1000
check_dt_okay soc/apu-top@1c000000
check_dt_okay soc/iommu@19010000
if [ "$MDLA_DT_STATUS" = "disabled" ]; then
	MDLA_DISABLED=1
	info "DT /mdla status=disabled (MDLA node disabled, expected on this split)"
else
	check_dt_okay mdla
fi

# LK mblocks
if [ -d "$dt" ]; then
	dtcompat=$(find "$dt" -name compatible -exec cat {} \; 2>/dev/null | tr '\0' '\n')
	printf '%s\n' "$dtcompat" | grep -qx 'mediatek,apu_apusys-rv_secure' &&
		pass "DT mblock mediatek,apu_apusys-rv_secure present" ||
		fail "DT mblock mediatek,apu_apusys-rv_secure missing"
	printf '%s\n' "$dtcompat" | grep -qx 'mediatek,apu_apusys-rv_aee-coredump' &&
		pass "DT mblock mediatek,apu_apusys-rv_aee-coredump present" ||
		fail "DT mblock mediatek,apu_apusys-rv_aee-coredump missing"
else
	[ -n "$ROOT" ] && skip "device-tree missing under fake root" || fail "device-tree not readable"
fi

# Debugfs apusys/info
BOOTED_STATE=unknown
apu_info=$(rp /sys/kernel/debug/apusys/info)
if [ -r "$apu_info" ]; then
	cat "$apu_info" | save apusys-info.txt
	if grep -q '^powered: yes booted: yes' "$apu_info"; then
		BOOTED_STATE=yes; pass "apusys: powered=yes booted=yes"
	elif grep -q '^powered: \(no\|yes\) booted: no' "$apu_info"; then
		BOOTED_STATE=no
		info "apusys: probed, not booted yet ($(head -1 "$apu_info"))"
	else
		fail "apusys/info unexpected state: $(head -1 "$apu_info")"
	fi
	if grep -Eq 'mblocks: secure=yes\([^)]*\) aee=yes\([^)]*\)' "$apu_info"; then
		pass "apusys mblocks: secure+aee yes"
	else
		fail "apusys mblocks missing ($(grep -m1 '^mblocks:' "$apu_info" 2>/dev/null))"
	fi
	if [ "$BOOTED_STATE" = yes ]; then
		if grep -Eq 'mdw: ready=yes handshake=yes rv_version=[0-9]+' "$apu_info"; then
			pass "apusys mdw: ready=yes handshake=yes ($(grep -m1 '^mdw:' "$apu_info"))"
		else
			fail "apusys mdw not ready after boot ($(grep -m1 '^mdw:' "$apu_info"))"
		fi
		if [ "$MDLA_DISABLED" = 1 ]; then
			if grep -q '^mdla: not probed' "$apu_info"; then
				info "apusys mdla: not probed (MDLA node disabled, expected on this split)"
			else
				info "apusys mdla (MDLA node disabled): $(grep -m1 '^mdla:' "$apu_info" 2>/dev/null || echo missing)"
			fi
		elif grep -Eq 'mdla: version=0x68780305 cores=[0-9]+ rpmsg_ready=yes' "$apu_info"; then
			pass "apusys mdla: version=0x68780305 rpmsg_ready=yes"
		else
			fail "apusys mdla rpmsg not ready"
		fi
	else
		info "apusys mdw: $(grep -m1 '^mdw:' "$apu_info" 2>/dev/null)"
		if [ "$MDLA_DISABLED" = 1 ]; then
			if grep -q '^mdla: not probed' "$apu_info"; then
				info "apusys mdla: not probed (MDLA node disabled, expected on this split)"
			else
				info "apusys mdla (MDLA node disabled): $(grep -m1 '^mdla:' "$apu_info" 2>/dev/null || echo missing)"
			fi
		else
			info "apusys mdla: $(grep -m1 '^mdla:' "$apu_info" 2>/dev/null)"
		fi
	fi
elif [ -n "$ROOT" ] || [ "$DEBUGFS" = 0 ]; then
	skip "debugfs apusys/info not available"
else
	fail "debugfs apusys/info missing (driver not probed?)"
fi

# aputop/status
aputop=$(rp /sys/kernel/debug/aputop/status)
if [ -r "$aputop" ]; then
	cat "$aputop" | save aputop-status.txt
	grep -Eq '^powered: (yes|no)$' "$aputop" &&
		pass "aputop: $(head -1 "$aputop")" || fail "aputop/status malformed"
	grep -Eq '^vapu: (claimed|absent) vcore: (claimed|absent) vsram: (claimed|absent)' "$aputop" &&
		pass "aputop optional supplies absent/claimed"
elif [ -n "$ROOT" ] || [ "$DEBUGFS" = 0 ]; then
	skip "debugfs aputop/status not available"
else
	fail "debugfs aputop/status missing (apu_top probe failed?)"
fi

# mdla/info
mdla_info=$(rp /sys/kernel/debug/mdla/info)
if [ -r "$mdla_info" ]; then
	cat "$mdla_info" | save mdla-info.txt
	grep -Eq '^version: 0x68780305 cores: [0-9]+ boot_method: secure-default' "$mdla_info" &&
		pass "mdla: version 0x68780305 secure-default" ||
		fail "mdla: not secure-default ($(head -1 "$mdla_info"))"
	grep -q 'cfg0: .*cfg1: .*valid: no' "$mdla_info" &&
		grep -q 'secure_info default; BOOT/MAIN IPIs skipped' "$mdla_info" &&
		pass "mdla cfg secure-default (valid=no, BOOT/MAIN skipped)" ||
		fail "mdla cfg not secure-default ($(grep -m1 '^cfg0:' "$mdla_info" 2>/dev/null))"
	if [ "$BOOTED_STATE" = yes ]; then
		grep -Eq '^tx_rpmsg: ready rx_rpmsg: ready' "$mdla_info" &&
			pass "mdla rpmsg tx+rx ready" || fail "mdla rpmsg not ready"
		grep -Eq 'mdw: ready=yes handshake=yes rv_version=[0-9]+' "$mdla_info" &&
			pass "mdla sees mdw ready/handshake" || fail "mdla does not see mdw handshake"
	else
		grep -Eq '^tx_rpmsg: absent rx_rpmsg: absent' "$mdla_info" &&
			pass "mdla rpmsg absent before boot (expected)" ||
			info "mdla rpmsg: $(grep -m1 '^tx_rpmsg:' "$mdla_info")"
	fi
elif [ "$MDLA_DISABLED" = 1 ]; then
	info "debugfs mdla/info not available (MDLA node disabled, expected on this split)"
elif [ -n "$ROOT" ] || [ "$DEBUGFS" = 0 ]; then
	skip "debugfs mdla/info not available"
else
	fail "debugfs mdla/info missing"
fi

# rpmsg channels only expected after T3 boot
rpdir=$(rp /sys/bus/rpmsg/devices)
if [ -d "$rpdir" ]; then
	rpall=$(find "$rpdir" -maxdepth 2 -type f -name name -exec cat {} \; 2>/dev/null)
	for d in "$rpdir"/*; do
		[ -d "$d" ] && rpall="$rpall
${d##*/}"
	done
	for spec in "apu-mdw-rpmsg:apu-mdw-rpmsg|apu-mdw" "mdla-tx-rpmsg:mdla-tx-rpmsg|apu-mdla-tx" "mdla-rx-rpmsg:mdla-rx-rpmsg|apu-mdla-rx"; do
		label=${spec%%:*}; pat=${spec#*:}
		if printf '%s\n' "$rpall" | grep -Eq "$pat"; then
			pass "rpmsg channel $label present"
		elif [ "$BOOTED_STATE" = yes ]; then
			fail "rpmsg channel $label missing after boot"
		else
			skip "rpmsg channel $label pending (not booted)"
		fi
	done
elif [ -n "$ROOT" ]; then
	skip "rpmsg sysfs missing under fake root"
else
	fail "rpmsg sysfs directory missing"
fi

# firmware file presence/hash (rootfs has it; initramfs usually does not)
fw=""
for cand in /lib/firmware/updates/mediatek/apusys.img /lib/firmware/mediatek/apusys.img; do
	if [ -r "$(rp "$cand")" ]; then fw=$(rp "$cand"); break; fi
done
if [ -n "$fw" ]; then
	sz=$(wc -c < "$fw" | tr -d ' ')
	sh=$(sha256sum "$fw" | awk '{print $1}')
	if [ "$sz" = "$FW_SIZE" ] && [ "$sh" = "$FW_SHA" ]; then
		pass "firmware $fw size=$sz sha256=${sh%????????????????????????????????}"
	else
		fail "firmware $fw unexpected size=$sz sha256=$sh"
	fi
else
	if [ "$DO_FWLOAD" = 1 ]; then
		fail "firmware file missing (/lib/firmware/updates/mediatek/apusys.img)"
	else
		skip "no staged apusys.img (expected on streaming initramfs; LK preload path)"
	fi
fi

# dmesg probe markers / errors (live dmesg, or NPU_VALIDATE_DMESG fixture
# file for offline tests)
dm=""
dmesg_src=${NPU_VALIDATE_DMESG:-}
if [ -n "$dmesg_src" ] && [ -r "$dmesg_src" ]; then
	if cp "$dmesg_src" "$LOGDIR/dmesg-boot.txt"; then
		dm=$LOGDIR/dmesg-boot.txt
	fi
elif [ -z "$ROOT" ] && command -v dmesg >/dev/null 2>&1 && dmesg >/dev/null 2>&1; then
	dmesg > "$LOGDIR/dmesg-boot.txt"
	dm=$LOGDIR/dmesg-boot.txt
fi
if [ -n "$dm" ]; then
	grep -q 'APU top mapped (13 windows)' "$dm" &&
		pass "dmesg: APU top mapped (13 windows)" || fail "dmesg: APU top probe marker missing"
	grep -q 'APU RV33 probed (left off; firmware LK-preloaded)' "$dm" &&
		pass "dmesg: APU RV33 probed LK-preloaded" || fail "dmesg: APU RV33 probe marker missing"
	if [ "$MDLA_DISABLED" = 1 ]; then
		info "dmesg: MDLA probe not expected (MDLA disabled)"
	else
		grep -q 'MDLA probed: version 0x68780305 cores 1 boot_method secure-default' "$dm" &&
			pass "dmesg: MDLA secure-default probe" || fail "dmesg: MDLA probe marker missing"
	fi
	grep -q 'LK mblock secure:' "$dm" && pass "dmesg: LK mblock secure logged" || fail "dmesg: LK mblock secure missing"
	grep -q 'LK mblock aee-coredump:' "$dm" && pass "dmesg: LK mblock aee-coredump logged" || fail "dmesg: LK mblock aee-coredump missing"
	err=$(grep -E 'APU watchdog IRQ fired|APU RV33 boot timeout|APU start SMC failed|RPC PWR_RDY timeout|RPC FSM timeout|RPC power chain ack timeout|mdw: handshake failed|APU inbox timeout|APU CE exception IRQ' "$dm" | tail -3)
	if [ -n "$err" ]; then
		fail "dmesg APU error marker(s): $(printf '%s' "$err" | tail -1)"
	else
		pass "dmesg: no APU error markers"
	fi
else
	info "dmesg not available; skipping dmesg marker scan"
fi

# ---------- opt-in stages ----------
if [ $((DO_POWER + DO_BOOT + DO_HANDSHAKE + DO_MEM + DO_SMOKE + DO_FWLOAD)) -gt 0 ]; then
	if [ "$IDENTITY_OK" != 1 ]; then
		fail "refusing opt-in stages: not oulu/MT6878"
		DO_POWER=0; DO_BOOT=0; DO_HANDSHAKE=0; DO_MEM=0; DO_SMOKE=0; DO_FWLOAD=0
	elif [ "$FAIL" -gt 0 ]; then
		fail "refusing opt-in hardware stages: read-only precheck failed ($FAIL failures)"
		DO_POWER=0; DO_BOOT=0; DO_HANDSHAKE=0; DO_MEM=0; DO_SMOKE=0; DO_FWLOAD=0
	fi
fi

if [ "$DO_POWER" = 1 ] && [ "$FAIL" -eq 0 ]; then
	if [ ! -x "$CTL" ]; then fail "--power needs apu_ctl at $CTL"; else
		if [ "$BOOTED_STATE" = yes ]; then
			skip "--power skipped: APU already booted"
		else
			if timeout 20 "$CTL" power on > "$LOGDIR/power-on.log" 2>&1; then
				pass "T2 apu_ctl power on rc=0"
				grep -q '^powered: yes' "$(rp /sys/kernel/debug/aputop/status)" 2>/dev/null &&
					pass "T2 aputop powered=yes" || fail "T2 aputop not powered after on"
				if [ -n "$ROOT" ]; then
					:
				elif dmesg | grep -q 'APU top powered on'; then
					pass "dmesg: APU top powered on"
				else
					fail "T2 dmesg powered-on marker missing"
				fi
			else
				fail "T2 apu_ctl power on failed: $(tail -2 "$LOGDIR/power-on.log" | tr '\n' ' ')"
			fi
			# Always attempt power-off cleanup even if power-on failed.
			if timeout 25 "$CTL" power off > "$LOGDIR/power-off.log" 2>&1; then
				pass "T2 apu_ctl power off rc=0"
				grep -q '^powered: no' "$(rp /sys/kernel/debug/aputop/status)" 2>/dev/null &&
					pass "T2 aputop powered=no" || fail "T2 aputop still powered after off"
				if [ -n "$ROOT" ]; then
					:
				elif dmesg | grep -q 'APU top powered off'; then
					pass "dmesg: APU top powered off"
				else
					fail "T2 dmesg powered-off marker missing"
				fi
			else
				fail "T2 apu_ctl power off failed: $(tail -2 "$LOGDIR/power-off.log" | tr '\n' ' ')"
			fi
		fi
	fi
elif [ "$DO_POWER" = 1 ]; then
	info "skipping --power after earlier failure (stop on first FAIL)"
fi

if [ "$DO_BOOT" = 1 ] && [ "$FAIL" -eq 0 ]; then
	if [ ! -x "$CTL" ]; then fail "--boot needs apu_ctl at $CTL"; else
		if [ "$BOOTED_STATE" = yes ]; then
			skip "--boot skipped: already booted"
		else
			boot_ok=0
			# One-shot ATF SMC sequence: do not retry after any failure.
			if timeout 35 "$CTL" boot start > "$LOGDIR/boot-start.log" 2>&1; then
				pass "T3 apu_ctl boot start returned rc=0"
				boot_ok=1
			else
				fail "T3 apu_ctl boot start failed: $(tail -3 "$LOGDIR/boot-start.log" | tr '\n' ' ')"
			fi
			if [ -n "$ROOT" ]; then
				if [ "$boot_ok" = 1 ]; then BOOTED_STATE=yes; else BOOTED_STATE=no; fi
			elif [ "$boot_ok" = 1 ]; then
				i=0; BOOTED_STATE=no
				while [ $i -lt 30 ]; do
					if grep -q '^powered: yes booted: yes' "$(rp /sys/kernel/debug/apusys/info)" 2>/dev/null && \
					   grep -q 'mdw: ready=yes handshake=yes' "$(rp /sys/kernel/debug/apusys/info)" 2>/dev/null; then
						BOOTED_STATE=yes; break
					fi
					sleep 0.5; i=$((i + 1))
				done
			else
				BOOTED_STATE=no
			fi
			if [ "$BOOTED_STATE" = yes ]; then
				pass "T3 APU powered/booted + mdw handshake ready"
				if [ -n "$ROOT" ]; then
					info "fake root: skipping dmesg boot marker checks"
				else
					dmesg | grep -q 'APU RV33 booted, firmware version:' && pass "dmesg: APU RV33 booted marker" || fail "dmesg: RV33 booted marker missing"
					dmesg | grep -q 'mdw: handshake done' && pass "dmesg: mdw handshake done" || fail "dmesg: mdw handshake done marker missing"
					dmesg | grep -q 'mdw rpmsg channel' && pass "dmesg: mdw rpmsg channel" || fail "dmesg: mdw rpmsg channel missing"
				fi
			else
				fail "T3 boot did not reach powered/booted+handshake within 15 s (one-shot: stop and reboot)"
			fi
			[ -n "$ROOT" ] || dmesg > "$LOGDIR/dmesg-after-boot.txt" 2>/dev/null || true
		fi
	fi
elif [ "$DO_BOOT" = 1 ]; then
	info "skipping --boot after earlier failure (stop on first FAIL)"
fi

if [ "$DO_FWLOAD" = 1 ] && [ "$FAIL" -eq 0 ]; then
	if [ ! -x "$CTL" ]; then fail "--fw-load needs apu_ctl at $CTL"; else
		if [ -n "$fw" ] && [ -r "$fw" ]; then
			if timeout 15 "$CTL" fw load > "$LOGDIR/fw-load.log" 2>&1; then
				if grep -q 'magic=0x58901690' "$LOGDIR/fw-load.log" && \
				   grep -q 'segments=7' "$LOGDIR/fw-load.log" && \
				   grep -q 'valid=1' "$LOGDIR/fw-load.log"; then
					pass "APU_IOC_FW_LOAD validated staged firmware: $(head -1 "$LOGDIR/fw-load.log")"
				else
					fail "APU_IOC_FW_LOAD unexpected output: $(head -1 "$LOGDIR/fw-load.log")"
				fi
			else
				fail "APU_IOC_FW_LOAD failed: $(tail -2 "$LOGDIR/fw-load.log" | tr '\n' ' ')"
			fi
		else
			fail "no staged apusys.img to validate"
		fi
	fi
elif [ "$DO_FWLOAD" = 1 ]; then
	info "skipping --fw-load after earlier failure (stop on first FAIL)"
fi

if [ $((DO_HANDSHAKE + DO_MEM + DO_SMOKE)) -gt 0 ] && [ "$FAIL" -eq 0 ]; then
	if [ "$BOOTED_STATE" != yes ]; then
		fail "live ioctl stages require T3 booted APU (run --boot first; do not retry blindly)"
	fi
fi

if [ "$DO_HANDSHAKE" = 1 ] && [ "$BOOTED_STATE" = yes ] && [ "$FAIL" -eq 0 ]; then
	if [ ! -x "$CLIENT" ]; then fail "--handshake needs apu-mdw-client at $CLIENT"; else
		if timeout 25 "$CLIENT" handshake --json > "$LOGDIR/handshake.json" 2> "$LOGDIR/handshake.err"; then
			grep -q '"ok": true' "$LOGDIR/handshake.json" && pass "T4 /dev/apusys handshake ok (JSON saved)" || fail "handshake JSON not ok"
		else
			fail "T4 handshake failed: $(tail -c 200 "$LOGDIR/handshake.err" | tr '\n' ' ')"
		fi
		if [ "$FAIL" -eq 0 ]; then
			if timeout 15 "$CLIENT" ext-hs --json > "$LOGDIR/ext-hs.json" 2> "$LOGDIR/ext-hs.err"; then
				pass "T4 /dev/apuext HS ok"
			else
				fail "T4 /dev/apuext HS failed"
			fi
		fi
	fi
elif [ "$DO_HANDSHAKE" = 1 ]; then
	info "skipping --handshake after earlier failure or missing T3 boot"
fi

if [ "$DO_MEM" = 1 ] && [ "$BOOTED_STATE" = yes ] && [ "$FAIL" -eq 0 ]; then
	if [ ! -x "$CLIENT" ]; then fail "--mem needs apu-mdw-client at $CLIENT"; else
		if timeout 25 "$CLIENT" mem --type main --size 4096 --align 4096 --map-flags 2 --json > "$LOGDIR/mem.json" 2> "$LOGDIR/mem.err"; then
			grep -q '"ok": true' "$LOGDIR/mem.json" && pass "T4 MDW ALLOC/mmap/MAP/UNMAP ok" || fail "mem JSON not ok"
		else
			fail "T4 mem test failed: $(tail -c 200 "$LOGDIR/mem.err" | tr '\n' ' ')"
		fi
	fi
elif [ "$DO_MEM" = 1 ]; then
	info "skipping --mem after earlier failure or missing T3 boot"
fi

if [ "$DO_SMOKE" = 1 ] && [ "$BOOTED_STATE" = yes ] && [ "$FAIL" -eq 0 ]; then
	if [ ! -x "$CLIENT" ]; then fail "--smoke needs apu-mdw-client at $CLIENT"; else
		if timeout 35 "$CLIENT" smoke --map-flags 2 --timeout-ms 5000 --json > "$LOGDIR/smoke.json" 2> "$LOGDIR/smoke.err"; then
			grep -q '"ok": true' "$LOGDIR/smoke.json" && pass "T5 MDLA/RV33 smoke ok (JSON saved)" || fail "smoke JSON not ok"
		else
			fail "T5 smoke failed: $(tail -c 300 "$LOGDIR/smoke.err" | tr '\n' ' ')"
		fi
		[ -n "$ROOT" ] || dmesg > "$LOGDIR/dmesg-after-smoke.txt" 2>/dev/null || true
	fi
elif [ "$DO_SMOKE" = 1 ]; then
	info "skipping --smoke after earlier failure or missing T3 boot"
fi

echo "SUMMARY: pass=$PASS fail=$FAIL skip=$SKIP"
if [ "$FAIL" -gt 0 ]; then echo "RESULT: FAIL"; exit 1; fi
if [ "$STRICT" = 1 ] && [ "$SKIP" -gt 0 ]; then echo "RESULT: FAIL (strict: $SKIP skipped)"; exit 1; fi
echo "RESULT: PASS"
exit 0
