#!/bin/bash
# SPDX-License-Identifier: MIT
# build.sh - offline build of the oulu NPU userspace bring-up tools.
# No phone/USB/adb/fastboot; all artifacts go outside the repository.
set -euo pipefail
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
NPU=$(cd -- "$HERE/.." && pwd)
OUT=${OUT:-${HOME}/.cache/omamobile/npu-bringup/build}
mkdir -p "$OUT"

echo "== native glibc client + mdw_proto tests -> $OUT"
make -C "$HERE/native" OUT="$OUT" all

echo "== firmware segment loader selftest (synthetic image)"
python3 "$NPU/firmware-tools/load_apusys_segments.py" --selftest

NDK=${ANDROID_NDK:-/opt/android-sdk/ndk/28.2.13676358}
NDK_CLANG="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang"
if [ -x "$NDK_CLANG" ]; then
	echo "== bionic npu-probe + static npu-file (NDK, optional)"
	make -C "$HERE/bionic" OUT="$OUT" NDK="$NDK"
else
	echo "== bionic npu-probe skipped (NDK clang not installed at $NDK_CLANG)"
fi
echo "BUILD OK: $OUT"
