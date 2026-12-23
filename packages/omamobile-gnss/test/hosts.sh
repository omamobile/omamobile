#!/bin/bash
# SPDX-License-Identifier: MIT
# Run setup_hosts under the runner's errexit and pipefail. Invoke it as
# a simple command: an "if" or "||" would disable errexit in the function.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
RUN=$tmp
IMAGE=$tmp/image
ROOT=$tmp/root
mkdir -p "$IMAGE/system/etc" "$ROOT/system/etc"
touch "$IMAGE/system/etc/hosts"

# Extract only the function so no profile loads and no namespace is entered.
source <(sed -n '/^setup_hosts() {$/,/^}$/p' lib/omamobile-vendor-chroot)
say() { printf '%s\n' "$*" >&2; }
mount() { :; }
bind() { [[ $1 == "$RUN/hosts" && $2 == "$ROOT/system/etc/hosts" && $3 == ro ]]; }
getent() {
  [[ $1 == ahostsv4 && $2 == available.invalid ]] || return 2
  printf '%s\n' '192.0.2.1 STREAM available.invalid' '192.0.2.2 DGRAM available.invalid'
}

HOSTS=()
setup_hosts
[[ ! -e $RUN/hosts ]]
HOSTS=(offline.invalid available.invalid)
setup_hosts 2>"$tmp/warnings"
grep -F 'cannot resolve offline.invalid' "$tmp/warnings" >/dev/null
printf '%s\n' '127.0.0.1 localhost' '::1 ip6-localhost' '192.0.2.1 available.invalid' \
  | cmp - "$RUN/hosts"
HOSTS=(offline.invalid)
setup_hosts 2>"$tmp/warnings"
printf '%s\n' '127.0.0.1 localhost' '::1 ip6-localhost' | cmp - "$RUN/hosts"
echo 'ok - an unresolved host preserves localhost and later lookups'
