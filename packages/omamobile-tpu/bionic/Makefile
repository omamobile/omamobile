# SPDX-License-Identifier: MIT
# The Edge TPU stack's bionic (aarch64 Android) programs, built with clang and
# lld alone (no Android NDK) by the package's build(): every source is
# freestanding (no libc headers, its own _start calling bionic's __libc_init),
# and links against stubs of the libraries it names, generated here from
# symbol lists. Nothing of Google's or the NDK's is used. The package installs
# OUT under /usr/lib/omamobile-tpu/bionic/ (laid out as in the vendor chroot)
# and omamobile-tpu-stack copies it into the chroot at every start.
#
#   make [CLANG=clang] [OUT=prebuilt]
#
#   system/lib64/liblogstderr.so    liblog's writers to stderr (android-log-stderr.c)
#   system/lib64/libselinuxshim.so  servicemanager's SELinux calls allowed, and
#                                   binder without contexts (android-selinux-allow.c,
#                                   no SELinux here)
#   vendor/bin/tpu-svcwait          waits for a binder service (the chain's readiness)
#   vendor/bin/tpu-compile      runs Google's TPU compiler on a model (tpu-compile.c)
#   vendor/bin/tpu-server     the inference server (tpu-server.c)

CLANG    ?= clang
OUT      ?= prebuilt
TARGET   := --target=aarch64-linux-android
SHARED   := $(TARGET)30 -O2 -fPIC -shared -fno-stack-protector -nostdlib -fuse-ld=lld
FREE     := $(TARGET)35 -O2 -ffreestanding -fno-builtin -fno-stack-protector \
	    -fPIE -pie -nostdlib -fuse-ld=lld -Wl,--dynamic-linker=/system/bin/linker64

# The functions each library provides to these programs, with bionic's symbol
# versions: the Android linker binds an unversioned reference differently,
# and Google's runtime then refuses the device ("Incorrect driver provider").
# liblog and libm are named as the runtime expects them loaded.
LIBC_SYMS   := __errno __libc_init atoi atol clock_gettime close free getenv lseek malloc \
	       memcmp memcpy mprotect nanosleep open read strtoul syscall unlink write
LIBC_O_SYMS := mallopt
LIBDL_SYMS  := dladdr dlerror dlopen dlsym

LOG      := $(OUT)/system/lib64/liblogstderr.so
SELINUX  := $(OUT)/system/lib64/libselinuxshim.so
SVCWAIT  := $(OUT)/vendor/bin/tpu-svcwait
COMPILE  := $(OUT)/vendor/bin/tpu-compile
SERVER   := $(OUT)/vendor/bin/tpu-server
STUBS    := $(OUT)/.stub
STUBLIBS := $(STUBS)/libc.so $(STUBS)/libdl.so $(STUBS)/libm.so $(STUBS)/liblog.so $(STUBS)/libedgetpu_util.so

all: $(LOG) $(SELINUX) $(SVCWAIT) $(COMPILE) $(SERVER)

$(LOG): android-log-stderr.c
	@mkdir -p $(@D)
	$(CLANG) $(SHARED) -Wl,-soname,liblogstderr.so -o $@ $<

$(SELINUX): android-selinux-allow.c android-selinux-allow.map $(STUBS)/libc.so $(STUBS)/libdl.so
	@mkdir -p $(@D)
	$(CLANG) $(SHARED) -Wl,--version-script=android-selinux-allow.map \
		-Wl,-soname,libselinuxshim.so -L$(STUBS) -o $@ $< -ldl -lc

# stub(NAME, SYMBOLS, VERSIONS): a library with the soname NAME that defines
# SYMBOLS, with the version script VERSIONS when one is given
define stub
	@mkdir -p $(@D)
	printf '%s\n' $(foreach s,$(2),"void $(s)(void) {}") > $(@:.so=.c)
	printf '%s\n' $(3) > $(@:.so=.map)
	$(CLANG) $(SHARED) -fno-builtin -w -Wl,-soname,$(1) $(if $(3),-Wl$(comma)--version-script=$(@:.so=.map)) -o $@ $(@:.so=.c)
endef
comma := ,
$(STUBS)/libc.so: Makefile
	$(call stub,libc.so,$(LIBC_SYMS) $(LIBC_O_SYMS),"LIBC { global: $(addsuffix ;,$(LIBC_SYMS)) local: *; };" "LIBC_O { global: $(addsuffix ;,$(LIBC_O_SYMS)) } LIBC;")
$(STUBS)/libdl.so: Makefile
	$(call stub,libdl.so,$(LIBDL_SYMS),"LIBC { global: $(addsuffix ;,$(LIBDL_SYMS)) local: *; };")
$(STUBS)/libm.so: Makefile
	$(call stub,libm.so,)
$(STUBS)/liblog.so: Makefile
	$(call stub,liblog.so,)
# Google's runtime: the functions the server declares
DARWINN_SYMS = $(sort $(shell grep -oE '^extern [^ ]+ [*]?Darwinn[A-Za-z0-9_]+' tpu-server.c | grep -oE 'Darwinn[A-Za-z0-9_]+'))
$(STUBS)/libedgetpu_util.so: tpu-server.c
	$(call stub,libedgetpu_util.so,$(DARWINN_SYMS))

$(SVCWAIT): tpu-svcwait.c $(STUBLIBS)
	@mkdir -p $(@D)
	$(CLANG) $(FREE) -L$(STUBS) -o $@ $< -ldl -lc

# The compiler finds ashmem through dlsym(RTLD_DEFAULT): tpu-compile exports
# memfd-backed versions, so they must be in its dynamic symbol table.
$(COMPILE): tpu-compile.c sha256.h $(STUBLIBS)
	@mkdir -p $(@D)
	$(CLANG) $(FREE) -Wl,--export-dynamic -L$(STUBS) -o $@ $< -lc -lm -ldl

# The server answers ro.board.platform for Google's runtime: its
# __system_property_get must be in the dynamic symbol table to interpose libc's.
$(SERVER): tpu-server.c $(STUBLIBS)
	@mkdir -p $(@D)
	$(CLANG) $(FREE) -Wl,--export-dynamic-symbol=__system_property_get -L$(STUBS) -o $@ $< -llog -lc -lm -ldl -ledgetpu_util

clean:
	rm -rf $(OUT)

.PHONY: all clean
