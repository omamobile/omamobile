# SPDX-License-Identifier: MIT
# Native glibc build of apu-mdw-client + mdw_proto tests. Build artifacts go
# outside the repo by default; only sources are tracked.
CC ?= cc
OUT ?= ${HOME}/.cache/omamobile/npu-bringup/build
ABI_DIR ?= ../../user-tools
CFLAGS ?= -O2 -g -std=c11 -Wall -Wextra -Werror -I$(ABI_DIR) -I.
COMMON_SRC := mdw_proto.c
CLIENT_SRC := apu-mdw-client.c
PROTO_TEST_SRC := test-mdw-proto.c

.PHONY: all test clean aarch64-check proto-test

all: $(OUT)/apu-mdw-client $(OUT)/test-mdw-proto $(OUT)/mdw-proto-tool $(OUT)/npu-file

$(OUT)/apu-mdw-client: $(CLIENT_SRC) $(COMMON_SRC) mdw_proto.h $(ABI_DIR)/apu-mdw-abi.h
	mkdir -p $(OUT)
	$(CC) $(CFLAGS) -o $@ $(CLIENT_SRC) $(COMMON_SRC)

$(OUT)/test-mdw-proto: $(PROTO_TEST_SRC) $(COMMON_SRC) mdw_proto.h $(ABI_DIR)/apu-mdw-abi.h
	mkdir -p $(OUT)
	$(CC) $(CFLAGS) -o $@ $(PROTO_TEST_SRC) $(COMMON_SRC)

$(OUT)/mdw-proto-tool: mdw-proto-tool.c $(COMMON_SRC) mdw_proto.h $(ABI_DIR)/apu-mdw-abi.h
	mkdir -p $(OUT)
	$(CC) $(CFLAGS) -o $@ mdw-proto-tool.c $(COMMON_SRC)

$(OUT)/npu-file: npu-file.c
	mkdir -p $(OUT)
	$(CC) $(CFLAGS) -static -o $@ npu-file.c

# Static aarch64 LP64 ABI layout check: clang freestanding, no sysroot needed.
aarch64-check:
	@mkdir -p $(OUT)
	@printf '%s\n' \
	  '/* SPDX-License-Identifier: GPL-2.0-or-later */' \
	  '#include "apu-mdw-abi.h"' \
	  'int abi_check(void) { return (int)sizeof(union mdw_cmd_args); }' \
	  > $(OUT)/abi-layout-check.c
	clang --target=aarch64-linux-gnu -ffreestanding -nostdinc \
	  -isystem "$$(clang -print-resource-dir)/include" -I$(ABI_DIR) \
	  -c $(OUT)/abi-layout-check.c -o $(OUT)/abi-layout-check-aarch64.o
	@echo "ok: aarch64 LP64 _Static_asserts compiled"

proto-test: $(OUT)/test-mdw-proto
	$(OUT)/test-mdw-proto

test: all
	OUT=$(OUT) ./test-apu-mdw.sh

clean:
	rm -rf $(OUT)
