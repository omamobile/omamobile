# SPDX-License-Identifier: MIT
# Builds the bionic (aarch64) pieces of the vendor chroot on the computer
# (the phone has no bionic toolchain) into prebuilt/, which the package
# installs. prebuilt/ is not committed: run this before tools/repo-build.
#   prebuilt/omamobile-fp-shim.so  the preload shim (source: fingerprint/shim)
#   prebuilt/stubs/*.so            stand-ins and preloads for the gnss profile
#   prebuilt/omamobile-gnss-client the Pixel 9a GNSS HAL client (gnss-slsi profile)
#
#   make NDK=/opt/android-ndk          (Android NDK r27 or later; the
#                                       pinned one: tools/fetch-ndk
#                                       --accept-google-terms, then
#                                       make NDK="$(tools/fetch-ndk --print)")
#   make CLANG=... BIONIC=... BINDER=... CHROOT=...
#                                      (no NDK: an Android clang with lld,
#                                       such as the kernel's pinned one,
#                                       AOSP's bionic/libc (headers and
#                                       arch-common's crtbegin.c) and
#                                       frameworks/native's
#                                       libs/binder/ndk, linked against an
#                                       extracted chroot's libraries)
#
# Installed on the phone under /usr/lib/omamobile-vendor/ by omamobile-gnss.

API      ?= 35
OUT      ?= prebuilt
CFLAGS   ?= -O2
WARN     := -Wall -Wextra -Werror
SHIM_SRC := ../../../fingerprint/shim/omamobile-fp-shim.c
STUB     := $(OUT)/stubs/libcom.android.tethering.connectivity_native.so
SITRIL   := $(OUT)/stubs/libomamobile-sitril-gps.so
CLIENT   := $(OUT)/omamobile-gnss-client

ifdef NDK
CC       := $(NDK)/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android$(API)-clang
LIBS     := -ldl
STUBLIBS :=
CLIENTLIBS := -lbinder_ndk -ldl
else ifdef BIONIC
CC       := $(CLANG) --target=aarch64-linux-android$(API) -nostdinc \
	    -isystem $(BIONIC)/include -isystem $(BIONIC)/kernel/uapi \
	    -isystem $(BIONIC)/kernel/uapi/asm-arm64 \
	    -isystem $(BIONIC)/kernel/android/uapi \
	    -isystem $(shell $(CLANG) -print-resource-dir)/include
LIBS     := -nostdlib $(CHROOT)/apex/com.android.runtime/lib64/bionic/libc.so \
	    $(CHROOT)/apex/com.android.runtime/lib64/bionic/libdl.so
STUBLIBS := -nostdlib
CLIENTLIBS := $(LIBS) $(CHROOT)/system/lib64/libbinder_ndk.so
# No NDK sysroot: the client's start-up objects are built here, crtbegin
# from bionic's source and crtend (the .eh_frame terminator) from ours,
# and the binder NDK headers come from frameworks/native.
CC       += -fuse-ld=lld -isystem $(BINDER)/include_ndk -isystem $(BINDER)/include_platform
CRTBEGIN := $(OUT)/crt/crtbegin_dynamic.o
CRTEND   := $(OUT)/crt/crtend_android.o
CLIENTLD := -Wl,--dynamic-linker=/system/bin/linker64
else
$(error set NDK=<android-ndk> or CLANG=, BIONIC=, BINDER= and CHROOT=)
endif

all: $(OUT)/omamobile-fp-shim.so $(STUB) $(SITRIL) $(CLIENT)

$(OUT)/omamobile-fp-shim.so: $(SHIM_SRC)
	@mkdir -p $(OUT)
	$(CC) $(CFLAGS) $(WARN) -fPIC -fvisibility=hidden -shared \
		-Wl,--no-undefined -Wl,-soname,omamobile-fp-shim.so -o $@ $< $(LIBS)

$(STUB): stubs/connectivity_native_stub.c stubs/connectivity_native_stub.map
	@mkdir -p $(OUT)/stubs
	$(CC) $(CFLAGS) $(WARN) -fPIC -fvisibility=hidden -shared \
		-Wl,--version-script=stubs/connectivity_native_stub.map \
		-Wl,-soname,$(notdir $@) -o $@ $< $(STUBLIBS)

$(SITRIL): stubs/sitril_gps_stub.c
	@mkdir -p $(OUT)/stubs
	$(CC) $(CFLAGS) $(WARN) -fPIC -fvisibility=hidden -shared \
		-Wl,-soname,$(notdir $@) -o $@ $< $(STUBLIBS)

$(CLIENT): gnss-aidl/omamobile-gnss-client.c $(CRTBEGIN) $(CRTEND)
	@mkdir -p $(OUT)
	$(CC) $(CFLAGS) $(WARN) $(if $(CRTBEGIN),-fPIE -pie $(CLIENTLD)) -o $@ $(CRTBEGIN) $< $(CLIENTLIBS) $(CRTEND)

$(OUT)/crt/crtbegin_dynamic.o: $(BIONIC)/arch-common/bionic/crtbegin.c
	@mkdir -p $(OUT)/crt
	$(CC) $(CFLAGS) -Wno-unused-command-line-argument -fPIE -c -o $@ $<

$(OUT)/crt/crtend_android.o: crt/crtend_android.S
	@mkdir -p $(OUT)/crt
	$(CC) -Wno-unused-command-line-argument -c -o $@ $<

clean:
	rm -f $(OUT)/*.so $(OUT)/stubs/*.so $(CLIENT) $(OUT)/crt/*.o

.PHONY: all clean
