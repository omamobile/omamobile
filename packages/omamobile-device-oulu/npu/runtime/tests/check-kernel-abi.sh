#!/bin/bash
# SPDX-License-Identifier: MIT
# check-kernel-abi.sh - offline audit of userspace apu-mdw-abi.h against the
# integrated kernel UAPI header and the MDW logical-vs-page-aligned size ABI.
#
#   KERNEL_SRC=<kernel-checkout> \
#     runtime/tests/check-kernel-abi.sh [--require-kernel-fixes]
#   --require-kernel-fixes  fail unless the K1/K2/K3 page-align fix is present
#   --selftest              offline check of missing-source failure behavior
# KERNEL_SRC must point at a kernel checkout with include/uapi/linux/mtk_apu.h
# and drivers/soc/mediatek/apu/mtk-apu-mdw.c (e.g. the split stack's oulu-npu
# branch).
set -euo pipefail
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
NPU=$(cd -- "$HERE/../.." && pwd)
SELF="$HERE/$(basename -- "${BASH_SOURCE[0]}")"
ABI="$NPU/user-tools"
REQUIRE_FIXES=0
SELFTEST=0
for arg in "$@"; do
	case "$arg" in
	--require-kernel-fixes) REQUIRE_FIXES=1 ;;
	--selftest) SELFTEST=1 ;;
	*) echo "unknown argument: $arg" >&2; exit 2 ;;
	esac
done
OUT=${OUT:-${HOME}/.cache/omamobile/npu-bringup/build}

if [ "$SELFTEST" = 1 ]; then
	tmp=$(mktemp -d "${TMPDIR:-/tmp}/check-kernel-abi.XXXXXX")
	trap 'rm -rf "$tmp"' EXIT
	rc_all=0
	if env -u KERNEL_SRC OUT="$tmp/out" "$SELF" >"$tmp/skip.log" 2>&1; then
		grep -q 'KERNEL_ABI_CHECK: SKIP' "$tmp/skip.log" || rc_all=1
	else
		rc_all=1
	fi
	if env -u KERNEL_SRC OUT="$tmp/out" "$SELF" --require-kernel-fixes >"$tmp/req.log" 2>&1; then
		rc_all=1
	elif ! grep -q 'KERNEL_ABI_CHECK: FAIL' "$tmp/req.log"; then
		rc_all=1
	fi
	if KERNEL_SRC="$tmp/missing-dir" OUT="$tmp/out" "$SELF" >"$tmp/missing.log" 2>&1; then
		rc_all=1
	elif ! grep -q 'KERNEL_ABI_CHECK: FAIL' "$tmp/missing.log"; then
		rc_all=1
	fi
	mkdir -p "$tmp/empty-kernel"
	if KERNEL_SRC="$tmp/empty-kernel" OUT="$tmp/out" "$SELF" >"$tmp/nohdr.log" 2>&1; then
		rc_all=1
	elif ! grep -q 'KERNEL_ABI_CHECK: FAIL' "$tmp/nohdr.log"; then
		rc_all=1
	fi
	mkdir -p "$tmp/hdr-only/include/uapi/linux"
	: > "$tmp/hdr-only/include/uapi/linux/mtk_apu.h"
	if KERNEL_SRC="$tmp/hdr-only" OUT="$tmp/out" "$SELF" >"$tmp/nodrv.log" 2>&1; then
		rc_all=1
	elif ! grep -q 'KERNEL_ABI_CHECK: FAIL' "$tmp/nodrv.log"; then
		rc_all=1
	fi
	mkdir -p "$tmp/hdr-only/drivers/soc/mediatek/apu"
	cat > "$tmp/hdr-only/include/uapi/linux/mtk_apu.h" <<EOF
