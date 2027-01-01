#!/bin/bash
# SPDX-License-Identifier: MIT
# omamobile-oulu-firstboot-answers: generate a filled 4096-byte
# /etc/omamobile/firstboot.conf placeholder for the oulu rootfs.
#
# omamobile-firstboot reads this file on the first rootfs boot and creates the
# user, installs the same SSH key for root and the user, enables the services,
# sets up SDDM autologin and runs Omarchy's setup. Without it the rootfs image
# keeps its empty placeholder and only root SSH from /root/.ssh/authorized_keys
# (the overlay) works.
#
#   firstboot-answers.sh --user NAME (--password-file FILE | --password-hash HASH)
#       [--ssh-key FILE]... [--authorized-keys FILE]...
#       [--hostname HOST] [--timezone TZ] [--credential pin|password]
#       [--full-name NAME] [--email EMAIL] (--out FILE | --stdout)
#
# The output is padded with rootfs/placeholders fill exactly like an installer
# fills a release image. Nothing is written inside the repository unless --out
# points there explicitly; secrets are never printed to stderr or stdout except
# the explicitly requested --stdout bytes. The SSH key comes from a .pub file
# (default: all $HOME/.ssh/*.pub, the same pattern as the initramfs and
# tools/install-phone). No private key or host key is ever read or stored.
set -euo pipefail
FIRSTBOOT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
# shellcheck source=lib.sh
source "$FIRSTBOOT_DIR/lib.sh"

usage() {
  awk 'NR == 1 { next } /^#/ { sub(/^# ?/, ""); print; next } { exit }' "$0"
}

USERNAME="" HASH="" PASSWORD_FILE="" HOSTNAME="" TIMEZONE="UTC"
CREDENTIAL="" FULL_NAME="" EMAIL="" OUT="" STDOUT=0
KEY_FILES=() AUTH_FILES=()

need_val() { (($# >= 2)) || die "$1 requires a value"; }
while (($#)); do
  case $1 in
    -h|--help) usage; exit 0 ;;
    --user) need_val "$@"; USERNAME=$2; shift 2 ;;
    --user=*) USERNAME=${1#*=}; shift ;;
    --password-hash) need_val "$@"; HASH=$2; shift 2 ;;
    --password-hash=*) HASH=${1#*=}; shift ;;
    --password-file) need_val "$@"; PASSWORD_FILE=$2; shift 2 ;;
    --password-file=*) PASSWORD_FILE=${1#*=}; shift ;;
    --ssh-key) need_val "$@"; KEY_FILES+=("$2"); shift 2 ;;
    --ssh-key=*) KEY_FILES+=("${1#*=}"); shift ;;
    --authorized-keys) need_val "$@"; AUTH_FILES+=("$2"); shift 2 ;;
    --authorized-keys=*) AUTH_FILES+=("${1#*=}"); shift ;;
    --hostname) need_val "$@"; HOSTNAME=$2; shift 2 ;;
    --hostname=*) HOSTNAME=${1#*=}; shift ;;
    --timezone) need_val "$@"; TIMEZONE=$2; shift 2 ;;
    --timezone=*) TIMEZONE=${1#*=}; shift ;;
    --credential) need_val "$@"; CREDENTIAL=$2; shift 2 ;;
    --credential=*) CREDENTIAL=${1#*=}; shift ;;
    --full-name) need_val "$@"; FULL_NAME=$2; shift 2 ;;
    --full-name=*) FULL_NAME=${1#*=}; shift ;;
    --email) need_val "$@"; EMAIL=$2; shift 2 ;;
    --email=*) EMAIL=${1#*=}; shift ;;
    --out) need_val "$@"; OUT=$2; shift 2 ;;
    --out=*) OUT=${1#*=}; shift ;;
    --stdout) STDOUT=1; shift ;;
    *) die "unknown option: $1 (try --help)" ;;
  esac
done

