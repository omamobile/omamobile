#!/bin/bash
# SPDX-License-Identifier: MIT
# Laptop side of the oulu USB NCM link: find the CDC NCM gadget interface
# (the phone's configfs gadget, USB 1d6b:0104) and give the laptop
# 172.16.42.2/24 on it, with no default route or gateway. Read-only status
# and dry-run work as a normal user; setup/teardown need root (sudo).
#
#   host-usb-net.sh [setup] [--iface IFACE] [--backend auto|nm|ip]
#       [--profile omamobile-phone] [--wait SECONDS] [--dry-run]
#   host-usb-net.sh status [--iface IFACE] [--sysfs DIR] [--probe]
#   host-usb-net.sh teardown [--iface IFACE] [--backend auto|nm|ip]
#       [--delete-profile] [--dry-run]
#   host-usb-net.sh nmcli-command
#
# --backend nm uses NetworkManager profile "omamobile-phone" matched on the
# cdc_ncm driver (the docs/INSTALL.md profile), so replugging the phone brings
# the link back by itself. --backend ip uses "ip addr replace" for systems
# without NetworkManager. Auto picks NetworkManager when it is active, else
# raw ip. The helper only reads sysfs and changes the laptop's interface: it
# never sends a command to the phone. For the phone's identity gate see
# device/oulu/verify-device.sh before any adb/fastboot/USB operation.
#
# Test hooks (offline validation only): --sysfs DIR, --iface, --backend,
# --dry-run and OMAMOBILE_HOST_NET_ALLOW_NONROOT=1 with mock ip/nmcli on PATH.
set -euo pipefail

die() { printf 'oulu-host-usb-net: %s\n' "$*" >&2; exit 1; }
say() { printf 'oulu-host-usb-net: %s\n' "$*"; }
usage() { awk 'NR == 1 { next } /^#/ { sub(/^# ?/, ""); print; next } { exit }' "$0"; }

cmd=""
iface=""
backend="auto"
profile="omamobile-phone"
sysfs="${OMAMOBILE_HOST_SYSFS:-/sys}"
dry_run=0
wait_s=0
probe=0
delete_profile=0

need_val() { (($# >= 2)) || { usage >&2; exit 2; }; }
while (($#)); do
  case $1 in
    -h|--help) usage; exit 0 ;;
    setup|status|teardown|nmcli-command)
      [[ -z $cmd ]] || { usage >&2; exit 2; }
      cmd=$1; shift ;;
    --iface) need_val "$@"; iface=$2; shift 2 ;;
    --iface=*) iface=${1#*=}; shift ;;
    --backend) need_val "$@"; backend=$2; shift 2 ;;
    --backend=*) backend=${1#*=}; shift ;;
    --profile) need_val "$@"; profile=$2; shift 2 ;;
    --profile=*) profile=${1#*=}; shift ;;
    --sysfs) need_val "$@"; sysfs=$2; shift 2 ;;
    --sysfs=*) sysfs=${1#*=}; shift ;;
    --wait) need_val "$@"; wait_s=$2; shift 2 ;;
    --wait=*) wait_s=${1#*=}; shift ;;
    --dry-run) dry_run=1; shift ;;
    --probe) probe=1; shift ;;
    --delete-profile) delete_profile=1; shift ;;
    *) printf 'oulu-host-usb-net: unknown option: %s\n' "$1" >&2; usage >&2; exit 2 ;;
  esac
done
[[ -n $cmd ]] || cmd=setup
case $backend in auto|nm|ip) ;; *) die "--backend must be auto, nm or ip" ;; esac
case $wait_s in ''|*[!0-9]*) die "--wait must be a non-negative integer" ;; esac
[[ $profile =~ ^[A-Za-z0-9._-]+$ ]] || die "invalid NetworkManager profile name: $profile"
[[ -n $iface ]] && { [[ $iface =~ ^[A-Za-z0-9][A-Za-z0-9_.:-]{0,14}$ ]] || die "invalid interface name: $iface"; }

if [[ $cmd == nmcli-command ]]; then
  printf 'nmcli connection add type ethernet con-name %s match.driver cdc_ncm \\\n' "$profile"
  printf '  ipv4.method manual ipv4.addresses 172.16.42.2/24 ipv4.never-default yes \\\n'
  printf '  ipv6.method disabled connection.autoconnect-priority -100\n'
  printf '# remove it later: nmcli connection delete %s\n' "$profile"
  exit 0
