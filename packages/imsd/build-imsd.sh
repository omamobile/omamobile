#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Plain-clang build of Catcrafts imsd (C++26 modules, import std) without
# crafter-build, for glibc (Arch Linux ARM). Mirrors project.cpp's products:
#   core = Imsd + partitions, bus = ImsdBus, imsd = main+core+bus,
#   imsd-pcscf = pcscf+core, imsd-ofonod = ofonod+bus, imsd-dialerd, imsd-media.
# Usage: build-imsd.sh <srcdir> <outdir>
# Env: CXX (clang++), XFLAGS (e.g. --target=aarch64-unknown-linux-gnu --sysroot=DIR),
#      CXXFLAGS/LDFLAGS (from makepkg), SYSROOT (prefix for glib include dirs), JOBS.
set -eu
src=$(cd "$1" && pwd); out=$2; mkdir -p "$out"; out=$(cd "$out" && pwd)
CXX=${CXX:-clang++}; XFLAGS=${XFLAGS:-}; SYSROOT=${SYSROOT:-}
STD=${STDCPPM:-$SYSROOT/usr/share/libc++/v1/std.cppm}
# makepkg's CXXFLAGS may carry gcc-only bits; keep -O/-g/-f*/-D/-march only
cf=""; for f in ${CXXFLAGS:--O2}; do case $f in -O*|-g*|-fstack*|-fno-plt|-fcf-*|-D*|-march=*|-mtune=*|-fexceptions|-fno-omit-frame-pointer|-mno-omit-leaf-frame-pointer) cf="$cf $f";; esac; done
lf=""; for f in ${LDFLAGS:-}; do case $f in -Wl,*) lf="$lf $f";; esac; done
C="$CXX $XFLAGS -std=c++26 -stdlib=libc++ -fPIC $cf -fprebuilt-module-path=$out -Wno-reserved-module-identifier -Wno-unused-command-line-argument"
GIO="-I$SYSROOT/usr/include/glib-2.0 -I$SYSROOT/usr/lib/glib-2.0/include"
GIOL="-lgio-2.0 -lgobject-2.0 -lglib-2.0"
L="$CXX $XFLAGS -stdlib=libc++ -fuse-ld=lld -pie $lf"
cd "$out"
pc() { # precompile interface <src> <pcm-name> [extra]
  echo "  PCM $2"; $C ${3:-} --precompile "$1" -o "$2.pcm"
  $C -c "$2.pcm" -o "$2.o"; }
pc "$STD" std
for p in Util Sip Sdp Sms Aka Ipsec Qmi Messages Engine; do
  pc "$src/interfaces/Imsd-$p.cppm" "Imsd-$p"; done
pc "$src/interfaces/Imsd.cppm" Imsd
pc "$src/interfaces/ImsdBus.cppm" ImsdBus "$GIO"
# per-call helper processes of imsd-media (0002 patch); not part of core
pc "$src/interfaces/ImsdProc.cppm" ImsdProc
CORE="Imsd.o Imsd-Util.o Imsd-Sip.o Imsd-Sdp.o Imsd-Sms.o Imsd-Aka.o Imsd-Ipsec.o Imsd-Qmi.o Imsd-Messages.o Imsd-Engine.o"
cc() { echo "  CXX $1"; $C ${2:-} -c "$src/implementations/$1.cpp" -o "$1.o"; }
cc main "$GIO"; cc pcscf; cc ofonod "$GIO"; cc dialerd "$GIO"; cc media
echo "  LD imsd";        $L main.o $CORE ImsdBus.o std.o -o imsd $GIOL -lpthread
echo "  LD imsd-pcscf";  $L pcscf.o $CORE std.o -o imsd-pcscf
echo "  LD imsd-ofonod"; $L ofonod.o ImsdBus.o std.o -o imsd-ofonod $GIOL
echo "  LD imsd-dialerd";$L dialerd.o std.o -o imsd-dialerd $GIOL
echo "  LD imsd-media";  $L media.o ImsdProc.o std.o -o imsd-media -ldl -lpthread
# unit tests (tests/<Partition>/main.cpp against core); BUILD_TESTS=1 builds
# test-<name>, run them with check-imsd.sh on the target (or under qemu)
if [ "${BUILD_TESTS:-0}" = 1 ]; then for t in "$src"/tests/*/main.cpp; do
  n=$(basename "$(dirname "$t")"); echo "  TEST $n"
  $C -c "$t" -o "test-$n.o"; $L "test-$n.o" $CORE ImsdProc.o std.o -o "test-$n" -lpthread; done; fi
echo "built: imsd imsd-pcscf imsd-ofonod imsd-dialerd imsd-media"