if (( STDOUT )); then
  [[ -z $OUT ]] || die "use either --out FILE or --stdout, not both"
else
  [[ -n $OUT ]] || die "one of --out FILE or --stdout is required"
fi
[[ -n $USERNAME ]] || die "--user is required"
[[ -n $HASH || -n $PASSWORD_FILE ]] || die "--password-file FILE or --password-hash HASH is required"
[[ -z $HASH || -z $PASSWORD_FILE ]] || die "use either --password-file or --password-hash, not both"

# Same checks as packages/omamobile-firstboot/bin/omamobile-firstboot; the
# final generated file is also checked with its --check below.
RESERVED='^(root|alarm|omamobile|omandroid|omarchy|bin|daemon|mail|ftp|http|nobody|dbus|systemd-.*|tss|uuidd|alpm|git|avahi|cups|cups-browsed|lp|_talkd|polkitd|rtkit|qemu|brltty|gluster|rpc|libvirt-qemu|pcscd|nvidia-persistenced|sddm|builder|admin|adm|audio|clock|disk|docker|empower|feedbackd|floppy|games|i2c|input|kmem|kvm|locate|lock|log|mem|network|optical|power|proc|render|rfkill|scanner|seat|sgx|smmsp|storage|sys|tty|users|utmp|uucp|video|wheel)$'
USERNAME_RE='^[a-z_][a-z0-9_-]{0,31}$'
HOSTNAME_RE='^[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?$'
HASH_RE='^\$6\$(rounds=[0-9]{4,9}\$)?[./A-Za-z0-9]{1,16}\$[./A-Za-z0-9]{86}$'
TZ_RE='^[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+)*$'

[[ $USERNAME =~ $USERNAME_RE ]] || die "user name must match $USERNAME_RE"
[[ ! $USERNAME =~ $RESERVED ]] || die "user name '$USERNAME' is reserved by the firstboot script"
[[ -z $HOSTNAME ]] && HOSTNAME="${USERNAME}-phone"
[[ $HOSTNAME =~ $HOSTNAME_RE ]] || die "hostname must be 1-63 letters, digits or dashes"
[[ $TIMEZONE =~ $TZ_RE && $TIMEZONE != *..* ]] || die "invalid time zone name: $TIMEZONE"
[[ -z $FULL_NAME || ( $FULL_NAME != *[:,]* && $FULL_NAME != *[$'\x01'-$'\x1f\x7f']* ) ]] || die "invalid full name"
[[ -z $EMAIL || $EMAIL =~ ^[^[:space:]@]+@[^[:space:]@]+$ ]] || die "invalid email address"
[[ -z $EMAIL || $EMAIL != *[$'\x01'-$'\x1f\x7f']* ]] || die "invalid email address"

pw=""
if [[ -n $PASSWORD_FILE ]]; then
  [[ -f $PASSWORD_FILE && -r $PASSWORD_FILE ]] || die "password file is missing or unreadable: $PASSWORD_FILE"
  pw=$(cat -- "$PASSWORD_FILE")
  [[ -n $pw ]] || die "password file is empty"
  [[ $pw != *$'\n'* && $pw != *$'\r'* ]] || die "password must be a single line"
  command -v openssl >/dev/null || die "openssl is required to hash --password-file (or pass --password-hash)"
  HASH=$(printf '%s\n' "$pw" | openssl passwd -6 -stdin)
  [[ $HASH =~ $HASH_RE ]] || die "openssl did not produce a sha512-crypt hash"
fi
[[ $HASH =~ $HASH_RE ]] || die "--password-hash must be a sha512-crypt hash (\$6\$...)"

# Determine the credential type when not explicitly given.
if [[ -z $CREDENTIAL ]]; then
  if [[ -n $PASSWORD_FILE && $pw =~ ^[0-9]+$ ]]; then CREDENTIAL=pin; else CREDENTIAL=password; fi