fi

if [[ $dry_run != 1 && $cmd != status && $cmd != nmcli-command ]]; then
  if (( EUID != 0 )) && [[ ${OMAMOBILE_HOST_NET_ALLOW_NONROOT:-0} != 1 ]]; then
    die "run as root (sudo $0 $cmd ...) or use --dry-run"
  fi
fi

iface_dir() { printf '%s/class/net/%s' "$sysfs" "$1"; }
iface_exists() { [[ -d $(iface_dir "$1") ]]; }

iface_usb_vidpid() { # IFACE -> 1d6b:0104 or empty
  local name=$1 real pdir vid pid
  real=$(readlink -f "$sysfs/class/net/$name/device" 2>/dev/null || true)
  [[ -n $real && -d $real ]] || return 0
  pdir=$(dirname -- "$real")
  [[ -r $pdir/idVendor && -r $pdir/idProduct ]] || return 0
  vid=$(tr 'A-F' 'a-f' < "$pdir/idVendor" | tr -d '[:space:]' || true)
  pid=$(tr 'A-F' 'a-f' < "$pdir/idProduct" | tr -d '[:space:]' || true)
  if [[ -n $vid && -n $pid ]]; then printf '%s:%s' "$vid" "$pid"; fi
}

iface_driver() {
  local name=$1 real
  real=$(readlink -f "$(iface_dir "$name")/device/driver" 2>/dev/null || true)
  [[ -n $real ]] && basename -- "$real" || true
}

detect_iface_candidates() {
  local d name drv vidpid
  for d in "$sysfs"/class/net/*; do
    [[ -d $d ]] || continue
    name=${d##*/}
    drv=$(iface_driver "$name")
    [[ $drv == cdc_ncm ]] || continue
    vidpid=$(iface_usb_vidpid "$name")
    if [[ -n $vidpid && $vidpid != 1d6b:0104 ]]; then continue; fi
    printf '%s\n' "$name"
  done
}

resolve_iface() {
  if [[ -n $iface ]]; then
    if ! iface_exists "$iface"; then
      die "interface $iface is not present in $sysfs/class/net"
    fi
    printf '%s' "$iface"
    return 0
  fi
  local deadline=$((SECONDS + wait_s)) cands count
  while :; do
    cands=$(detect_iface_candidates)
    count=$(awk 'NF {n++} END {print n + 0}' <<<"$cands")
    if (( count > 1 )); then
      die "multiple cdc_ncm interfaces found ($(tr '\n' ' ' <<<"$cands")); pass --iface"
    fi
    if (( count == 1 )); then
      printf '%s' "$cands"
      return 0
    fi
    if (( SECONDS >= deadline )); then
      die "no USB CDC NCM gadget interface (driver cdc_ncm, USB 1d6b:0104) found; check the cable, cdc_ncm module, dmesg, or pass --iface"
    fi
    sleep 1
  done
}

choose_backend() {
  if [[ $backend != auto ]]; then
    printf '%s' "$backend"
    return 0
  fi
  if command -v nmcli >/dev/null 2>&1; then
    if ! command -v systemctl >/dev/null 2>&1; then
      printf 'nm'
      return 0
    fi
    if [[ $(systemctl is-active NetworkManager 2>/dev/null || true) == active ]]; then
      printf 'nm'
      return 0
    fi
  fi
  printf 'ip'
}

run() {
  if (( dry_run )); then
    printf '+'
    printf ' %q' "$@"
    printf '\n'
  else
    "$@"
  fi
}

nm_profile_exists() {
  local names
  names=$(nmcli -t -f NAME connection show 2>/dev/null || true)
  awk -v p="$profile" '$0 == p {found=1} END {exit !found}' <<<"$names"
}

has_laptop_address() {
  local out
  out=$(ip -4 -o addr show dev "$1" 2>/dev/null || true)
  grep -cE '(^|[[:space:]])inet 172\.16\.42\.2/24([[:space:]]|$)' <<<"$out" >/dev/null
}

