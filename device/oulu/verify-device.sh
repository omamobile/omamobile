#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# verify-device.sh — identity gate for the Moto Edge 2025 XT2519V (oulu).
#
# Rule: ALWAYS verify and explicitly select the XT2519V before ANY adb/fastboot/
# USB/preloader/flash/push/capture/test operation. Other phones/tablets may be
# attached at the same time (the user works on other devices): match the
# XT2519V by product/fingerprint, never default to "the only device".
#
# Checks:
#   - ADB: scan all attached ADB devices; select the unique device with
#          ro.product.device == oulu and ro.build.fingerprint starting
#          motorola/oulu_g_sys/oulu(.|:). Other devices are ignored.
#   - fastboot: scan all fastboot devices; select the unique device whose
#          `getvar product` == oulu. Other devices are ignored.
#   - Preloader/BROM (0e8d:2000 / 0e8d:0003): cannot self-report a product.
#          If a prior identity gate recorded the XT2519V USB port, require the
#          preloader on that same physical port; otherwise require exactly one
#          MediaTek preloader/BROM device. Always requires explicit human
#          confirmation via CONFIRM_XT2519V=1.
#
# --env PATH writes owner-only shell variables for explicit selection:
#   XT2519V_MODE=adb|fastboot|preloader
#   XT2519V_SERIAL=...        (ADB/fastboot; use adb -s / fastboot -s)
#   XT2519V_USB_PORT=1-4      (physical bus-port, when known)
#
# Never prints serial numbers, IMEI/MEID, or tokens.
# Exit: 0 = verified XT2519V; 1 = wrong/ambiguous XT2519V match; 3 = no
#       XT2519V / preloader not explicitly confirmed; 2 = usage error.
set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_OUT=""
NO_ADB=0
NO_FASTBOOT=0
args=("$@")
i=0
while [ "$i" -lt "${#args[@]}" ]; do
  a="${args[$i]}"
  case "$a" in
    -h|--help)
      awk 'NR == 1 { next } /^#/ { sub(/^# ?/, ""); print; next } { exit }' "$0"
      exit 0 ;;
    --env)
      i=$((i + 1))
      if [ "$i" -ge "${#args[@]}" ]; then
        echo "verify-device: --env requires a path" >&2; exit 2
      fi
      ENV_OUT="${args[$i]}" ;;
    --env=*) ENV_OUT="${a#--env=}" ;;
    --no-adb) NO_ADB=1 ;;
    --no-fastboot) NO_FASTBOOT=1 ;;
    *)
      echo "verify-device: unknown option: $a" >&2; exit 2 ;;
  esac
  i=$((i + 1))
done

find_bin() {
  local envvar="$1" name="$2"; shift 2
  local moto_root="${MOTO_ROOT:-}"
  local cand
  for cand in "${!envvar:-}" \
    ${moto_root:+"$moto_root/tools/platform-tools-34/platform-tools/$name"} \
    "$SCRIPT_DIR/../../../tools/platform-tools-34/platform-tools/$name" \
    "$SCRIPT_DIR/../../tools/platform-tools-34/platform-tools/$name" \
    "$SCRIPT_DIR/../platform-tools-34/platform-tools/$name" \
    "$SCRIPT_DIR/platform-tools-34/platform-tools/$name" \
    "$SCRIPT_DIR/tools/platform-tools-34/platform-tools/$name" \
    "$PWD/tools/platform-tools-34/platform-tools/$name" \
    "$(command -v "$name" 2>/dev/null || true)"; do
    if [ -n "$cand" ] && [ -x "$cand" ]; then printf '%s\n' "$cand"; return 0; fi
  done
  return 1
}
ADB_BIN=""
FB_BIN=""
# Keep the ADB/FASTBOOT environment overrides intact while selecting binaries:
# assigning to ADB/FB here would clobber the override before find_bin sees it.
[ "$NO_ADB" = 0 ] && ADB_BIN="$(find_bin ADB adb || true)"
[ "$NO_FASTBOOT" = 0 ] && FB_BIN="$(find_bin FASTBOOT fastboot || true)"

write_env() {
  # write_env MODE SERIAL PORT
  [ -n "$ENV_OUT" ] || return 0
  local mode="$1" serial="${2:-}" port="${3:-}" dir tmp
  dir=$(dirname -- "$ENV_OUT")
  if ! mkdir -p -- "$dir"; then
    echo "verify-device: cannot create $dir" >&2; exit 1
  fi
  tmp=$(mktemp "$dir/.xt2519v-device.XXXXXX") || { echo "verify-device: mktemp failed in $dir" >&2; exit 1; }
  if ! chmod 600 "$tmp"; then
    rm -f -- "$tmp"; echo "verify-device: cannot chmod $tmp" >&2; exit 1
  fi
  if ! {
      printf 'XT2519V_MODE=%q\n' "$mode"
      printf 'XT2519V_SERIAL=%q\n' "$serial"
      printf 'XT2519V_USB_PORT=%q\n' "$port"
    } > "$tmp"; then
    rm -f -- "$tmp"; echo "verify-device: cannot write $tmp" >&2; exit 1
  fi
  chmod 600 "$tmp" 2>/dev/null || true
  if ! mv -f -- "$tmp" "$ENV_OUT"; then
    rm -f -- "$tmp"; echo "verify-device: cannot replace $ENV_OUT" >&2; exit 1
  fi
  chmod 600 "$ENV_OUT" 2>/dev/null || true
}