fi
unset pw
[[ $CREDENTIAL == pin || $CREDENTIAL == password ]] || die "--credential must be pin or password"

umask 077
tmpdir=$(mktemp -d "${TMPDIR:-/tmp}/oulu-firstboot-answers.XXXXXX")
tmp_out=""
cleanup() {
  rm -rf -- "$tmpdir"
  [[ -z ${tmp_out:-} ]] || rm -f -- "$tmp_out"
}
trap cleanup EXIT

# Collect and validate the public key(s) without printing them.
keys=$tmpdir/authorized_keys
if ((${#KEY_FILES[@]} + ${#AUTH_FILES[@]} > 0)); then
  keys_from_files "$keys" "${KEY_FILES[@]}" "${AUTH_FILES[@]}"
else
  collect_default_pubkeys "$keys"
fi
[[ -s $keys ]] || die "no usable SSH public key"

conf=$tmpdir/firstboot.conf
{
  echo "# Written by device/oulu/firstboot/firstboot-answers.sh; omamobile-firstboot reads and deletes it."
  echo "USERNAME=$USERNAME"
  echo "PASSWORD_HASH=$HASH"
  echo "HOSTNAME=$HOSTNAME"
  echo "TIMEZONE=$TIMEZONE"
  while IFS= read -r key || [[ -n $key ]]; do
    [[ -n $key ]] || continue
    printf 'SSH_KEY=%s\n' "$key"
  done < "$keys"
  echo "CREDENTIAL=$CREDENTIAL"
  [[ -n $FULL_NAME ]] && printf 'FULL_NAME=%s\n' "$FULL_NAME"
  [[ -n $EMAIL ]] && printf 'EMAIL=%s\n' "$EMAIL"
} > "$conf"
chmod 600 "$conf"

# Validate the generated file with the real firstboot parser in a scratch
# root without host accounts/zoneinfo surprises.
checkroot=$tmpdir/checkroot
mkdir -p "$checkroot/etc" "$checkroot/usr/share"
: > "$checkroot/etc/passwd"
ln -s /usr/share/zoneinfo "$checkroot/usr/share/zoneinfo" 2>/dev/null || true
firstboot_check=$REPO_ROOT/packages/omamobile-firstboot/bin/omamobile-firstboot
[[ -f $firstboot_check ]] || die "missing $firstboot_check"
if ! check_out=$(OMAMOBILE_FIRSTBOOT_ROOT="$checkroot" bash "$firstboot_check" --check "$conf" 2>&1); then
  printf '%s\n' "$check_out" >&2
  die "generated firstboot.conf failed omamobile-firstboot --check"
fi

padded=$tmpdir/firstboot.padded
bash "$REPO_ROOT/rootfs/placeholders" fill /etc/omamobile/firstboot.conf "$conf" > "$padded"
chmod 600 "$padded"
[[ $(stat -c %s "$padded") == 4096 ]] || die "padded firstboot.conf is not 4096 bytes"

if ((STDOUT)); then
  cat -- "$padded"
else
  out_dir=$(dirname -- "$OUT")
  mkdir -p -- "$out_dir" || die "cannot create output directory: $out_dir"
  tmp_out=$(mktemp "$out_dir/.oulu-firstboot.XXXXXX") || die "cannot create temporary output in $out_dir"
  chmod 600 "$tmp_out" || die "cannot chmod temporary output $tmp_out"
  cp -- "$padded" "$tmp_out" || die "cannot write temporary output $tmp_out"
  chmod 600 "$tmp_out" || die "cannot chmod temporary output $tmp_out"
  mv -f -- "$tmp_out" "$OUT" || die "cannot write $OUT"
  tmp_out=""
  say "wrote $OUT (4096 bytes, user $USERNAME, $(( ${#KEY_FILES[@]} + ${#AUTH_FILES[@]} )) key file argument(s)); no secret printed"
fi
