# SPDX-License-Identifier: MIT
# Build the bionic NPU probe with the Android NDK (no vendor headers or
# libraries needed). Output stays outside the repository.
NDK ?= /opt/android-sdk/ndk/28.2.13676358
CC := $(NDK)/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang
OUT ?= ${HOME}/.cache/omamobile/npu-runtime/build

all: $(OUT)/npu-probe $(OUT)/npu-file

$(OUT)/npu-probe: npu-probe.c
	mkdir -p $(OUT)
	$(CC) -O2 -Wall -Wextra -Werror -o $@ $< -ldl

$(OUT)/npu-file: ../native/npu-file.c
	mkdir -p $(OUT)
	$(CC) -O2 -Wall -Wextra -Werror -static -o $@ $<

clean:
	rm -f $(OUT)/npu-probe $(OUT)/npu-file