#include "$ABI/apu-mdw-abi.h"
#define APU_MDW_IOCTL_CMD APU_MDW_IOCTL_CMD_V4
#define APUEXT_IOCTL_HS APU_MDW_EXT_IOCTL_HS
#define APUEXT_IOCTL_CMD APU_MDW_EXT_IOCTL_CMD
EOF
	: > "$tmp/hdr-only/drivers/soc/mediatek/apu/mtk-apu-mdw.c"
	if KERNEL_SRC="$tmp/hdr-only" OUT="$tmp/out" "$SELF" --require-kernel-fixes >"$tmp/reqbad.log" 2>&1; then
		rc_all=1
	elif ! grep -q 'KERNEL_ABI_CHECK: FAIL (--require-kernel-fixes' "$tmp/reqbad.log"; then
		rc_all=1
	fi
	if [ "$rc_all" = 0 ]; then
		echo "KERNEL_ABI_SELFTEST: PASS"
		exit 0
	fi
	echo "KERNEL_ABI_SELFTEST: FAIL"
	exit 1
fi

if [ -z "${KERNEL_SRC:-}" ]; then
	if [ "$REQUIRE_FIXES" = 1 ]; then
		echo "FAIL: KERNEL_SRC is not set (--require-kernel-fixes requires a kernel checkout)"
		echo "KERNEL_ABI_CHECK: FAIL"
		exit 1
	fi
	echo "SKIP: kernel source not set (set KERNEL_SRC=<kernel-checkout>; split stack branch oulu-npu)"
	echo "KERNEL_ABI_CHECK: SKIP"
	exit 0
fi
KHDR="$KERNEL_SRC/include/uapi/linux/mtk_apu.h"
KMDW="$KERNEL_SRC/drivers/soc/mediatek/apu/mtk-apu-mdw.c"
mkdir -p "$OUT"

if [ ! -d "$KERNEL_SRC" ]; then
	echo "FAIL: kernel source directory not found: $KERNEL_SRC"
	echo "KERNEL_ABI_CHECK: FAIL"
	exit 1
fi
if [ ! -r "$KHDR" ]; then
	echo "FAIL: kernel header not found: $KHDR"
	echo "KERNEL_ABI_CHECK: FAIL"
	exit 1
fi
if [ ! -r "$KMDW" ]; then
	echo "FAIL: kernel driver source not found: $KMDW"
	echo "KERNEL_ABI_CHECK: FAIL"
	exit 1
fi

cat > "$OUT/abi-dump-common.inc" <<'EOF'
#include <stddef.h>
#include <stdio.h>
#define P(fmt, ...) printf(fmt "\n", __VA_ARGS__)
#define SZ(t) P("sizeof_" #t "=%zu", sizeof(t))
#define OFF(t, f) P("offsetof_" #t "_" #f "=%zu", offsetof(t, f))
EOF

