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

echo "== plan"
$SH "$SCRIPT" --plan > "$TMP/plan.log"
grep -q 'ONE-SHOT ATF SMC' "$TMP/plan.log"
echo "STREAM VALIDATE SCRIPT TESTS PASSED"
