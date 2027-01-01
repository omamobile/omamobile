#!/bin/bash
# SPDX-License-Identifier: MIT
# On-device validation driver for the oulu fingerprint/FF-A bring-up gates.
# Run this ON the XT2519V itself (serial console or SSH) once Omarchy boots;
# it never talks to USB/adb/fastboot and never writes persist, mcRegistry,
# RPMB or any device/block node.  The identity gate (XT2519V) is enforced by
# omamobile-foulu-discover from /proc/device-tree/model where readable.
#
#   on-device-validate.sh --stage all-readonly
#   on-device-validate.sh --stage t2 --allow-tee-ioctl   # explicit T2 gate only
#   on-device-validate.sh --root FIXTURE --stage t0      # offline fixture test
#
# Stages:
#   t0     FF-A bus/partitions visible (mobicore node disabled, no driver)
#   t1     kinibi module bound over FF-A, /dev/mobicore{, -user} created
#   t2     admin GET_INFO 10.0 + TEE MC_IO_VERSION (opens /dev/mobicore once;
#          requires --allow-tee-ioctl and root, and refuses a running daemon)
#   sensor exactly one sensor node, driver bound, vendor config sane
#   prep   opt-in marker/vendor/no-daemon checks + chroot precondition check
#   all-readonly = t0, t1, sensor, prep (no ioctl, no sensor open)
#
# Full gated sequence, expected evidence, stop conditions and rollback are in
# packages/omamobile-device-oulu/fingerprint/VALIDATION-RUNBOOK.md.
set -euo pipefail
DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
DISCOVER=${OMAMOBILE_FOULU_DISCOVER:-}
if [[ -z $DISCOVER ]]; then
  if [[ -x $DIR/userspace/bin/omamobile-foulu-discover ]]; then
    DISCOVER=$DIR/userspace/bin/omamobile-foulu-discover
  elif [[ -x /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-discover ]]; then
    DISCOVER=/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-discover
  else
    echo "on-device-validate: omamobile-foulu-discover not found" >&2
    exit 2
  fi
fi
CHROOT_RUNNER=$DIR/userspace/bin/omamobile-foulu-chroot
if [[ ! -x $CHROOT_RUNNER && -x /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-chroot ]]; then
  CHROOT_RUNNER=/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-chroot
fi

stage=
root=
allow_tee_ioctl=0
while (($#)); do
  case $1 in
    --stage) stage=${2:?--stage needs a value}; shift 2 ;;
    --stage=*) stage=${1#--stage=}; shift ;;
    --root) root=${2:?--root needs a directory}; shift 2 ;;
    --root=*) root=${1#--root=}; shift ;;
    --allow-tee-ioctl) allow_tee_ioctl=1; shift ;;
    -h|--help|-help)
      sed -n '2,29p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "on-device-validate: unknown argument: $1" >&2; exit 2 ;;
  esac
done
stage=${stage:-all-readonly}
if [[ -n $root && ! -d $root ]]; then
  echo "on-device-validate: no fixture root $root" >&2; exit 2
fi
command -v python3 >/dev/null || { echo "on-device-validate: python3 missing" >&2; exit 2; }

discover() {
  if [[ -n $root ]]; then
    python3 "$DISCOVER" --root "$root" "$@"
  else
    python3 "$DISCOVER" "$@"
  fi
}

run_stage() {
  local s=$1
  case $s in
    t0)
      echo "=== T0: FF-A bus read-only discovery ==="
      discover --gate t0
      ;;
    t1)
      echo "=== T1: Kinibi module/probe discovery (no daemon/TA) ==="
      discover --gate t1
      ;;
    sensor)
      echo "=== F0: sensor node / driver bound discovery (does not open) ==="
      discover --gate sensor
      ;;
    prep)
      echo "=== FP2 prep: opt-in marker, vendor, daemon and chroot checks ==="
      discover --gate prep
      if [[ -z $root && -x $CHROOT_RUNNER ]]; then
        echo "--- omamobile-foulu-chroot check (read-only) ---"
        bash "$CHROOT_RUNNER" check || return 1
      fi
      ;;
    t2)
      echo "=== T2: admin GET_INFO + TEE MC_IO_VERSION (opens /dev/mobicore) ==="
      if [[ $allow_tee_ioctl != 1 ]]; then
        echo "REFUSED: --stage t2 requires --allow-tee-ioctl (gate T2 only;" \
             "never before T1 passed, no mcDriverDaemon running)" >&2
        return 2
      fi
      if [[ -n $root ]]; then
        echo "on-device-validate: T2 ioctl probe cannot run on a fixture root" >&2
        return 2
      fi
      if [[ $(id -u) != 0 ]]; then
        echo "REFUSED: --stage t2 needs root to open /dev/mobicore (0600)" >&2
        return 2
      fi
      echo "--- T1 prerequisite gate (must pass before opening /dev/mobicore) ---"
      if ! discover --gate t1; then
        echo "REFUSED: T1 prerequisite gate failed; not opening /dev/mobicore" >&2
        return 1
      fi
      echo "NOTE: opening /dev/mobicore triggers mobicore_start() and attaches"
      echo "the TEE over FF-A; this does GET_INFO/version only, no TA session,"
      echo "no mcDriverDaemon, no persist/RPMB write. Have a log stream and"
      echo "dead-man ready. See VALIDATION-RUNBOOK.md T2."
      discover --gate t2 --tee-ioctl
      ;;
    all-readonly)
      local rc=0
      for s in t0 t1 sensor prep; do
        run_stage "$s" || rc=1
      done
      return "$rc"
      ;;
    *)
      echo "on-device-validate: unknown stage '$s'" >&2
      return 2
      ;;
  esac
}

run_stage "$stage"