cat > "$OUT/abi-dump-kernel.c" <<EOF
#include "$KHDR"
#include "abi-dump-common.inc"
int main(void) {
SZ(union mdw_hs_args); SZ(struct mdw_hs_in); SZ(struct mdw_hs_out);
OFF(struct mdw_hs_in, op); OFF(struct mdw_hs_in, flags);
OFF(struct mdw_hs_in, dev.type); OFF(struct mdw_hs_in, mem.type);
OFF(struct mdw_hs_out, basic.version); OFF(struct mdw_hs_out, basic.dev_bitmask);
OFF(struct mdw_hs_out, basic.mem_bitmask); OFF(struct mdw_hs_out, basic.meta_size);
OFF(struct mdw_hs_out, dev.num); OFF(struct mdw_hs_out, dev.meta);
OFF(struct mdw_hs_out, mem.start); OFF(struct mdw_hs_out, mem.size);
SZ(union mdw_mem_args); SZ(struct mdw_mem_in);
OFF(struct mdw_mem_in, op); OFF(struct mdw_mem_in, flags);
OFF(struct mdw_mem_in, alloc); OFF(struct mdw_mem_in, map);
OFF(struct mdw_mem_in, alloc.type); OFF(struct mdw_mem_in, alloc.size);
OFF(struct mdw_mem_in, alloc.align); OFF(struct mdw_mem_in, alloc.flags);
OFF(struct mdw_mem_in, map.handle); OFF(struct mdw_mem_in, map.size);
OFF(struct mdw_mem_in, map.flags); OFF(struct mdw_mem_in, map.reserved);
SZ(union mdw_cmd_args); SZ(struct mdw_cmd_in); SZ(struct mdw_cmd_out);
OFF(struct mdw_cmd_in, op); OFF(struct mdw_cmd_in, reserved); OFF(struct mdw_cmd_in, id);
OFF(struct mdw_cmd_in, exec.uid); OFF(struct mdw_cmd_in, exec.priority);
OFF(struct mdw_cmd_in, exec.hardlimit); OFF(struct mdw_cmd_in, exec.softlimit);
OFF(struct mdw_cmd_in, exec.power_plcy); OFF(struct mdw_cmd_in, exec.num_subcmds);
OFF(struct mdw_cmd_in, exec.subcmd_infos); OFF(struct mdw_cmd_in, exec.adj_matrix);
OFF(struct mdw_cmd_in, exec.fence); OFF(struct mdw_cmd_in, exec.exec_infos);
OFF(struct mdw_cmd_in, exec.num_links); OFF(struct mdw_cmd_in, exec.links);
OFF(struct mdw_cmd_in, exec.inference_ms); OFF(struct mdw_cmd_in, exec.tolerance_ms);
OFF(struct mdw_cmd_in, exec.is_dtime_set); OFF(struct mdw_cmd_in, exec.u_pid);
SZ(struct mdw_subcmd_info); SZ(struct mdw_subcmd_cmdbuf);
SZ(struct mdw_subcmd_link_v1); SZ(struct mdw_cmd_exec_info);
SZ(struct mdw_subcmd_exec_info); SZ(union mdw_util_args);
SZ(union mdw_ext_hs_args); SZ(union mdw_ext_cmd_args);
OFF(struct mdw_subcmd_info, num_cmdbufs); OFF(struct mdw_subcmd_info, cmdbufs);
OFF(struct mdw_subcmd_cmdbuf, handle); OFF(struct mdw_subcmd_cmdbuf, size);
OFF(struct mdw_subcmd_cmdbuf, align); OFF(struct mdw_subcmd_cmdbuf, direction);
P("ioctl_handshake=%u", (unsigned)APU_MDW_IOCTL_HANDSHAKE);
P("ioctl_mem=%u", (unsigned)APU_MDW_IOCTL_MEM);
P("ioctl_cmd=%u", (unsigned)APU_MDW_IOCTL_CMD);
P("ioctl_util=%u", (unsigned)APU_MDW_IOCTL_UTIL);
P("ioctl_ext_hs=%u", (unsigned)APUEXT_IOCTL_HS);
P("ioctl_ext_cmd=%u", (unsigned)APUEXT_IOCTL_CMD);
return 0;
}
EOF