setup_link() {
  local iface_name be
  iface_name=$(resolve_iface)
  be=$(choose_backend)
  case $be in
    nm)
      if nm_profile_exists; then
        say "NetworkManager profile $profile exists; updating and bringing it up on $iface_name"
        run nmcli connection modify "$profile" connection.autoconnect yes \
          ipv4.method manual ipv4.addresses 172.16.42.2/24 \
          ipv4.never-default yes ipv6.method disabled connection.autoconnect-priority -100
      else
        say "creating NetworkManager profile $profile (matched on driver cdc_ncm)"
        run nmcli connection add type ethernet con-name "$profile" match.driver cdc_ncm \
          ipv4.method manual ipv4.addresses 172.16.42.2/24 \
          ipv4.never-default yes ipv6.method disabled connection.autoconnect-priority -100 \
          connection.autoconnect yes
      fi
      run nmcli device set "$iface_name" managed yes
      run nmcli connection up "$profile" ifname "$iface_name"
      ;;
    ip)
      say "configuring $iface_name with 172.16.42.2/24 (raw ip backend, no default route)"
      run ip link set dev "$iface_name" up
      run ip addr replace 172.16.42.2/24 dev "$iface_name"
      ;;
  esac
  if (( dry_run )); then
    say "dry-run only; no network changes made"
  else
    say "laptop $iface_name is ready; try: tools/phone-ssh 'uname -r'"
  fi
}

teardown_link() {
  local iface_name be
  be=$(choose_backend)
  if [[ -n $iface ]]; then
    iface_name=$(resolve_iface)
  else
    iface_name=""
    if (( ! dry_run )); then
      [[ $be == nm ]] || die "--iface is required for raw ip teardown"
    fi
  fi
  case $be in
    nm)
      if nm_profile_exists; then
        if [[ -n $iface_name ]]; then
          run nmcli connection down "$profile" ifname "$iface_name" || true
        else
          run nmcli connection down "$profile" || true
        fi
        if (( delete_profile )); then
          run nmcli connection delete "$profile"
        fi
      else
        say "NetworkManager profile $profile does not exist"
      fi
      ;;
    ip)
      [[ -n $iface_name ]] || die "--iface is required for raw ip teardown"
      if (( dry_run )) || has_laptop_address "$iface_name"; then
        run ip addr del 172.16.42.2/24 dev "$iface_name"
      else
        say "$iface_name has no 172.16.42.2/24 address"
      fi
      ;;
  esac
  if (( dry_run )); then say "dry-run only; no network changes made"; fi
}

status_link() {
  local iface_name configured=0 carrier route_out
  iface_name=$(resolve_iface)
  if has_laptop_address "$iface_name"; then configured=1; fi
  carrier=$(cat "$sysfs/class/net/$iface_name/carrier" 2>/dev/null || printf 'unknown')
  route_out=$(ip route get 172.16.42.1 2>/dev/null || true)
  printf 'interface: %s (driver cdc_ncm)\n' "$iface_name"
  if [[ $configured == 1 ]]; then
    printf 'address:   172.16.42.2/24 configured\n'
  else
    printf 'address:   NOT configured (need 172.16.42.2/24)\n'
  fi
  printf 'carrier:   %s\n' "$carrier"
  if awk -v d="$iface_name" '{for (i = 1; i <= NF; i++) if ($i == "dev" && $(i + 1) == d) found = 1} END {exit !found}' <<<"$route_out"; then
    printf 'route:     172.16.42.1 via %s\n' "$iface_name"
  else
    printf 'route:     172.16.42.1 not routed via %s\n' "$iface_name"
  fi
  if (( probe )); then
    if timeout 4 bash -c 'exec 3<>/dev/tcp/172.16.42.1/22' 2>/dev/null; then
      printf 'ssh port:  open (172.16.42.1:22)\n'
    else
      printf 'ssh port:  closed or unreachable (172.16.42.1:22)\n'
    fi
  fi
  if (( configured == 1 )); then
    printf 'next:      tools/phone-ssh --fresh '\''uname -r'\''\n'
    return 0
  fi
  return 1
}

case $cmd in
  setup) setup_link ;;
  teardown) teardown_link ;;
  status) status_link ;;
  *) die "unknown command: $cmd" ;;
esac
