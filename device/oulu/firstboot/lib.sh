#!/bin/bash
# SPDX-License-Identifier: MIT
# Shared helpers for the oulu first-boot overlay scripts. Source this file;
# it defines paths and key-file validation only. Nothing here prints a key,
# password or hash.

if [[ -z ${FIRSTBOOT_DIR:-} ]]; then
  FIRSTBOOT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
fi
REPO_ROOT=$(cd -- "$FIRSTBOOT_DIR/../../.." && pwd -P)

die() { printf '%s: %s\n' "${0##*/}" "$*" >&2; exit 1; }
say() { printf '%s: %s\n' "${0##*/}" "$*"; }

# Same shape omamobile-firstboot accepts: one plain OpenSSH public key line,
# no options. A private key or an options-prefixed line fails this check.
SSHKEY_RE='^(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(256|384|521)|sk-ssh-ed25519@openssh\.com|sk-ecdsa-sha2-nistp256@openssh\.com) [A-Za-z0-9+/]+={0,3}( [ -~]*)?$'

# validate_key_line KEY: check one line without echoing it.
validate_key_line() {
  local LC_ALL=C
  local key=$1
  [[ $key =~ $SSHKEY_RE ]] || die "not one plain OpenSSH public key line (type, base64 key, optional comment; no options)"
  [[ $key != *$'\r'* ]] || die "SSH public key line has a carriage return"
}

# keys_from_files OUT FILE...: write unique, validated public key lines from
# the given files to OUT (mode 0600). Blank lines and # comments are skipped.
# Refuses private-key material and never prints key contents.
keys_from_files() {
  local out=$1
  shift
  (($# > 0)) || die "no SSH public key files given"
  local tmp line n=0 f found
  tmp=$(mktemp "${TMPDIR:-/tmp}/oulu-keys.XXXXXX")
  trap 'rm -f "$tmp"' RETURN
  : > "$tmp"
  for f in "$@"; do
    [[ -f $f && -r $f ]] || die "SSH public key file is missing or unreadable: $f"
    if grep -c 'PRIVATE KEY' "$f" >/dev/null 2>&1; then
      die "refusing a private key file (pass the .pub public key): $f"
    fi
    found=0
    while IFS= read -r line || [[ -n $line ]]; do
      line=${line%$'\r'}
      [[ -z ${line//[[:space:]]/} ]] && continue
      [[ $line =~ ^[[:space:]]*# ]] && continue
      validate_key_line "$line"
      grep -cxF -- "$line" "$tmp" >/dev/null || printf '%s\n' "$line" >> "$tmp"
      found=1
      n=$((n + 1))
    done < "$f"
    ((found)) || die "no public key line in $f"
  done
  ((n > 0)) || die "no SSH public key found"
  chmod 600 "$tmp"
  mv -f "$tmp" "$out"
  trap - RETURN
}

# collect_default_pubkeys OUT: the initramfs and tools/install-phone pattern:
# every $HOME/.ssh/*.pub, sorted for deterministic output.
collect_default_pubkeys() {
  local out=$1
  local -a files=()
  shopt -s nullglob
  files=("$HOME"/.ssh/*.pub)
  shopt -u nullglob
  ((${#files[@]} > 0)) ||
    die "no $HOME/.ssh/*.pub public key found; create a key or pass --ssh-key FILE"
  local IFS=$'\n'
  local sorted=()
  mapfile -t sorted < <(printf '%s\n' "${files[@]}" | LC_ALL=C sort)
  keys_from_files "$out" "${sorted[@]}"
}

# check_overlay_dest PATH: refuse unsafe output destinations.
check_overlay_dest() {
  local p=$1
  [[ -n $p && $p != "/" ]] || die "invalid output path"
  [[ $p != *$'\n'* && $p != *$'\r'* ]] || die "output path has a line break"
}

# iso_sha256 FILE: one hash, no filename.
iso_sha256() {
  sha256sum -- "$1" | sed -n '1s/ .*//p'
}