cat > "$OUT/abi-dump-user.c" <<EOF
#include "apu-mdw-abi.h"
#include "abi-dump-common.inc"
int main(void) {
SZ(union mdw_hs_args); SZ(struct mdw_hs_in); SZ(struct mdw_hs_out);
OFF(struct mdw_hs_in, op); OFF(struct mdw_hs_in, flags);
OFF(struct mdw_hs_in, dev.type); OFF(struct mdw_hs_in, mem.type);
OFF(struct mdw_hs_out, basic.version); OFF(struct mdw_hs_out, basic.dev_bitmask);
OFF(struct mdw_hs_out, basic.mem_bitmask); OFF(struct mdw_hs_out, basic.meta_size);
OFF(struct mdw_hs_out, dev.num); OFF(struct mdw_hs_out, dev.meta);
OFF(struct mdw_hs_out, mem.start); OFF(struct mdw_hs_out, mem.size);
SZ(union mdw_mem_args); SZ(struct mdw_mem_in);
OFF(struct mdw_mem_in, op); OFF(struct mdw_mem_in, flags);
OFF(struct mdw_mem_in, alloc); OFF(struct mdw_mem_in, map);
OFF(struct mdw_mem_in, alloc.type); OFF(struct mdw_mem_in, alloc.size);
OFF(struct mdw_mem_in, alloc.align); OFF(struct mdw_mem_in, alloc.flags);
OFF(struct mdw_mem_in, map.handle); OFF(struct mdw_mem_in, map.size);
OFF(struct mdw_mem_in, map.flags); OFF(struct mdw_mem_in, map.reserved);
SZ(union mdw_cmd_args); SZ(struct mdw_cmd_in); SZ(struct mdw_cmd_out);
OFF(struct mdw_cmd_in, op); OFF(struct mdw_cmd_in, reserved); OFF(struct mdw_cmd_in, id);
OFF(struct mdw_cmd_in, exec.uid); OFF(struct mdw_cmd_in, exec.priority);
OFF(struct mdw_cmd_in, exec.hardlimit); OFF(struct mdw_cmd_in, exec.softlimit);
OFF(struct mdw_cmd_in, exec.power_plcy); OFF(struct mdw_cmd_in, exec.num_subcmds);
OFF(struct mdw_cmd_in, exec.subcmd_infos); OFF(struct mdw_cmd_in, exec.adj_matrix);
OFF(struct mdw_cmd_in, exec.fence); OFF(struct mdw_cmd_in, exec.exec_infos);
OFF(struct mdw_cmd_in, exec.num_links); OFF(struct mdw_cmd_in, exec.links);
OFF(struct mdw_cmd_in, exec.inference_ms); OFF(struct mdw_cmd_in, exec.tolerance_ms);
OFF(struct mdw_cmd_in, exec.is_dtime_set); OFF(struct mdw_cmd_in, exec.u_pid);
SZ(struct mdw_subcmd_info); SZ(struct mdw_subcmd_cmdbuf);
SZ(struct mdw_subcmd_link_v1); SZ(struct mdw_cmd_exec_info);
SZ(struct mdw_subcmd_exec_info); SZ(union mdw_util_args);
SZ(union mdw_ext_hs_args); SZ(union mdw_ext_cmd_args);
OFF(struct mdw_subcmd_info, num_cmdbufs); OFF(struct mdw_subcmd_info, cmdbufs);
OFF(struct mdw_subcmd_cmdbuf, handle); OFF(struct mdw_subcmd_cmdbuf, size);
OFF(struct mdw_subcmd_cmdbuf, align); OFF(struct mdw_subcmd_cmdbuf, direction);
P("ioctl_handshake=%u", (unsigned)APU_MDW_IOCTL_HANDSHAKE);
P("ioctl_mem=%u", (unsigned)APU_MDW_IOCTL_MEM);
P("ioctl_cmd=%u", (unsigned)APU_MDW_IOCTL_CMD_V4);
P("ioctl_util=%u", (unsigned)APU_MDW_IOCTL_UTIL);
P("ioctl_ext_hs=%u", (unsigned)APU_MDW_EXT_IOCTL_HS);
P("ioctl_ext_cmd=%u", (unsigned)APU_MDW_EXT_IOCTL_CMD);
return 0;
}
EOF

gcc -std=c11 -Wall -Wextra -Werror -o "$OUT/abi-dump-kernel" "$OUT/abi-dump-kernel.c"
gcc -std=c11 -Wall -Wextra -Werror -I"$ABI" -o "$OUT/abi-dump-user" "$OUT/abi-dump-user.c"
"$OUT/abi-dump-kernel" > "$OUT/abi-kernel.txt"
"$OUT/abi-dump-user" > "$OUT/abi-user.txt"
if ! diff -u "$OUT/abi-kernel.txt" "$OUT/abi-user.txt" > "$OUT/abi.diff"; then
	echo "ABI MISMATCH between userspace apu-mdw-abi.h and kernel mtk_apu.h:"
	cat "$OUT/abi.diff"
	echo "KERNEL_ABI_CHECK: FAIL"
	exit 1
fi
echo "layout parity: PASS ($(wc -l < "$OUT/abi-user.txt") fields identical)"

