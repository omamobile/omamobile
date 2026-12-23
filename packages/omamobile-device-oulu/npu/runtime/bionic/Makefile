# SPDX-License-Identifier: MIT
# Build the bionic NPU probe with the Android NDK (no vendor headers or
# libraries needed). Output stays outside the repository.
NDK ?= /opt/android-sdk/ndk/28.2.13676358
CC := $(NDK)/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang
OUT ?= /tmp/opencode/npu-runtime/build

all: $(OUT)/npu-probe

$(OUT)/npu-probe: npu-probe.c
	mkdir -p $(OUT)
	$(CC) -O2 -Wall -Wextra -Werror -o $@ $< -ldl

clean:
	rm -f $(OUT)/npu-probe
