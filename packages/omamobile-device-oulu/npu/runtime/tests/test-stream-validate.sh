#!/bin/bash
# SPDX-License-Identifier: MIT
# test-stream-validate.sh - offline fake-root tests for npu-stream-validate.sh.
# Uses busybox sh when available (the streaming initramfs shell) else sh.
set -euo pipefail
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
SCRIPT="$HERE/npu-stream-validate.sh"
SH="sh"
if command -v busybox >/dev/null 2>&1 && busybox ash -n "$SCRIPT" 2>/dev/null; then
	SH="busybox sh"
fi
TMP=$(mktemp -d "${TMPDIR:-/tmp}/npu-stream-test.XXXXXX")
trap 'rm -rf "$TMP"' EXIT
R="$TMP/root"

mkroot() { # booted(yes/no)
	booted=$1
	rm -rf "$R"
	mkdir -p "$R/proc/device-tree/apusys-rv@190e1000" \
		"$R/proc/device-tree/soc/apusys-rv@190e1000" \
		"$R/proc/device-tree/soc/apu-top@1c000000" \
		"$R/proc/device-tree/soc/iommu@19010000" "$R/proc/device-tree/mdla" \
		"$R/proc/device-tree/reserved-memory/a" \
		"$R/proc/device-tree/reserved-memory/b" "$R/dev" \
		"$R/sys/kernel/debug/apusys" "$R/sys/kernel/debug/mdla" \
		"$R/sys/kernel/debug/aputop" "$R/sys/bus/rpmsg/devices"
	printf 'motorola,oulu\0mediatek,MT6878\0' > "$R/proc/device-tree/compatible"
	for n in apusys-rv@190e1000 soc/apusys-rv@190e1000 soc/apu-top@1c000000 \
		 soc/iommu@19010000 mdla; do
		printf 'okay\0' > "$R/proc/device-tree/$n/status"
	done
	printf 'mediatek,apu_apusys-rv_secure\0' > "$R/proc/device-tree/reserved-memory/a/compatible"
	printf 'mediatek,apu_apusys-rv_aee-coredump\0' > "$R/proc/device-tree/reserved-memory/b/compatible"
	: > "$R/dev/apusys"; : > "$R/dev/apuext"; : > "$R/dev/mdlactl"
	if [ "$booted" = yes ]; then
		cat > "$R/sys/kernel/debug/apusys/info" <<'EOF'
driver: mtk_apusys initial port
powered: yes booted: yes mailbox_ready: yes rpmsg_ready: yes
mdw: ready=yes handshake=yes rv_version=4 dev_mask=0x4 mem_mask=0x3f
mblocks: secure=yes(0x1000+0x1000) aee=yes(0x2000+0x1000)
mdla: version=0x68780305 cores=1 rpmsg_ready=yes
EOF
		cat > "$R/sys/kernel/debug/mdla/info" <<'EOF'
version: 0x68780305 cores: 1 boot_method: secure-default
tx_rpmsg: ready rx_rpmsg: ready sends: 0 errors: 0 rx_msgs: 0 microp: 0
cfg0: kva=(null) da=0x0 cfg1: kva=(null) da=0x0 valid: no
cfg staging: secure_info default; BOOT/MAIN IPIs skipped (RV33 loads MDLA code)
mdw: ready=yes handshake=yes rv_version=4 dev_mask=0x4
EOF
		cat > "$R/sys/kernel/debug/aputop/status" <<'EOF'
powered: yes
last_smc_op: 2 last_smc_ret: 0
vapu: absent vcore: absent vsram: absent
EOF
		mkdir -p "$R/sys/bus/rpmsg/devices/r0" "$R/sys/bus/rpmsg/devices/r1" \
			"$R/sys/bus/rpmsg/devices/r2"
		printf 'apu-mdw-rpmsg\n' > "$R/sys/bus/rpmsg/devices/r0/name"
		printf 'mdla-tx-rpmsg\n' > "$R/sys/bus/rpmsg/devices/r1/name"
		printf 'mdla-rx-rpmsg\n' > "$R/sys/bus/rpmsg/devices/r2/name"
	else
		cat > "$R/sys/kernel/debug/apusys/info" <<'EOF'
driver: mtk_apusys initial port
powered: no booted: no mailbox_ready: no rpmsg_ready: no
mdw: ready=no handshake=no rv_version=0 dev_mask=0x0 mem_mask=0x0
mblocks: secure=yes(0x1000+0x1000) aee=yes(0x2000+0x1000)
mdla: version=0x68780305 cores=1 rpmsg_ready=no
EOF
		cat > "$R/sys/kernel/debug/mdla/info" <<'EOF'
version: 0x68780305 cores: 1 boot_method: secure-default
tx_rpmsg: absent rx_rpmsg: absent sends: 0 errors: 0 rx_msgs: 0 microp: 0
cfg0: kva=(null) da=0x0 cfg1: kva=(null) da=0x0 valid: no
cfg staging: secure_info default; BOOT/MAIN IPIs skipped (RV33 loads MDLA code)
mdw: ready=no handshake=no rv_version=0 dev_mask=0x0
EOF
		cat > "$R/sys/kernel/debug/aputop/status" <<'EOF'
powered: no
last_smc_op: 0 last_smc_ret: 0
vapu: absent vcore: absent vsram: absent
EOF
	fi
}