DEFECTS=""
if [ -r "$KMDW" ]; then
	FIXED_ALLOC=$(grep -n "alloc_size = PAGE_ALIGN(size)" "$KMDW" | cut -d: -f1 | tr '\n' ',' | sed 's/,$//' || true)
	FIXED_FIELD=$(grep -n "mem->alloc_size = alloc_size" "$KMDW" | cut -d: -f1 | tr '\n' ',' | sed 's/,$//' || true)
	FIXED_MAP=$(grep -n "size != mem->size && size != mem->alloc_size" "$KMDW" | cut -d: -f1 | tr '\n' ',' | sed 's/,$//' || true)
	OLD_K1=$(grep -nE '^[[:space:]]*size = PAGE_ALIGN\(size\);' "$KMDW" | cut -d: -f1 | tr '\n' ',' | sed 's/,$//' || true)
	OLD_K3=$(grep -nE 'size && size != mem->size\)' "$KMDW" | cut -d: -f1 | tr '\n' ',' | sed 's/,$//' || true)
	K1=$(grep -n "ctx->exec_mem->size != ctx->exec_size" "$KMDW" | cut -d: -f1 | tr '\n' ',' | sed 's/,$//' || true)
	K2=$(grep -n "mem->size != cb->size" "$KMDW" | cut -d: -f1 | tr '\n' ',' | sed 's/,$//' || true)
	if [ -n "$FIXED_ALLOC" ] && [ -n "$FIXED_FIELD" ] && [ -n "$FIXED_MAP" ] && [ -z "$OLD_K1" ] && [ -z "$OLD_K3" ]; then
		echo "AUDIT: page-align ABI fixed: logical mem->size + PAGE_ALIGN mem->alloc_size (alloc_size=PAGE_ALIGN line $FIXED_ALLOC, mem->alloc_size line $FIXED_FIELD, MAP line $FIXED_MAP)"
		echo "AUDIT: K1/K2 exact-size checks now use logical mem->size (exec line ${K1:-none}, cmdbuf line ${K2:-none}); DMA/dma-buf use mem->alloc_size"
		echo "KERNEL_ABI_CHECK: PASS (fixed page-align ABI)"
	else
		[ -n "$K1" ] && DEFECTS="$DEFECTS K1(line $K1)"
		[ -n "$K2" ] && DEFECTS="$DEFECTS K2(line $K2)"
		[ -n "$OLD_K3" ] && DEFECTS="$DEFECTS K3(line $OLD_K3)"
		if [ -n "$OLD_K1" ]; then
			echo "AUDIT K1 PRESENT: mdw_mem_alloc_ioctl PAGE_ALIGNs size (line $OLD_K1) while mdw_cmd_ctx_alloc requires exec_mem->size == exec_size (line ${K1:-none}): CMD RUN returns -EINVAL"
		fi
		if [ -n "$K2" ]; then
			echo "AUDIT K2 PRESENT: CMD cmdbuf validation requires mem->size == cb->size (line $K2) against a PAGE_ALIGNed allocation; CMD RUN returns -EINVAL"
		fi
		if [ -n "$OLD_K3" ]; then
			echo "AUDIT K3 PRESENT: MAP rejects non-page-aligned map.size (line $OLD_K3)"
		fi
		if [ -n "$DEFECTS" ]; then
			if [ "$REQUIRE_FIXES" = 1 ]; then
				echo "KERNEL_ABI_CHECK: FAIL (--require-kernel-fixes; defects:$DEFECTS)"
				exit 1
			fi
			echo "KERNEL_ABI_CHECK: PASS with known kernel defects:$DEFECTS (old branch)"
		elif [ "$REQUIRE_FIXES" = 1 ]; then
			echo "KERNEL_ABI_CHECK: FAIL (--require-kernel-fixes; fixed alloc_size split not detected)"
			exit 1
		else
			echo "AUDIT: page-align split not detected and old defect patterns absent (inspect $KMDW)"
			echo "KERNEL_ABI_CHECK: PASS (layout only; ABI state unknown)"
		fi
	fi
else
	echo "AUDIT: kernel driver source not found ($KMDW); defect scan skipped"
	echo "KERNEL_ABI_CHECK: FAIL"
	exit 1
fi
