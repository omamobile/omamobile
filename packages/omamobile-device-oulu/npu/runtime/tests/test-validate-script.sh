#!/bin/bash
# SPDX-License-Identifier: MIT
# test-validate-script.sh - offline test of on-device-validate.sh using a fake
# sysfs/debugfs/devicetree root and the client mock backend. No real device.
set -euo pipefail
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
RT=$(cd -- "$HERE/.." && pwd)
NPU=$(cd -- "$RT/.." && pwd)
OUT=${OUT:-/tmp/opencode/npu-bringup/build}
CLIENT=${NPU_CLIENT:-$OUT/apu-mdw-client}
SCRIPT="$HERE/on-device-validate.sh"
TMP=$(mktemp -d "${TMPDIR:-/tmp}/npu-validate-fake.XXXXXX")
trap 'rm -rf "$TMP"' EXIT
R="$TMP/root"
mkdir -p "$R/proc/device-tree" "$R/sys/firmware/devicetree/base/apu-mblock/secure" \
	"$R/sys/firmware/devicetree/base/apu-mblock/aee" \
	"$R/dev" "$R/sys/bus/rpmsg/devices/rpmsg0" "$R/sys/bus/rpmsg/devices/rpmsg1" "$R/sys/bus/rpmsg/devices/rpmsg2" \
	"$R/sys/kernel/debug/apusys" "$R/sys/kernel/debug/mdla" \
	"$R/sys/kernel/debug/aputop" "$R/sys/class/thermal/thermal_zone0"

printf 'motorola,oulu\0mediatek,MT6878\0' > "$R/proc/device-tree/compatible"
printf 'mediatek,apu_apusys-rv_secure\0' > "$R/sys/firmware/devicetree/base/apu-mblock/secure/compatible"
printf 'mediatek,apu_apusys-rv_aee-coredump\0' > "$R/sys/firmware/devicetree/base/apu-mblock/aee/compatible"
: > "$R/dev/apusys"
: > "$R/dev/apuext"
printf 'apu-mdw-rpmsg\n' > "$R/sys/bus/rpmsg/devices/rpmsg0/name"
printf 'mdla-tx-rpmsg\n' > "$R/sys/bus/rpmsg/devices/rpmsg1/name"
printf 'mdla-rx-rpmsg\n' > "$R/sys/bus/rpmsg/devices/rpmsg2/name"

cat > "$R/sys/kernel/debug/apusys/info" <<'EOF'
driver: mtk_apusys initial port
powered: yes booted: yes mailbox_ready: yes rpmsg_ready: yes
firmware_version: mock
staged_firmware: valid=no size=0 magic=0x0 segs=0
buffers: code=0x100000 coredump=0x160000 ce_coredump=0x10000 regdump=0x10000
irqs: wdt=566 mbox0=586 mbox1=587 ce_exp=596
power_dev: mock iommu_dev: mock
mdw: ready=yes handshake=yes rv_version=4 dev_mask=0x4 mem_mask=0x3f
mdw stats: tx=0 rx=0 errors=0 timeouts=0 bad=0
apummu: rpmsg=no hs=no dram_max=0 vlm=0x0/0x0 slb=0x0/0x0/0x0
mblocks: secure=yes(0x1000+0x1000) aee=yes(0x2000+0x1000)
mdla: version=0x68780305 cores=1 rpmsg_ready=yes
EOF
cat > "$R/sys/kernel/debug/apusys/firmware" <<'EOF'
no validated staged firmware (LK-preloaded image expected)
EOF
cat > "$R/sys/kernel/debug/mdla/info" <<'EOF'
version: 0x68780305 cores: 1 boot_method: secure-default
tx_rpmsg: ready rx_rpmsg: ready sends: 0 errors: 0 rx_msgs: 0 microp: 0
cfg0: kva=(null) da=0x0 cfg1: kva=(null) da=0x0 valid: no
cfg staging: secure_info default; BOOT/MAIN IPIs skipped (RV33 loads MDLA code)
backup_da=0x0/0 dbg_da=0x0/0 rv_dbg_da=0x0/0
timeout: 6000 ms last_cmd: 0 busy: 0 ns
mdw: ready=yes handshake=yes rv_version=4 dev_mask=0x4
command path: /dev/apusys APU_MDW_IOCTL_CMD forwarding, or /dev/mdlactl IOCTL_RUN_CMD_SYNC -> apu-mdw-rpmsg
EOF
cat > "$R/sys/kernel/debug/aputop/status" <<'EOF'
powered: yes
last_smc_op: 2 last_smc_ret: 0
vapu: absent vcore: absent vsram: absent
EOF
printf 'apu\n' > "$R/sys/class/thermal/thermal_zone0/type"
printf '42000\n' > "$R/sys/class/thermal/thermal_zone0/temp"