cat > "$TMP/fake-client" <<'EOF'
#!/bin/sh
echo '{"ok": true, "basic": {"version": 4, "dev_bitmask": "0x4"}}'
EOF
chmod +x "$TMP/fake-client"

echo "== pre-boot read-only fake root ($SH)"
mkroot no
NPU_VALIDATE_ROOT="$R" $SH "$SCRIPT" > "$TMP/preboot.log" 2>&1
cat "$TMP/preboot.log"
grep -q 'RESULT: PASS' "$TMP/preboot.log"
grep -q 'probed, not booted yet' "$TMP/preboot.log"
grep -q 'rpmsg channel apu-mdw-rpmsg pending' "$TMP/preboot.log"

cat > "$TMP/log-ctl" <<'EOF'
#!/bin/sh
printf '%s\n' "$*" >> "${CTL_LOG:?}"
case "$*" in
  "power on")  [ -z "${FAIL_POWER_ON:-}" ] ;;
  "power off") [ -z "${FAIL_POWER_OFF:-}" ] ;;
  "boot start") [ -z "${FAIL_BOOT:-}" ] ;;
  *) exit 0 ;;
esac
EOF
chmod +x "$TMP/log-ctl"
cat > "$TMP/log-client" <<'EOF'
#!/bin/sh
printf '%s\n' "$*" >> "${CLIENT_LOG:?}"
echo '{"ok": true, "basic": {"version": 4, "dev_bitmask": "0x4"}}'
exit "${CLIENT_RC:-0}"
EOF
chmod +x "$TMP/log-client"

echo "== read-only failure refuses all opt-in hardware stages"
mkroot no
rm -f "$R/proc/device-tree/reserved-memory/a/compatible"
: > "$TMP/ctl-rofail.log"
set +e
CTL_LOG="$TMP/ctl-rofail.log" NPU_VALIDATE_ROOT="$R" $SH "$SCRIPT" \
  --power --boot --ctl "$TMP/log-ctl" --log-dir "$TMP/logs-rofail" > "$TMP/rofail.log" 2>&1
rc=$?
set -e
cat "$TMP/rofail.log"
[ "$rc" -ne 0 ] || { echo "expected read-only failure"; exit 1; }
grep -q 'refusing opt-in hardware stages' "$TMP/rofail.log"
[ ! -s "$TMP/ctl-rofail.log" ] || { echo "apu_ctl invoked despite read-only failure"; cat "$TMP/ctl-rofail.log"; exit 1; }

echo "== failed power stage skips one-shot boot"
mkroot no
: > "$TMP/ctl-powerfail.log"
set +e
CTL_LOG="$TMP/ctl-powerfail.log" FAIL_POWER_ON=1 NPU_VALIDATE_ROOT="$R" $SH "$SCRIPT" \
  --power --boot --ctl "$TMP/log-ctl" --log-dir "$TMP/logs-power" > "$TMP/powerfail.log" 2>&1
rc=$?
set -e
cat "$TMP/powerfail.log"
[ "$rc" -ne 0 ] || { echo "expected power failure"; exit 1; }
grep -q '^power on$' "$TMP/ctl-powerfail.log"
grep -q '^power off$' "$TMP/ctl-powerfail.log"
! grep -q '^boot start$' "$TMP/ctl-powerfail.log" || { echo "boot start ran after failed power"; exit 1; }
grep -q 'skipping --boot after earlier failure' "$TMP/powerfail.log"

echo "== failed one-shot boot skips client stages"
mkroot no
: > "$TMP/ctl-bootfail.log"
: > "$TMP/client-bootfail.log"
set +e
CTL_LOG="$TMP/ctl-bootfail.log" CLIENT_LOG="$TMP/client-bootfail.log" FAIL_BOOT=1 \
  NPU_VALIDATE_ROOT="$R" $SH "$SCRIPT" --boot --handshake \
  --ctl "$TMP/log-ctl" --client "$TMP/log-client" --log-dir "$TMP/logs-bootfail" \
  > "$TMP/bootfail.log" 2>&1
rc=$?
set -e
cat "$TMP/bootfail.log"
[ "$rc" -ne 0 ] || { echo "expected boot failure"; exit 1; }
[ "$(grep -c '^boot start$' "$TMP/ctl-bootfail.log")" -eq 1 ] || { echo "boot start not one-shot"; cat "$TMP/ctl-bootfail.log"; exit 1; }
[ ! -s "$TMP/client-bootfail.log" ] || { echo "client invoked after failed boot"; cat "$TMP/client-bootfail.log"; exit 1; }
grep -q 'skipping --handshake after earlier failure' "$TMP/bootfail.log"

