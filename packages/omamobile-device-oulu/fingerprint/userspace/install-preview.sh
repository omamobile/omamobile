#!/bin/bash
# SPDX-License-Identifier: MIT
# Preview where the shipped omamobile-device-oulu package install stages
# this fingerprint userspace. Nothing is installed on the running system and no
# vendor wants links, systemctl enable or TEE/sensor operations are made;
# DESTDIR must be absolute and not "/".
#   install-preview.sh DESTDIR
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
dest=${1:?Usage: install-preview.sh DESTDIR}
[[ $dest == /* && $dest != "/" ]] || { echo "Use an absolute staging directory" >&2; exit 1; }
stage() { install -Dm"$1" "$2" "$dest/$3"; }
lib=/usr/lib/omamobile-fingerprint-oulu

stage 755 bin/omamobile-foulu-chroot "$lib/omamobile-foulu-chroot"
stage 755 bin/omamobile-foulu-init "$lib/omamobile-foulu-init"
stage 755 bin/omamobile-foulu-bridge "$lib/omamobile-foulu-bridge"
stage 755 bin/omamobile-foulu-ctl "$lib/omamobile-foulu-ctl"
stage 755 bin/omamobile-foulu-pam "$lib/omamobile-foulu-pam"
stage 755 bin/omamobile-foulu-discover "$lib/omamobile-foulu-discover"
stage 755 bin/omamobile-foulu-enable "$lib/omamobile-foulu-enable"
stage 755 ../on-device-validate.sh "$lib/omamobile-foulu-validate"
stage 755 ../tools/chroot_closure_check.py \
  usr/share/omamobile/device-oulu/fingerprint-tools/chroot_closure_check.py
stage 755 ../tools/tee_args_gen.py \
  usr/share/omamobile/device-oulu/fingerprint-tools/tee_args_gen.py
stage 755 ../tools/mclf_inspect.py \
  usr/share/omamobile/device-oulu/fingerprint-tools/mclf_inspect.py
stage 644 ../CHROOT-HAL-CLOSURE.md \
  usr/share/doc/omamobile-device-oulu/fingerprint/CHROOT-HAL-CLOSURE.md
stage 644 ../USERSPACE-PLAN.md \
  usr/share/doc/omamobile-device-oulu/fingerprint/USERSPACE-PLAN.md
stage 644 ../VALIDATION-RUNBOOK.md \
  usr/share/doc/omamobile-device-oulu/fingerprint/VALIDATION-RUNBOOK.md
stage 644 README.md \
  usr/share/doc/omamobile-device-oulu/fingerprint/userspace/README.md
stage 644 HAL-PROTOCOL.md \
  usr/share/doc/omamobile-device-oulu/fingerprint/userspace/HAL-PROTOCOL.md
stage 644 vendor/udev/rules.d/90-omamobile-fingerprint-oulu.rules \
  usr/lib/udev/rules.d/90-omamobile-fingerprint-oulu.rules
stage 644 vendor/systemd/system/omamobile-fp-oulu.service \
  usr/lib/systemd/system/omamobile-fp-oulu.service
stage 644 vendor/systemd/system/fprintd.service.d/omamobile-oulu-fprintd.conf \
  usr/lib/systemd/system/fprintd.service.d/omamobile-oulu-fprintd.conf
stage 755 vendor/systemd/system-sleep/omamobile-oulu-fprintd-resume \
  usr/lib/systemd/system-sleep/omamobile-oulu-fprintd-resume
stage 644 vendor/pam.d/omarchy-lock-fingerprint \
  etc/pam.d/omarchy-lock-fingerprint
echo "staged oulu fingerprint userspace preview in $dest"