echo "== fake-root read-only validation (all hardware checks present)"
LOG1="$TMP/validate1"
set +e
NPU_VALIDATE_ROOT="$R" NPU_CLIENT="$CLIENT" "$SCRIPT" --mock --log-dir "$LOG1" > "$OUT/validate-fake-root.log" 2>&1
rc=$?
set -e
cat "$OUT/validate-fake-root.log"
[ "$rc" -eq 0 ] || { echo "expected rc=0 got $rc"; exit 1; }
grep -q '\[PASS\] device.compatible: oulu/MT6878' "$OUT/validate-fake-root.log"
grep -q '\[PASS\] /dev/apusys present' "$OUT/validate-fake-root.log"
grep -q '\[PASS\] rpmsg channel apu-mdw-rpmsg present' "$OUT/validate-fake-root.log"
grep -q '\[PASS\] DT mblock mediatek,apu_apusys-rv_secure present' "$OUT/validate-fake-root.log"
grep -q '\[PASS\] apusys mdw: ready=yes handshake=yes' "$OUT/validate-fake-root.log"
grep -q '\[PASS\] mdla: version 0x68780305' "$OUT/validate-fake-root.log"
grep -q '\[PASS\] mdla cfg0/cfg1 secure-default' "$OUT/validate-fake-root.log"
grep -q '\[PASS\] aputop: powered: yes' "$OUT/validate-fake-root.log"
grep -q '\[PASS\] thermal apu readable' "$OUT/validate-fake-root.log"
grep -q 'RESULT: PASS' "$OUT/validate-fake-root.log"

echo "== negative: non-oulu identity fails and refuses live stages"
printf 'qcom,sm8650\0' > "$R/proc/device-tree/compatible"
set +e
NPU_VALIDATE_ROOT="$R" NPU_CLIENT="$CLIENT" "$SCRIPT" --mock --log-dir "$TMP/validate2" > "$OUT/validate-nonoulu.log" 2>&1
rc=$?
set -e
grep -q '\[FAIL\] device.compatible: not oulu' "$OUT/validate-nonoulu.log"
grep -q 'RESULT: FAIL' "$OUT/validate-nonoulu.log"
[ "$rc" -ne 0 ] || { echo "expected failure for non-oulu"; exit 1; }
set +e
NPU_VALIDATE_ROOT="$R" NPU_CLIENT="$CLIENT" "$SCRIPT" --handshake --log-dir "$TMP/validate2b" > "$OUT/validate-nonoulu-live.log" 2>&1
rc=$?
set -e
grep -q 'refusing live ioctl stages' "$OUT/validate-nonoulu-live.log"
[ "$rc" -ne 0 ] || { echo "expected live refusal for non-oulu"; exit 1; }

echo "== negative: --strict turns mock SKIPs into failure"
set +e
NPU_CLIENT="$CLIENT" "$SCRIPT" --mock --strict --log-dir "$TMP/validate3" > "$OUT/validate-strict.log" 2>&1
rc=$?
set -e
grep -q 'RESULT: FAIL (strict:' "$OUT/validate-strict.log"
[ "$rc" -ne 0 ] || { echo "expected strict failure"; exit 1; }

echo "VALIDATE SCRIPT TESTS PASSED"