echo "== disabled MDLA board state is accepted (expected on split)"
cat > "$TMP/dmesg-nomdla" <<'EOF'
APU top mapped (13 windows)
APU RV33 probed (left off; firmware LK-preloaded)
LK mblock secure: 0x1000+0x1000
LK mblock aee-coredump: 0x2000+0x1000
EOF
cat > "$TMP/dmesg-mdla" <<'EOF'
APU top mapped (13 windows)
APU RV33 probed (left off; firmware LK-preloaded)
MDLA probed: version 0x68780305 cores 1 boot_method secure-default
LK mblock secure: 0x1000+0x1000
LK mblock aee-coredump: 0x2000+0x1000
EOF
mkroot no
mkdir -p "$R/proc/device-tree/mdla"
printf 'disabled\0' > "$R/proc/device-tree/mdla/status"
rm -f "$R/sys/kernel/debug/mdla/info"
sed -i 's/^mdla: .*/mdla: not probed/' "$R/sys/kernel/debug/apusys/info"
NPU_VALIDATE_DMESG="$TMP/dmesg-nomdla" NPU_VALIDATE_ROOT="$R" $SH "$SCRIPT" --log-dir "$TMP/logs-mdla" > "$TMP/mdla.log" 2>&1
cat "$TMP/mdla.log"
grep -q 'DT /mdla status=disabled' "$TMP/mdla.log"
grep -q 'apusys mdla: not probed (MDLA node disabled' "$TMP/mdla.log"
grep -q 'debugfs mdla/info not available (MDLA node disabled' "$TMP/mdla.log"
grep -q 'dmesg: MDLA probe not expected (MDLA disabled)' "$TMP/mdla.log"
grep -q 'RESULT: PASS' "$TMP/mdla.log"

echo "== dmesg MDLA marker is required when MDLA is enabled"
mkroot no
set +e
NPU_VALIDATE_DMESG="$TMP/dmesg-nomdla" NPU_VALIDATE_ROOT="$R" $SH "$SCRIPT" \
  --log-dir "$TMP/logs-dmesg-fail" > "$TMP/dmesg-fail.log" 2>&1
rc=$?
set -e
cat "$TMP/dmesg-fail.log"
[ "$rc" -ne 0 ] || { echo "expected missing MDLA probe marker failure"; exit 1; }
grep -q 'dmesg: MDLA probe marker missing' "$TMP/dmesg-fail.log"
grep -q 'RESULT: FAIL' "$TMP/dmesg-fail.log"
NPU_VALIDATE_DMESG="$TMP/dmesg-mdla" NPU_VALIDATE_ROOT="$R" $SH "$SCRIPT" \
  --log-dir "$TMP/logs-dmesg-ok" > "$TMP/dmesg-ok.log" 2>&1
cat "$TMP/dmesg-ok.log"
grep -q 'dmesg: MDLA secure-default probe' "$TMP/dmesg-ok.log"
grep -q 'RESULT: PASS' "$TMP/dmesg-ok.log"

echo "== booted opt-in stages with fake client"
mkroot yes
NPU_VALIDATE_ROOT="$R" $SH "$SCRIPT" --handshake --mem --smoke \
	--client "$TMP/fake-client" --log-dir "$TMP/logs" > "$TMP/booted.log" 2>&1
cat "$TMP/booted.log"
grep -q 'RESULT: PASS' "$TMP/booted.log"
grep -q 'T4 /dev/apusys handshake ok' "$TMP/booted.log"
grep -q 'T4 MDW ALLOC/mmap/MAP/UNMAP ok' "$TMP/booted.log"
grep -q 'T5 MDLA/RV33 smoke ok' "$TMP/booted.log"
test -s "$TMP/logs/handshake.json"

if [ ! -x /usr/bin/apu-mdw-client ]; then
  echo "== default client resolution falls back to PATH"
  mkroot yes
  mkdir -p "$TMP/bin"
  cp "$TMP/fake-client" "$TMP/bin/apu-mdw-client"
  chmod +x "$TMP/bin/apu-mdw-client"
  env -u NPU_CLIENT PATH="$TMP/bin:$PATH" NPU_VALIDATE_ROOT="$R" $SH "$SCRIPT" \
    --handshake --log-dir "$TMP/logs-path" > "$TMP/pathclient.log" 2>&1
  grep -q 'RESULT: PASS' "$TMP/pathclient.log"
fi

echo "== plan"
$SH "$SCRIPT" --plan > "$TMP/plan.log"
grep -q 'ONE-SHOT ATF SMC' "$TMP/plan.log"
echo "STREAM VALIDATE SCRIPT TESTS PASSED"