if [ -n "$ADB_BIN" ] && [ "$NO_ADB" = 0 ]; then
  mapfile -t adb_lines < <(timeout 8 "$ADB_BIN" devices -l 2>/dev/null | awk 'NR>1 && $2=="device" {print}')
  match_serial=""
  match_port=""
  match_model=""
  n_match=0
  for line in "${adb_lines[@]}"; do
    [ -n "$line" ] || continue
    serial=$(printf '%s\n' "$line" | awk '{print $1}')
    dev=$(timeout 5 "$ADB_BIN" -s "$serial" shell getprop ro.product.device 2>/dev/null | tr -d '\r\n')
    fp=$(timeout 5 "$ADB_BIN" -s "$serial" shell getprop ro.build.fingerprint 2>/dev/null | tr -d '\r\n')
    model=$(timeout 5 "$ADB_BIN" -s "$serial" shell getprop ro.product.model 2>/dev/null | tr -d '\r\n')
    if [ "$dev" = "oulu" ] && printf '%s' "$fp" | grep -qE '^motorola/oulu_g_sys/oulu(:|$)'; then
      n_match=$((n_match + 1))
      match_serial="$serial"
      match_model="$model"
      match_port=$(printf '%s\n' "$line" | sed -n 's/.* usb:\([^ ]*\).*/\1/p')
    fi
  done
  if [ "$n_match" -gt 1 ]; then
    echo "FAIL: multiple XT2519V/oulu ADB devices attached ($n_match); cannot select uniquely" >&2
    exit 1
  fi
  if [ "$n_match" -eq 1 ]; then
    write_env adb "$match_serial" "$match_port"
    echo "OK: selected XT2519V/oulu over ADB (model='${match_model:-?}'${match_port:+, usb port $match_port}; other devices ignored)"
    exit 0
  fi
fi

if [ -n "$FB_BIN" ] && [ "$NO_FASTBOOT" = 0 ]; then
  mapfile -t fb_lines < <(timeout 8 "$FB_BIN" devices 2>/dev/null | awk 'NF>=1 {print}')
  match_serial=""
  match_port=""
  n_match=0
  for line in "${fb_lines[@]}"; do
    [ -n "$line" ] || continue
    serial=$(printf '%s\n' "$line" | awk '{print $1}')
    out=$(timeout 8 "$FB_BIN" -s "$serial" getvar product 2>&1 || true)
    product=$(printf '%s\n' "$out" | sed -n 's/^product: *//p' | head -1 | tr -d '\r')
    if [ "$product" = "oulu" ]; then
      n_match=$((n_match + 1))
      match_serial="$serial"
      match_port=$(printf '%s\n' "$line" | sed -n 's/.*usb:\([^ ]*\).*/\1/p')
    fi
  done
  if [ "$n_match" -gt 1 ]; then
    echo "FAIL: multiple XT2519V/oulu fastboot devices attached ($n_match); cannot select uniquely" >&2
    exit 1
  fi
  if [ "$n_match" -eq 1 ]; then
    write_env fastboot "$match_serial" "$match_port"
    echo "OK: selected XT2519V/oulu over fastboot (product=oulu${match_port:+, usb port $match_port}; other devices ignored)"
    exit 0
  fi
fi

# 3. Preloader / BROM (cannot self-report product)
if command -v lsusb >/dev/null 2>&1; then
  mapfile -t mtk_ports < <(
    for d in /sys/bus/usb/devices/*; do
      [ -f "$d/idVendor" ] || continue
      vid=$(cat "$d/idVendor" 2>/dev/null)
      pid=$(cat "$d/idProduct" 2>/dev/null)
      if [ "$vid" = "0e8d" ] && { [ "$pid" = "2000" ] || [ "$pid" = "0003" ]; }; then
        basename "$d"
      fi
    done
  )
  recorded_port=""
  if [ -n "$ENV_OUT" ] && [ -f "$ENV_OUT" ]; then
    recorded_port=$(sed -n 's/^XT2519V_USB_PORT=//p' "$ENV_OUT" | tr -d "'\"" | head -1)
  fi
  candidate=""
  n_match=0
  for p in "${mtk_ports[@]}"; do
    if [ -n "$recorded_port" ]; then
      if [ "$p" = "$recorded_port" ]; then candidate="$p"; n_match=$((n_match + 1)); fi
    else
      n_match=$((n_match + 1)); candidate="$p"
    fi
  done
  if [ "${#mtk_ports[@]}" -gt 1 ] && [ -z "$recorded_port" ]; then
    echo "FAIL: multiple MediaTek preloader/BROM devices attached and no recorded XT2519V USB port; cannot select safely" >&2
    exit 1
  fi
  if [ "$n_match" -eq 1 ]; then
    if [ "${CONFIRM_XT2519V:-0}" = "1" ]; then
      # Update env with preloader mode/port if env path given
      write_env preloader "" "$candidate"
      echo "OK: MediaTek preloader/BROM on USB port $candidate, XT2519V physically confirmed (CONFIRM_XT2519V=1)"
      exit 0
    fi
    echo "INFO: MediaTek preloader/BROM present on USB port ${candidate}." >&2
    echo "Preloader cannot report its product. Physically confirm that the device on USB port ${candidate} is the XT2519V," >&2
    echo "then re-run with CONFIRM_XT2519V=1 (with --env to keep the port binding). Refusing otherwise." >&2
    exit 3
  fi
  if [ -n "$recorded_port" ] && [ "${#mtk_ports[@]}" -gt 0 ]; then
    echo "FAIL: MediaTek device(s) attached (${mtk_ports[*]}) but none on the recorded XT2519V USB port $recorded_port" >&2
    exit 1
  fi
fi

echo "INFO: no XT2519V/oulu device found in ADB/fastboot/preloader/BROM" >&2
exit 3
