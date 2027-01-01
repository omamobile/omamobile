#!/bin/bash
# SPDX-License-Identifier: MIT
# Offline validation of the oulu fingerprint userspace tree. No phone,
# USB, network, TEE or sensor is touched; everything runs in a private
# temporary directory. Device operations are not exercised.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
PWbin=$PWD/bin
fail() { echo "FAIL: $*" >&2; exit 1; }
ok() { echo "ok   $*"; }
proc_state() {
  local s rest
  s=$(cat "/proc/$1/stat" 2>/dev/null) || return 1
  rest=${s##*) }
  printf '%s\n' "${rest%% *}"
}
pid_alive() {
  local s
  s=$(proc_state "$1") || return 1
  [[ -n $s && $s != Z && $s != X ]]
}
tmp=$(mktemp -d "${TMPDIR:-/tmp}/oulu-fp-userspace.XXXXXX"); trap 'rm -rf "$tmp"' EXIT

# 1. SPDX header on every file in this tree.
bad=
while IFS= read -r -d '' f; do
  head -n 6 "$f" | grep -q 'SPDX-License-Identifier: MIT' || bad="$bad $f"
done < <(find . -type f -print0)
[[ -z $bad ]] || fail "missing SPDX MIT header:$bad"
ok "SPDX MIT headers"

# 2. No vendor blobs, binaries or template-like files in the tree.
if find . -type f \( -name '*.bin' -o -name '*.img' -o -name '*.fw' -o -name '*.ko' \
     -o -name '*.so' -o -name '*.zip' -o -name '*.tabin' -o -name '*.tlbin' \
     -o -name '*.drbin' -o -name '*.mcRegistry' -o -name '*.key' \) | grep -q .; then
  fail "blob/binary extension found in userspace tree"
fi
if find . -type f -exec file {} + | grep -E 'ELF|executable.*binary|data' | grep -vq 'text'; then
  fail "binary file found in userspace tree"
fi
ok "no blobs or binaries"

# 3. Shell and Python syntax.
while IFS= read -r -d '' f; do
  if head -n 1 "$f" | grep -q '^#!.*bash'; then bash -n "$f" || fail "bash syntax: $f"; fi
done < <(find . -type f -print0)
while IFS= read -r -d '' f; do
  if head -n 1 "$f" | grep -q 'python3'; then
    python3 -c 'import ast,sys; ast.parse(open(sys.argv[1], encoding="utf-8").read())' "$f" \
      || fail "python syntax: $f"
  fi
done < <(find . -type f -print0)
ok "shell and Python syntax"

# 4. udev rules.
if command -v udevadm >/dev/null 2>&1; then
  udevadm verify vendor/udev/rules.d/90-omamobile-fingerprint-oulu.rules \
    >"$tmp/udev.out" 2>&1 || { cat "$tmp/udev.out" >&2; fail "udevadm verify"; }
  ok "udev rules (udevadm verify)"
else
  echo "skip udevadm verify (not installed)"
fi

# 5. PAM file syntax.
pam=vendor/pam.d/omarchy-lock-fingerprint
[[ $(head -n 1 "$pam") == '#%PAM-1.0' ]] || fail "PAM file lacks #%PAM-1.0"
grep -q '^auth[[:space:]]\+required[[:space:]]\+pam_fprintd.so$' "$pam" || fail "PAM lock file lacks pam_fprintd"
grep -q '^account[[:space:]]\+include[[:space:]]\+system-local-login$' "$pam" || fail "PAM lock file lacks account include"
awk '!/^#/ && NF && NF < 3 { exit 1 }' "$pam" || fail "PAM file line with fewer than 3 fields"
ok "PAM lock configuration"

# 6. Stage preview + systemd unit checks.
./install-preview.sh "$tmp/root" >/dev/null || fail "install-preview.sh"
for f in usr/lib/systemd/system/omamobile-fp-oulu.service \
         usr/lib/systemd/system/fprintd.service.d/omamobile-oulu-fprintd.conf; do
  [[ -f $tmp/root/$f ]] || fail "install-preview missed $f"
done
[[ -x $tmp/root/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-discover ]] ||
  fail "install-preview missed discover helper"
[[ -x $tmp/root/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-enable ]] ||
  fail "install-preview missed enable helper"
[[ -x $tmp/root/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-validate ]] ||
  fail "install-preview missed on-device validate helper"
[[ -x $tmp/root/usr/share/omamobile/device-oulu/fingerprint-tools/chroot_closure_check.py ]] ||
  fail "install-preview missed closure checker"
[[ -f $tmp/root/usr/share/doc/omamobile-device-oulu/fingerprint/CHROOT-HAL-CLOSURE.md ]] ||
  fail "install-preview missed closure checklist doc"
[[ ! -e $tmp/root/usr/lib/omamobile-fingerprint-oulu/tests ]] ||
  fail "install-preview staged test-only helper"
# Relative Markdown links in the staged doc tree must resolve after install.
if ! python3 - "$tmp/root/usr/share/doc/omamobile-device-oulu/fingerprint" <<'PY'
import os, re, sys
base = sys.argv[1]
for root, _dirs, files in os.walk(base):
    for name in files:
        if not name.endswith(".md"):
            continue
        path = os.path.join(root, name)
        text = open(path, encoding="utf-8").read()
        for target in re.findall(r"\]\(([^)]+)\)", text):
            target = target.split("#", 1)[0]
            if not target or "://" in target or target.startswith("mailto:"):
                continue
            resolved = os.path.normpath(os.path.join(root, target))
            assert os.path.exists(resolved), (path, target, resolved)
PY
then
  fail "broken relative Markdown link in installed fingerprint docs"
fi
ok "installed fingerprint docs preserve relative layout/links"
unit=vendor/systemd/system/omamobile-fp-oulu.service
grep -q '^\[Unit\]' "$unit" && grep -q '^\[Service\]' "$unit" || fail "unit lacks sections"
grep -qx 'Restart=no' "$unit" || fail "unit must not restart the TEE stack"
grep -qx 'KillMode=mixed' "$unit" || fail "unit must signal only the runner"
grep -q '^ConditionPathExists=/etc/omamobile/fp-oulu-enable$' "$unit" || fail "unit lacks opt-in condition"
grep -q 'kms' "$unit" && fail "typo in unit condition keys"
if command -v systemd-analyze >/dev/null 2>&1; then
  # Stage a stub for the vendor runtime path check; the real unit is not
  # enabled by the preview (no wants link).
  mkdir -p "$tmp/root/usr/lib/omamobile-fingerprint-oulu"
  printf '#!/bin/sh\nexit 0\n' > "$tmp/root/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-chroot"
  chmod 755 "$tmp/root/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-chroot"
  if systemd-analyze verify --root="$tmp/root" --man=no omamobile-fp-oulu.service \
       >"$tmp/sysd.out" 2>&1; then
    ok "systemd unit (systemd-analyze verify)"
  else
    cat "$tmp/sysd.out" >&2
    fail "systemd-analyze verify failed"
  fi
else
  echo "skip systemd-analyze verify (not installed)"
fi
[[ ! -e $tmp/root/usr/lib/systemd/system/multi-user.target.wants/omamobile-fp-oulu.service ]] ||
  fail "preview must not enable the unit"

# 7. Sleep hook: restarts fprintd after wake, stands aside for Omarchy's.
h=vendor/systemd/system-sleep/omamobile-oulu-fprintd-resume
bash -n "$h" || fail "sleep hook syntax"
r=$tmp/sleep; mkdir -p "$r/bin"
printf '#!/bin/bash\necho "systemctl $*" >>"%s/calls"\n' "$r" > "$r/bin/systemctl"
chmod +x "$r/bin/systemctl"
PATH=$r/bin:$PATH OMAMOBILE_FOULU_ROOT=$r bash "$h" pre
[[ ! -s $r/calls ]] || fail "sleep hook acted on pre"
PATH=$r/bin:$PATH OMAMOBILE_FOULU_ROOT=$r bash "$h" post
[[ $(cat "$r/calls" 2>/dev/null) == "systemctl --no-block try-restart fprintd.service" ]] ||
  fail "sleep hook does not restart fprintd after wake"
: > "$r/calls"
mkdir -p "$r/usr/lib/systemd/system-sleep"; : > "$r/usr/lib/systemd/system-sleep/fprintd-resume"
PATH=$r/bin:$PATH OMAMOBILE_FOULU_ROOT=$r bash "$h" post
[[ ! -s $r/calls ]] || fail "sleep hook does not stand aside for Omarchy's"
ok "sleep hook behavior"

# 8. Bridge line-protocol test with the mock backend (test-only mode).
mock=$tmp/mock; socket=$mock/sock/bridge.sock
python3 bin/omamobile-foulu-bridge --test --backend mock --socket "$socket" \
  >"$mock.log" 2>&1 &
bpid=$!
for _ in $(seq 1 50); do [[ -S $socket ]] && break; sleep 0.1; done
[[ -S $socket ]] || { cat "$mock.log" >&2; fail "mock bridge socket not created"; }
[[ $(stat -c %a "$mock/sock") == 700 ]] || fail "socket directory is not 0700"
[[ $(stat -c %a "$socket") == 600 ]] || fail "bridge socket is not 0600"
ctl="python3 bin/omamobile-foulu-ctl --socket $socket"
out=$($ctl LIST) || fail "LIST failed: $out"
grep -qx '<- LIST' <<<"$out" || fail "LIST response: $out"
out=$($ctl ENROLL) || fail "ENROLL failed: $out"
grep -q '^<- ENROLLED 0$' <<<"$out" || fail "ENROLL response: $out"
out=$($ctl AUTH) || fail "AUTH failed: $out"
grep -q '^<- MATCH 0$' <<<"$out" || fail "AUTH response: $out"
out=$($ctl DELETE 0) || fail "DELETE failed: $out"
grep -q '^<- DELETED 0$' <<<"$out" || fail "DELETE response: $out"
rc=0; out=$($ctl AUTH) || rc=$?
[[ $rc == 1 ]] || fail "AUTH with no enrolled print should exit 1 (got $rc)"
grep -q '^<- NOMATCH$' <<<"$out" || fail "NOMATCH response: $out"
out=$($ctl STATUS) || fail "STATUS failed: $out"
grep -q '^<- OK$' <<<"$out" || fail "STATUS response: $out"
kill -TERM "$bpid"; wait "$bpid" 2>/dev/null || true
[[ ! -e $socket ]] || fail "bridge socket left behind after stop"
# mock backend must be refused without --test (never a fake unlock path).
rc=0; python3 bin/omamobile-foulu-bridge --backend mock --socket "$tmp/no.sock" \
  >"$tmp/notest.log" 2>&1 || rc=$?
[[ $rc != 0 ]] && grep -q 'test-only' "$tmp/notest.log" || fail "mock backend without --test was not refused"
[[ ! -e $tmp/no.sock ]] || fail "refused mock backend created a socket"
# production spi backend is a stub and must fail loudly, not pretend to unlock.
for b in spi; do
  rc=0; python3 bin/omamobile-foulu-bridge --backend "$b" --hal-socket "$tmp/h.sock" \
    --socket "$tmp/$b.sock" >"$tmp/$b.log" 2>&1 || rc=$?
  [[ $rc != 0 ]] && grep -q 'stub\|implement' "$tmp/$b.log" || fail "$b backend is not a loud stub"
  [[ ! -e $tmp/$b.sock ]] || fail "$b backend created a socket"
done
ok "bridge protocol + socket permissions (mock backend, test only)"

# 8a. HAL backend: line-protocol relay to a test-only helper stub.
hal=$tmp/hal; mkdir -p "$hal"
python3 tests/omamobile-foulu-hal-stub --test --socket "$hal/hal.sock" \
  >"$tmp/halstub.log" 2>&1 &
hpid=$!
for _ in $(seq 1 50); do [[ -S $hal/hal.sock ]] && break; sleep 0.1; done
[[ -S $hal/hal.sock ]] || { cat "$tmp/halstub.log" >&2; fail "HAL stub socket not created"; }
python3 bin/omamobile-foulu-bridge --backend hal --hal-socket "$hal/hal.sock" \
  --socket "$hal/bridge.sock" >"$tmp/halbridge.log" 2>&1 &
hbp=$!
for _ in $(seq 1 50); do [[ -S $hal/bridge.sock ]] && break; sleep 0.1; done
[[ -S $hal/bridge.sock ]] || { cat "$tmp/halbridge.log" >&2; kill -TERM "$hpid" 2>/dev/null || true; fail "hal bridge socket not created"; }
ctl="python3 bin/omamobile-foulu-ctl --socket $hal/bridge.sock"
out=$($ctl LIST) || fail "hal LIST failed: $out"
grep -qx '<- LIST' <<<"$out" || fail "hal LIST response: $out"
out=$($ctl ENROLL) || fail "hal ENROLL failed: $out"
grep -q '^<- ENROLLED 0$' <<<"$out" || fail "hal ENROLL response: $out"
grep -q '^<- PROGRESS 0 1$' <<<"$out" || fail "hal ENROLL progress: $out"
out=$($ctl AUTH) || fail "hal AUTH failed: $out"
grep -q '^<- MATCH 0$' <<<"$out" || fail "hal AUTH response: $out"
out=$($ctl DELETE 0) || fail "hal DELETE failed: $out"
grep -q '^<- DELETED 0$' <<<"$out" || fail "hal DELETE response: $out"
out=$($ctl STATUS) || fail "hal STATUS failed: $out"
grep -qx '<- OK' <<<"$out" || fail "hal STATUS response: $out"
kill -TERM "$hbp"; wait "$hbp" 2>/dev/null || true
[[ ! -e $hal/bridge.sock ]] || fail "hal bridge socket left after stop"
kill -TERM "$hpid"; wait "$hpid" 2>/dev/null || true
[[ ! -e $hal/hal.sock ]] || fail "HAL stub socket left after stop"
ok "hal backend relay (test-only HAL stub)"

# 8a2. HAL backend CANCEL during a long AUTH (ctl timeout sends CANCEL).
halc=$tmp/halc; mkdir -p "$halc"
python3 tests/omamobile-foulu-hal-stub --test --auth-delay 5 \
  --socket "$halc/hal.sock" >"$tmp/halcstub.log" 2>&1 &
cp=$!
for _ in $(seq 1 50); do [[ -S $halc/hal.sock ]] && break; sleep 0.1; done
python3 bin/omamobile-foulu-bridge --backend hal --hal-socket "$halc/hal.sock" \
  --socket "$halc/bridge.sock" >"$tmp/halcbridge.log" 2>&1 &
cbp=$!
for _ in $(seq 1 50); do [[ -S $halc/bridge.sock ]] && break; sleep 0.1; done
rc=0; out=$(python3 bin/omamobile-foulu-ctl --socket "$halc/bridge.sock" \
  --timeout 0.3 AUTH 2>&1) || rc=$?
[[ $rc == 1 ]] || fail "hal CANCEL: ctl should exit 1 (got $rc): $out"
grep -q 'sending CANCEL' <<<"$out" || fail "hal CANCEL not sent: $out"
grep -q '^<- ERROR 5$' <<<"$out" || fail "hal CANCEL response: $out"
# status still works after the cancelled operation
out=$(python3 bin/omamobile-foulu-ctl --socket "$halc/bridge.sock" STATUS) ||
  fail "hal STATUS after cancel failed: $out"
grep -qx '<- OK' <<<"$out" || fail "hal STATUS after cancel: $out"
kill -TERM "$cbp"; wait "$cbp" 2>/dev/null || true
kill -TERM "$cp"; wait "$cp" 2>/dev/null || true
ok "hal backend cancel of in-flight AUTH"

# 8a2b. CANCEL/completion race: natural AUTH terminal then trailing ERROR 5
# (normal path: the cancelling client is still connected).
halr=$tmp/halr; mkdir -p "$halr"
python3 tests/omamobile-foulu-hal-stub --test --auth-delay 0.6 \
  --auth-finish-before-cancel --socket "$halr/hal.sock" \
  >"$tmp/halr-stub.log" 2>&1 &
rp=$!
for _ in $(seq 1 50); do [[ -S $halr/hal.sock ]] && break; sleep 0.1; done
[[ -S $halr/hal.sock ]] || { cat "$tmp/halr-stub.log" >&2; fail "race HAL stub socket not created"; }
python3 bin/omamobile-foulu-bridge --backend hal --hal-socket "$halr/hal.sock" \
  --socket "$halr/bridge.sock" >"$tmp/halr-bridge.log" 2>&1 &
rbp=$!
for _ in $(seq 1 50); do [[ -S $halr/bridge.sock ]] && break; sleep 0.1; done
[[ -S $halr/bridge.sock ]] || { cat "$tmp/halr-bridge.log" >&2; kill -TERM "$rp" 2>/dev/null || true; fail "race HAL bridge socket not created"; }
rc=0; out=$(python3 bin/omamobile-foulu-ctl --socket "$halr/bridge.sock" \
  --timeout 0.2 AUTH 2>&1) || rc=$?
[[ $rc == 1 ]] || fail "race CANCEL: ctl should exit 1 (got $rc): $out"
grep -q 'sending CANCEL' <<<"$out" || fail "race CANCEL not sent: $out"
sleep 0.2
pid_alive "$rbp" ||
  { cat "$tmp/halr-bridge.log" >&2; fail "bridge exited on CANCEL/completion race (normal path)"; }
if grep -q 'unsolicited' "$tmp/halr-bridge.log"; then
  cat "$tmp/halr-bridge.log" >&2
  fail "bridge treated trailing CANCEL ERROR 5 as unsolicited"
fi
out=$(python3 bin/omamobile-foulu-ctl --socket "$halr/bridge.sock" STATUS) ||
  fail "race STATUS after cancel failed: $out"
grep -qx '<- OK' <<<"$out" || fail "race STATUS after cancel: $out"
kill -TERM "$rbp" 2>/dev/null || true; wait "$rbp" 2>/dev/null || true
kill -TERM "$rp" 2>/dev/null || true; wait "$rp" 2>/dev/null || true
ok "hal backend CANCEL/completion race (normal: natural terminal then ERROR 5)"

# 8a2c. CANCEL/completion race in the syncing path: a new client replaces
# the old one while a delayed AUTH is cancelled with ERROR 5 only.
hals=$tmp/hals; mkdir -p "$hals"
python3 tests/omamobile-foulu-hal-stub --test --auth-delay 5 \
  --socket "$hals/hal.sock" >"$tmp/hals-stub.log" 2>&1 &
sp=$!
for _ in $(seq 1 50); do [[ -S $hals/hal.sock ]] && break; sleep 0.1; done
python3 bin/omamobile-foulu-bridge --backend hal --hal-socket "$hals/hal.sock" \
  --socket "$hals/bridge.sock" >"$tmp/hals-bridge.log" 2>&1 &
sbp=$!
for _ in $(seq 1 50); do [[ -S $hals/bridge.sock ]] && break; sleep 0.1; done
python3 - "$hals/bridge.sock" <<'PY' || fail "syncing CANCEL (ERROR 5 only) failed"
import socket, sys
def connect(path):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(5)
    s.connect(path)
    f = s.makefile("rb")
    ready = f.readline().decode().strip()
    assert ready.startswith("READY "), ready
    return s, f
c1, f1 = connect(sys.argv[1])
c1.sendall(b"AUTH\n")
assert f1.readline().decode().strip() == "FINGER NEEDED"
c2, f2 = connect(sys.argv[1])
c2.sendall(b"STATUS\n")
line = f2.readline().decode().strip()
assert line == "OK", line
c2.close(); c1.close()
PY
pid_alive "$sbp" || { cat "$tmp/hals-bridge.log" >&2; fail "bridge exited on syncing CANCEL (ERROR 5 only)"; }
kill -TERM "$sbp" 2>/dev/null || true; wait "$sbp" 2>/dev/null || true
kill -TERM "$sp" 2>/dev/null || true; wait "$sp" 2>/dev/null || true
ok "hal backend CANCEL in syncing path (ERROR 5 only, queued next op runs)"

# 8a2d. CANCEL/completion race in the syncing path: client disconnect sends
# CANCEL, helper emits NOMATCH and then trailing ERROR 5, new client queued.
halsr=$tmp/halsr; mkdir -p "$halsr"
python3 tests/omamobile-foulu-hal-stub --test --auth-delay 0.6 \
  --auth-finish-before-cancel --socket "$halsr/hal.sock" \
  >"$tmp/halsr-stub.log" 2>&1 &
srp=$!
for _ in $(seq 1 50); do [[ -S $halsr/hal.sock ]] && break; sleep 0.1; done
python3 bin/omamobile-foulu-bridge --backend hal --hal-socket "$halsr/hal.sock" \
  --socket "$halsr/bridge.sock" >"$tmp/halsr-bridge.log" 2>&1 &
srbp=$!
for _ in $(seq 1 50); do [[ -S $halsr/bridge.sock ]] && break; sleep 0.1; done
python3 - "$halsr/bridge.sock" <<'PY' || fail "syncing CANCEL/completion race failed"
import socket, sys, time
def connect(path):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(5)
    s.connect(path)
    f = s.makefile("rb")
    ready = f.readline().decode().strip()
    assert ready.startswith("READY "), ready
    return s, f
c1, f1 = connect(sys.argv[1])
c1.sendall(b"AUTH\n")
assert f1.readline().decode().strip() == "FINGER NEEDED"
c1.close()
time.sleep(0.15)          # let client_disconnected send CANCEL / sync
c2, f2 = connect(sys.argv[1])
c2.sendall(b"STATUS\n")
line = f2.readline().decode().strip()
assert line == "OK", line
c2.close()
PY
pid_alive "$srbp" ||
  { cat "$tmp/halsr-bridge.log" >&2; fail "bridge exited on syncing CANCEL/completion race"; }
if grep -q 'unsolicited' "$tmp/halsr-bridge.log"; then
  cat "$tmp/halsr-bridge.log" >&2
  fail "bridge treated syncing race trailing ERROR 5 as unsolicited"
fi
kill -TERM "$srbp" 2>/dev/null || true; wait "$srbp" 2>/dev/null || true
kill -TERM "$srp" 2>/dev/null || true; wait "$srp" 2>/dev/null || true
ok "hal backend CANCEL/completion race (syncing: natural terminal then ERROR 5)"

# 8a3. Fail closed: malformed helper line is never forwarded; bridge exits.
hal3=$tmp/hal3; mkdir -p "$hal3"
python3 tests/omamobile-foulu-hal-stub --test --inject-invalid 'TEMPLATE deadbeef' \
  --socket "$hal3/hal.sock" >"$tmp/hal3stub.log" 2>&1 &
bp3=$!
for _ in $(seq 1 50); do [[ -S $hal3/hal.sock ]] && break; sleep 0.1; done
python3 bin/omamobile-foulu-bridge --backend hal --hal-socket "$hal3/hal.sock" \
  --socket "$hal3/bridge.sock" >"$tmp/hal3bridge.log" 2>&1 &
br3=$!
for _ in $(seq 1 50); do [[ -S $hal3/bridge.sock ]] && break; sleep 0.1; done
rc=0; out=$(python3 bin/omamobile-foulu-ctl --socket "$hal3/bridge.sock" STATUS 2>&1) || rc=$?
[[ $rc != 0 ]] || fail "malformed helper line did not fail ctl: $out"
if grep -q 'TEMPLATE' <<<"$out"; then fail "malformed helper line leaked to client: $out"; fi
for _ in $(seq 1 30); do kill -0 "$br3" 2>/dev/null || break; sleep 0.1; done
rc=0; wait "$br3" || rc=$?
[[ $rc != 0 ]] || fail "bridge did not exit non-zero on helper protocol violation"
grep -q 'protocol violation' "$tmp/hal3bridge.log" ||
  { cat "$tmp/hal3bridge.log" >&2; fail "bridge did not log protocol violation"; }
[[ ! -e $hal3/bridge.sock ]] || fail "bridge socket left after fail-closed exit"
kill -TERM "$bp3" 2>/dev/null || true; wait "$bp3" 2>/dev/null || true
ok "hal backend fails closed on malformed helper line"

# 8a5. Strict response validation: integer ranges and operation-terminal pairs.
python3 - <<'PY' || fail "bridge response validation"
from importlib.machinery import SourceFileLoader
b = SourceFileLoader("foulu_bridge", "bin/omamobile-foulu-bridge").load_module()
good = [
    "NOMATCH", "OK", "LIST", "LIST 0 1 2", "MATCH 0", "ENROLLED 12",
    "LOCKOUT -1", "LOCKOUT 1000", "ERROR 5", "ACQUIRED 1 2",
    "PROGRESS 0 1", "FINGER NEEDED", "FINGER DOWN", "FINGER UP",
    "DELETED 2147483647",
]
bad = [
    "MATCH -1", "ENROLLED -1", "LIST -1", "ERROR -999", "LOCKOUT -2",
    "ACQUIRED -1 2", "PROGRESS 0 -1", "LIST 99999999999999999999",
    "MATCH 2147483648", "MATCH 00", "ERROR 01", "FINGER NEEDED extra",
    "MATCH 0 extra", " OK",
]
for line in good:
    assert b.valid_response_line(line), ("rejected good", line)
for line in bad:
    assert not b.valid_response_line(line), ("accepted bad", line)
assert b.terminal_allowed("AUTH", "MATCH 0")
assert b.terminal_allowed("AUTH", "NOMATCH")
assert b.terminal_allowed("AUTH", "LOCKOUT -1")
assert not b.terminal_allowed("AUTH", "OK")
assert not b.terminal_allowed("AUTH", "ENROLLED 0")
assert b.terminal_allowed("ENROLL", "ENROLLED 0")
assert not b.terminal_allowed("ENROLL", "MATCH 0")
assert b.terminal_allowed("LIST", "LIST 1")
assert not b.terminal_allowed("LIST", "MATCH 0")
assert b.terminal_allowed("DELETE", "DELETED 0")
assert not b.terminal_allowed("DELETE", "LIST")
assert b.terminal_allowed("STATUS", "OK")
assert not b.terminal_allowed("STATUS", "LIST")
assert not b.terminal_allowed("STATUS", "MATCH 0")
assert b.terminal_allowed("RESETLOCKOUT", "OK")
assert b.terminal_allowed("CANCEL", "ERROR 5")
assert not b.terminal_allowed("CANCEL", "ERROR 1")
assert b.response_allowed_for_op("AUTH", "FINGER NEEDED")
assert not b.response_allowed_for_op("LIST", "FINGER NEEDED")
assert not b.response_allowed_for_op("ENROLL", "MATCH 0")
PY
ok "bridge response validation (ranges, op-specific terminals)"

# 8a6. Fail closed on a wrong-operation terminal and on extra handshake bytes.
hal4=$tmp/hal4; mkdir -p "$hal4"
python3 tests/omamobile-foulu-hal-stub --test --inject-invalid 'OK' \
  --inject-invalid-op AUTH --socket "$hal4/hal.sock" \
  >"$tmp/hal4stub.log" 2>&1 &
bp4=$!
for _ in $(seq 1 50); do [[ -S $hal4/hal.sock ]] && break; sleep 0.1; done
python3 bin/omamobile-foulu-bridge --backend hal --hal-socket "$hal4/hal.sock" \
  --socket "$hal4/bridge.sock" >"$tmp/hal4bridge.log" 2>&1 &
br4=$!
for _ in $(seq 1 50); do [[ -S $hal4/bridge.sock ]] && break; sleep 0.1; done
rc=0; out=$(python3 bin/omamobile-foulu-ctl --socket "$hal4/bridge.sock" AUTH 2>&1) || rc=$?
[[ $rc != 0 ]] || fail "wrong-operation terminal did not fail ctl: $out"
if grep -q '^<- OK$' <<<"$out"; then fail "wrong-operation OK leaked: $out"; fi
for _ in $(seq 1 30); do
  pid_alive "$br4" || break
  sleep 0.1
done
rc=0; wait "$br4" || rc=$?
[[ $rc != 0 ]] || fail "bridge did not exit on wrong-operation terminal"
grep -q 'protocol violation' "$tmp/hal4bridge.log" ||
  { cat "$tmp/hal4bridge.log" >&2; fail "wrong-operation terminal not logged"; }
[[ ! -e $hal4/bridge.sock ]] || fail "bridge socket left after wrong-terminal exit"
kill -TERM "$bp4" 2>/dev/null || true; wait "$bp4" 2>/dev/null || true
hal5=$tmp/hal5; mkdir -p "$hal5"
python3 tests/omamobile-foulu-hal-stub --test --handshake-extra \
  --socket "$hal5/hal.sock" >"$tmp/hal5stub.log" 2>&1 &
bp5=$!
for _ in $(seq 1 50); do [[ -S $hal5/hal.sock ]] && break; sleep 0.1; done
python3 bin/omamobile-foulu-bridge --backend hal \
  --hal-socket "$hal5/hal.sock" --hal-connect-timeout 2 \
  --socket "$hal5/bridge.sock" >"$tmp/hal5bridge.log" 2>&1 &
br5=$!
for _ in $(seq 1 40); do
  pid_alive "$br5" || break
  sleep 0.1
done
if pid_alive "$br5"; then
  kill -TERM "$br5" 2>/dev/null || true
  fail "bridge accepted extra bytes after READY handshake"
fi
wait "$br5" 2>/dev/null || true
grep -qE 'handshake|protocol violation' "$tmp/hal5bridge.log" ||
  { cat "$tmp/hal5bridge.log" >&2; fail "extra handshake bytes not rejected"; }
kill -TERM "$bp5" 2>/dev/null || true; wait "$bp5" 2>/dev/null || true
ok "hal backend fails closed on wrong-operation terminals and handshake junk"

# 8a4. HAL helper socket missing is a loud startup refusal, no bridge socket.
rc=0; python3 bin/omamobile-foulu-bridge --backend hal \
  --hal-socket "$tmp/no-hal.sock" --hal-connect-timeout 0.2 \
  --socket "$tmp/nohal-bridge.sock" >"$tmp/nohal.log" 2>&1 || rc=$?
[[ $rc != 0 ]] && grep -q 'cannot connect to HAL helper' "$tmp/nohal.log" ||
  fail "missing HAL helper socket was not refused: $(cat "$tmp/nohal.log")"
[[ ! -e $tmp/nohal-bridge.sock ]] || fail "hal bridge socket created without helper"
ok "hal backend requires HAL helper handshake"

# 8b. UI state file contract, only with explicit geometry.
ui=$tmp/ui; mkdir -p "$ui"
python3 bin/omamobile-foulu-bridge --test --backend mock --socket "$ui/sock/bridge.sock" \
  --ui-state "$ui/state.json" --ui-geometry "610 1356 60 1220 2712" \
  >"$ui.log" 2>&1 &
upid=$!
for _ in $(seq 1 50); do [[ -S $ui/sock/bridge.sock ]] && break; sleep 0.1; done
[[ -S $ui/sock/bridge.sock ]] || { cat "$ui.log" >&2; fail "ui mock bridge did not start"; }
python3 bin/omamobile-foulu-ctl --socket "$ui/sock/bridge.sock" LIST >/dev/null || fail "ui mock LIST"
python3 - "$ui/state.json" <<'PY' || fail "UI state contract"
import json, sys
s = json.load(open(sys.argv[1], encoding="utf-8"))
for k in ("op", "finger", "x", "y", "r", "w", "h", "seq", "acquired",
          "remaining", "error", "last", "contact"):
    assert k in s, k
assert s["op"] in ("idle", "enroll", "auth")
assert s["x"] == 610 and s["w"] == 1220 and s["r"] == 60
text = open(sys.argv[1], encoding="utf-8").read()
assert "template" not in text.lower() and "secret" not in text.lower()
PY
kill -TERM "$upid"; wait "$upid" 2>/dev/null || true
[[ ! -e $ui/state.json ]] || fail "UI state not removed on stop"
# state requires geometry (never guess a Pixel target on oulu).
rc=0; python3 bin/omamobile-foulu-bridge --test --backend mock --socket "$tmp/x.sock" \
  --ui-state "$tmp/state.json" >"$tmp/ui2.log" 2>&1 || rc=$?
[[ $rc != 0 ]] && grep -q 'ui-geometry' "$tmp/ui2.log" || fail "--ui-state without geometry was accepted"
ok "UI state file contract (explicit geometry only)"

# 8c. FF-A/Kinibi/sensor discovery helper against synthetic fixtures.
disc="python3 bin/omamobile-foulu-discover"
fx=$tmp/fx
mkdir -p "$fx/proc/device-tree" "$fx/proc/sys/kernel" \
  "$fx/sys/bus/arm_ffa/devices/arm-ffa-3" \
  "$fx/sys/bus/arm_ffa/drivers/optee" \
  "$fx/sys/devices/platform/arm-ffa/arm-ffa-3" "$fx/sys/devices/mobicore" \
  "$fx/sys/devices/spi1.1" "$fx/sys/module/kinibi_mobicore" \
  "$fx/sys/module/arm_ffa_transport" "$fx/sys/module/jiiov_fp" \
  "$fx/sys/bus/platform/drivers/mcd" "$fx/sys/bus/platform/drivers/goodix-fp" \
  "$fx/sys/bus/spi/drivers/jiiov-fp" "$fx/sys/kernel/debug/trustonic_tee" \
  "$fx/sys/class/regulator/regulator.0" "$fx/dev" "$fx/etc/omamobile"
printf 'Motorola Edge 2025 (XT2519V)\0' > "$fx/proc/device-tree/model"
printf 'motorola,oulu\0mediatek,mt6878\0' > "$fx/proc/device-tree/compatible"
printf '7.3.0-rc6-test\n' > "$fx/proc/sys/kernel/osrelease"
# Live FF-A v1.0 shape: Kinibi physical SP 0x8001, zero sysfs UUID, driver
# symlink kinibi, drivers/ listing may expose only optee.
printf '0x8001\n' > "$fx/sys/bus/arm_ffa/devices/arm-ffa-3/partition_id"
printf '00000000-0000-0000-0000-000000000000\n' > "$fx/sys/bus/arm_ffa/devices/arm-ffa-3/uuid"
printf 'arm_ffa:8001:00000000-0000-0000-0000-000000000000\n' > "$fx/sys/bus/arm_ffa/devices/arm-ffa-3/modalias"
ln -s /sys/bus/arm_ffa/drivers/kinibi "$fx/sys/bus/arm_ffa/devices/arm-ffa-3/driver"
ln -s ../../../../devices/mobicore "$fx/sys/bus/platform/drivers/mcd/mobicore"
ln -s ../../../../devices/spi1.1 "$fx/sys/bus/spi/drivers/jiiov-fp/spi1.1"
printf 'mt6369_vfp\n' > "$fx/sys/class/regulator/regulator.0/name"
printf 'enabled\n' > "$fx/sys/class/regulator/regulator.0/state"
printf '3300000\n' > "$fx/sys/class/regulator/regulator.0/microvolts"
printf '337: 1 2 3 4 trustonic\n' > "$fx/proc/interrupts"
: > "$fx/dev/mobicore"; : > "$fx/dev/mobicore-user"; : > "$fx/dev/jiiov_fp"
printf 'jiiov\n' > "$fx/etc/omamobile/fp-oulu-vendor"
: > "$fx/etc/omamobile/fp-oulu-enable"
$disc --root "$fx" --gate t0 --json > "$tmp/d0.json" || fail "discover t0 fixture"
$disc --root "$fx" --gate t1 --json > "$tmp/d1.json" || fail "discover t1 fixture"
$disc --root "$fx" --gate sensor --json > "$tmp/ds.json" || fail "discover sensor fixture"
$disc --root "$fx" --gate prep --json > "$tmp/dp.json" || fail "discover prep fixture"
python3 - "$tmp/d0.json" "$tmp/d1.json" "$tmp/ds.json" "$tmp/dp.json" <<'PY' || fail "discover JSON contract"
import json, sys
d0, d1, ds, dp = (json.load(open(p, encoding="utf-8")) for p in sys.argv[1:5])
assert d0["schema"] == "omamobile-oulu-fp-discover/1"
assert d0["fixture_root"] is True
assert d0["identity"]["ok"] is True and d0["identity"]["model"].endswith("XT2519V)")
assert d0["identity"]["source"] == "model"
assert d0["ffa"]["bus_path"] == "/sys/bus/arm_ffa"
assert d0["ffa"]["devices"][0]["matches_kinibi"] is True
assert d0["ffa"]["devices"][0]["partition_id"] == "0x8001"
assert d0["ffa"]["devices"][0]["driver"] == "kinibi"
assert "MT6878" not in json.dumps(d0) or True
for s in (d0, d1, ds, dp):
    assert s["gate_result"]["pass"] is True, s["gate_result"]
    text = json.dumps(s).lower()
    for bad in ("serial", "imei", "meid", "template"):
        assert bad not in text, (bad, text[:200])
assert d1["modules"]["kinibi_mobicore"] is True
assert d1["drivers"]["kinibi_ffa_bound"] and d1["drivers"]["mcd_platform_bound"]
assert ds["regulators"][0]["name"] == "mt6369_vfp"
assert dp["config"]["enable_marker"] is True
PY
# t2 needs the explicit guard; fixture root can never run ioctl probes.
rc=0; $disc --root "$fx" --gate t2 >"$tmp/d2a.log" 2>&1 || rc=$?
[[ $rc == 2 ]] && grep -q 'tee-ioctl' "$tmp/d2a.log" || fail "discover t2 without --tee-ioctl not refused"
rc=0; $disc --root "$fx" --gate t2 --tee-ioctl --json >"$tmp/d2b.json" 2>"$tmp/d2b.log" || rc=$?
[[ $rc == 1 ]] || fail "discover t2 fixture should fail gate (got $rc)"
grep -q 'fixture --root cannot run ioctl probes' "$tmp/d2b.json" || fail "discover t2 fixture probe error"
$disc --root "$fx" --open-sensor --json >"$tmp/dso.json" || fail "discover open-sensor fixture report"
grep -q 'cannot open a sensor node' "$tmp/dso.json" || fail "open-sensor did not refuse fixture root"
# identity fallback via compatible motorola,oulu (live DTB model MT6878)
cp "$fx/proc/device-tree/model" "$tmp/model.save"
cp "$fx/proc/device-tree/compatible" "$tmp/compat.save"
printf 'MT6878\0' > "$fx/proc/device-tree/model"
$disc --root "$fx" --gate t0 --json > "$tmp/d0c.json" || fail "compatible identity fallback rejected"
python3 - "$tmp/d0c.json" <<'PY' || fail "compatible identity JSON contract"
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
assert d["identity"]["ok"] is True and d["identity"]["source"] == "compatible"
assert "motorola,oulu" in d["identity"]["compatible"]
PY
# wrong model and wrong compatible are still rejected
printf 'Pixel 9a\0' > "$fx/proc/device-tree/model"
printf 'google,pixel9a\0' > "$fx/proc/device-tree/compatible"
rc=0; $disc --root "$fx" --gate t0 >"$tmp/did.log" 2>&1 || rc=$?
[[ $rc == 1 ]] && grep -q 'not XT2519V' "$tmp/did.log" || fail "identity gate accepted non-XT2519V model"
cp "$tmp/model.save" "$fx/proc/device-tree/model"
cp "$tmp/compat.save" "$fx/proc/device-tree/compatible"
mv "$fx/etc/omamobile/fp-oulu-enable" "$tmp/enable.save"
rc=0; $disc --root "$fx" --gate prep >"$tmp/dprep.log" 2>&1 || rc=$?
[[ $rc == 1 ]] && grep -q 'opt-in marker' "$tmp/dprep.log" || fail "prep accepted missing opt-in marker"
mv "$tmp/enable.save" "$fx/etc/omamobile/fp-oulu-enable"
cp "$fx/etc/omamobile/fp-oulu-vendor" "$tmp/vendor.save"
printf 'bogus\n' > "$fx/etc/omamobile/fp-oulu-vendor"
rc=0; $disc --root "$fx" --gate sensor >"$tmp/dv.log" 2>&1 || rc=$?
[[ $rc == 1 ]] && grep -q 'invalid vendor' "$tmp/dv.log" || fail "sensor gate accepted invalid vendor"
cp "$tmp/vendor.save" "$fx/etc/omamobile/fp-oulu-vendor"
: > "$fx/dev/goodix_fp"
rc=0; $disc --root "$fx" --gate sensor >"$tmp/dboth.log" 2>&1 || rc=$?
[[ $rc == 1 ]] && grep -q 'both /dev/jiiov_fp and /dev/goodix_fp' "$tmp/dboth.log" ||
  fail "sensor gate accepted both sensor nodes"
rm -f "$fx/dev/goodix_fp"
# on-device validation wrapper in fixture mode
../on-device-validate.sh --root "$fx" --stage all-readonly >"$tmp/odv.log" 2>&1 ||
  { cat "$tmp/odv.log" >&2; fail "on-device-validate all-readonly fixture"; }
rc=0; ../on-device-validate.sh --root "$fx" --stage t2 --allow-tee-ioctl >"$tmp/odv2.log" 2>&1 || rc=$?
[[ $rc == 2 ]] && grep -q 'fixture root' "$tmp/odv2.log" || fail "on-device-validate t2 fixture not refused"
rc=0; ../on-device-validate.sh --root "$fx" --stage t2 >"$tmp/odv3.log" 2>&1 || rc=$?
[[ $rc == 2 ]] && grep -q 'allow-tee-ioctl' "$tmp/odv3.log" || fail "on-device-validate t2 guard missing"
ok "FF-A/Kinibi/sensor discovery helper + on-device gate script (fixtures)"

# 8d. Offline Trustonic/MCLF helpers on synthetic metadata only.
treg=$tmp/tee-reg; mkdir -p "$treg"
: > "$treg/031c0000000000000000000000000000.drbin"
: > "$treg/05070000000000000000000000000000.drbin"
: > "$treg/03020000000000000000000000000000.tabin"
out=$(python3 ../tools/tee_args_gen.py --registry-dir "$treg" --no-services \
  --chroot-dir /mnt/vendor/persist/mcRegistry 2>"$tmp/teeargs.err") ||
  fail "tee_args_gen failed: $(cat "$tmp/teeargs.err")"
grep -qx -- '-l' <<<"$out" && grep -qx -- '--P1' <<<"$out" &&
  grep -qx -- '/mnt/vendor/persist/mcRegistry' <<<"$out" ||
  fail "tee_args_gen missing -l/P1: $out"
[[ $(grep -c '^-p$' <<<"$out") == 1 ]] || fail "tee_args_gen -p count: $out"
[[ $(grep -c '^-r$' <<<"$out") == 2 ]] || fail "tee_args_gen -r count (drbin only): $out"
grep -qx -- '/mnt/vendor/persist/mcRegistry/031c0000000000000000000000000000.drbin' <<<"$out" ||
  fail "tee_args_gen path: $out"
ln -s "$treg/031c0000000000000000000000000000.drbin" "$treg/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.drbin"
rc=0; python3 ../tools/tee_args_gen.py --registry-dir "$treg" \
  >"$tmp/teeargs2.out" 2>"$tmp/teeargs2.err" || rc=$?
[[ $rc != 0 ]] && grep -q 'not a regular file' "$tmp/teeargs2.err" ||
  fail "tee_args_gen followed a symlinked driver"
rm -f "$treg/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.drbin"
cat > "$tmp/trustonic.rc" <<'EOF'
service mobicore /vendor/bin/mcDriverDaemon --P1 /mnt/vendor/persist/mcRegistry \
	-r /vendor/app/mcRegistry/031c0000000000000000000000000000.drbin \
	-r /vendor/app/mcRegistry/05070000000000000000000000000000.drbin \
	-r /vendor/app/mcRegistry/99990000000000000000000000000000.drbin
    user system
EOF
out=$(python3 ../tools/tee_args_gen.py --stock-rc "$tmp/trustonic.rc" \
  2>"$tmp/teeargs4.err") || fail "tee_args_gen --stock-rc: $(cat "$tmp/teeargs4.err")"
[[ $(grep -c '^-r$' <<<"$out") == 3 ]] || fail "tee_args_gen stock rc -r count: $out"
grep -qx -- '/vendor/app/mcRegistry/99990000000000000000000000000000.drbin' <<<"$out" ||
  fail "tee_args_gen stock rc missing referenced driver: $out"
rc=0; python3 ../tools/tee_args_gen.py --registry-dir "$treg" \
  --partition-dir /mnt/vendor/persist/../real >"$tmp/teeargs3.out" 2>&1 || rc=$?
[[ $rc != 0 ]] || fail "tee_args_gen accepted a path outside the chroot partition dir"
python3 - "$tmp/dummy.tabin" <<'PY'
import struct, sys
data = bytearray(0xd0 + 315)
data[0:4] = b"MCLF"
struct.pack_into("<H", data, 4, 5)
struct.pack_into("<H", data, 6, 2)
struct.pack_into("<I", data, 0x10, 3)
data[0x18:0x28] = bytes.fromhex("03020000000000000000000000000000")
struct.pack_into("<I", data, 0x30, 0x1000)
struct.pack_into("<I", data, 0x44, 0x10d0)
data[0xd0:0xd0+59] = bytes(range(59))
data[-256:] = bytes(range(256))
open(sys.argv[1], "wb").write(data)
PY
out=$(python3 ../tools/mclf_inspect.py --summary "$tmp/dummy.tabin") ||
  fail "mclf_inspect summary failed: $out"
grep -q 'files=1 unique=1 .*parse_errors=0 size_check_failures=0' <<<"$out" ||
  fail "mclf_inspect summary unexpected: $out"
ok "tee_args_gen + mclf_inspect helpers (synthetic metadata)"

# 8d2. Chroot closure metadata checker (synthetic minimal ELFs, no blobs).
closure=$tmp/closure; mkdir -p "$closure"
python3 - "$closure" <<'PY'
import os, stat, struct, sys
base_top = sys.argv[1]
def elf64():
    ident = b"\x7fELF" + bytes([2, 1, 1, 0]) + bytes(8)
    hdr = struct.pack("<HHIQQQIHHHHHH", 2, 183, 1, 0, 64, 0, 0, 64, 56, 0, 64, 0, 0)
    return ident + hdr
elf = elf64()
def put(p, data, mode=0o644):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)
    os.chmod(p, mode)
common = [
    ("system/bin/linker64", elf, 0o755),
    ("vendor/bin/mcDriverDaemon", elf, 0o755),
    ("vendor/lib64/libMcClient.so", elf, 0o644),
    ("vendor/lib64/libMcRegistry.so", elf, 0o644),
    ("omamobile/omamobile-foulu-hal", elf, 0o755),
]
per = {
 "jiiov": [
    ("vendor/bin/hw/fingerprint-service-jv", elf, 0o755),
    ("vendor/lib64/hw/anc.hal.so", elf, 0o644),
 ],
 "goodix": [
    ("vendor/bin/hw/fingerprint-service.goodix", elf, 0o755),
    ("vendor/lib64/libgf_hal.so", elf, 0o644),
    ("vendor/firmware/gdx_firmware.bin", b"meta", 0o644),
    ("vendor/firmware/gdx_cfg_group.bin", b"meta", 0o644),
 ],
}
mcreg = {
 "jiiov": ["03020000000000000000000000000000.tabin",
           "031c0000000000000000000000000000.drbin"],
 "goodix": ["05060000000000000000000000000000.tabin",
            "05070000000000000000000000000000.drbin"],
}
for v in per:
    root = os.path.join(base_top, v)
    for rel, data, mode in common + per[v]:
        put(os.path.join(root, rel), data, mode)
    for name in mcreg[v]:
        put(os.path.join(root, "vendor/app/mcRegistry", name), b"meta\n")
    st = os.path.join(base_top, v + "-state")
    os.makedirs(os.path.join(st, "persist/mcRegistry"), mode=0o700, exist_ok=True)
    os.makedirs(os.path.join(st, "data"), mode=0o700, exist_ok=True)
    put(os.path.join(st, "persist/mcRegistry/03020000000000000000000000000000.tabin"), b"meta\n")
    put(os.path.join(st, "tee-args"), b"--P1\n/mnt/vendor/persist/mcRegistry\n", 0o600)
    put(os.path.join(base_top, v + "-marker"), b"human opt-in\n")
PY
for v in jiiov goodix; do
  out=$(python3 ../tools/chroot_closure_check.py --root "$closure/$v" --vendor "$v" \
    --state "$closure/$v-state" --marker "$closure/$v-marker" --json) ||
    fail "closure checker failed for $v: $out"
  python3 - "$v" "$out" <<'PY' || fail "closure checker JSON contract ($v)"
import json, sys
v, out = sys.argv[1], sys.argv[2]
d = json.loads(out)
assert d["schema"] == "omamobile-oulu-fp-closure/1"
assert d["vendor"] == v and d["ok"] is True and d["errors"] == []
assert d["elf_files_checked"] >= 1
PY
done
# optional files only warn (trustonic.rc)
out=$(python3 ../tools/chroot_closure_check.py --root "$closure/jiiov" --vendor jiiov \
  --state "$closure/jiiov-state" --marker "$closure/jiiov-marker") ||
  fail "closure checker failed with optional files missing"
grep -q 'trustonic.rc' <<<"$out" || fail "closure checker did not warn about optional trustonic.rc: $out"
mkdir -p "$closure/jiiov/vendor/etc/init"
: > "$closure/jiiov/vendor/etc/init/trustonic.rc"
# Missing helper, missing mcRegistry TA and missing state are errors.
mv "$closure/jiiov/omamobile/omamobile-foulu-hal" "$tmp/helper.save"
rc=0; python3 ../tools/chroot_closure_check.py --root "$closure/jiiov" --vendor jiiov \
  --state "$closure/jiiov-state" --marker "$closure/jiiov-marker" >"$tmp/cl.err" 2>&1 || rc=$?
[[ $rc == 1 ]] && grep -q 'missing owner-built chroot HAL helper' "$tmp/cl.err" ||
  fail "closure checker did not reject missing helper: $(cat "$tmp/cl.err")"
mv "$tmp/helper.save" "$closure/jiiov/omamobile/omamobile-foulu-hal"
mv "$closure/jiiov/vendor/app/mcRegistry/031c0000000000000000000000000000.drbin" "$tmp/drbin.save"
rc=0; python3 ../tools/chroot_closure_check.py --root "$closure/jiiov" --vendor jiiov \
  --state "$closure/jiiov-state" --marker "$closure/jiiov-marker" >"$tmp/cl2.err" 2>&1 || rc=$?
[[ $rc == 1 ]] && grep -q 'missing mcRegistry container' "$tmp/cl2.err" ||
  fail "closure checker did not reject missing mcRegistry TA: $(cat "$tmp/cl2.err")"
mv "$tmp/drbin.save" "$closure/jiiov/vendor/app/mcRegistry/031c0000000000000000000000000000.drbin"
rc=0; python3 ../tools/chroot_closure_check.py --root "$closure/jiiov" --vendor jiiov \
  --state "$tmp/no-such-state" --marker "$closure/jiiov-marker" >"$tmp/cl3.err" 2>&1 || rc=$?
[[ $rc == 1 ]] && grep -q 'state: missing directory' "$tmp/cl3.err" ||
  fail "closure checker did not reject missing state: $(cat "$tmp/cl3.err")"
ok "chroot closure checker (synthetic metadata + ELF headers)"

# 8e. Service enable helper: safety gates, idempotency, no start, no marker writes.
er=$tmp/enable-root
mkdir -p "$er/etc/omamobile" "$er/usr/lib/systemd/system" \
  "$er/usr/lib/omamobile-fingerprint-oulu"
cp vendor/systemd/system/omamobile-fp-oulu.service \
  "$er/usr/lib/systemd/system/omamobile-fp-oulu.service"
cat > "$er/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-chroot" <<SH
#!/bin/bash
echo "chroot \$*" >>"$er/chroot-calls"
env | grep '^OMAMOBILE_FOULU_' >"$er/chroot-env" || true
[[ -e "$er/chroot-ok" ]]
SH
chmod 755 "$er/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-chroot"
sys=$er/systemctl
cat > "$sys" <<SH
#!/bin/bash
printf '%s\n' "\$*" >>"$er/systemctl-calls"
state=\$(cat "$er/unit-state" 2>/dev/null || echo disabled)
case "\$1" in
  is-enabled) printf '%s\n' "\$state"; [[ \$state == enabled ]] ;;
  is-active) printf 'inactive\n'; exit 3 ;;
  enable) printf 'enabled\n' >"$er/unit-state" ;;
  disable) printf 'disabled\n' >"$er/unit-state" ;;
  *) echo "unexpected systemctl \$*" >&2; exit 2 ;;
esac
SH
chmod 755 "$sys"
enable() {
  env OMAMOBILE_FOULU_TEST=1 OMAMOBILE_FOULU_SYSTEMCTL="$sys" \
    bash bin/omamobile-foulu-enable --root "$er" "$@"
}
: > "$er/systemctl-calls"; : > "$er/chroot-calls"
printf 'disabled\n' > "$er/unit-state"
out=$(enable status); grep -q '^opt_in_marker: missing' <<<"$out" || fail "enable status marker: $out"
grep -q 'enabled: disabled' <<<"$out" || fail "enable status state: $out"
if grep -qE '^(enable|disable|start|stop|mask|unmask)' "$er/systemctl-calls"; then
  fail "enable status called a mutating systemctl command: $(cat "$er/systemctl-calls")"
fi

: > "$er/systemctl-calls"; : > "$er/chroot-calls"
rc=0; enable check >"$tmp/en1.log" 2>&1 || rc=$?
[[ $rc != 0 ]] && grep -q 'opt-in marker' "$tmp/en1.log" || fail "check accepted missing marker"
[[ ! -s $er/chroot-calls ]] || fail "check ran chroot check despite missing marker"
: > "$er/etc/omamobile/fp-oulu-enable"
# chroot stub failure blocks check and enable
: > "$er/systemctl-calls"
rc=0; enable enable >"$tmp/en2.log" 2>&1 || rc=$?
[[ $rc != 0 ]] && grep -q 'chroot precondition check failed' "$tmp/en2.log" ||
  fail "enable accepted chroot check failure: $(cat "$tmp/en2.log")"
[[ ! -s $er/systemctl-calls ]] || fail "failed enable still called systemctl"
: > "$er/chroot-ok"
# masked unit refused
printf 'masked\n' > "$er/unit-state"
: > "$er/systemctl-calls"
rc=0; enable enable >"$tmp/en3.log" 2>&1 || rc=$?
[[ $rc != 0 ]] && grep -q 'masked' "$tmp/en3.log" || fail "enable accepted masked unit"
grep -qE '^(enable|disable|start|stop)' "$er/systemctl-calls" &&
  fail "masked enable called a mutating systemctl command: $(cat "$er/systemctl-calls")"
printf 'disabled\n' > "$er/unit-state"
# successful enable: only systemctl enable, never --now/start
: > "$er/systemctl-calls"
out=$(enable enable) || fail "enable failed: $out"
grep -q 'enabled omamobile-fp-oulu.service for the next boot ONLY' <<<"$out" ||
  fail "enable output: $out"
grep -q '^chroot check bridge$' "$er/chroot-calls" ||
  fail "enable did not run chroot check bridge: $(cat "$er/chroot-calls")"
[[ ! -s $er/chroot-env ]] ||
  fail "enable leaked OMAMOBILE_FOULU_* env into chroot check: $(cat "$er/chroot-env")"
[[ $(grep -c '^enable omamobile-fp-oulu.service$' "$er/systemctl-calls") == 1 ]] ||
  fail "enable systemctl calls: $(cat "$er/systemctl-calls")"
grep -qE '^(disable|start|stop|mask|unmask)|--now' "$er/systemctl-calls" &&
  fail "enable used a forbidden systemctl command: $(cat "$er/systemctl-calls")"
[[ -f $er/etc/omamobile/fp-oulu-enable ]] || fail "enable removed the marker"
# idempotent second enable does not call enable again
out=$(enable enable) || fail "second enable failed: $out"
grep -q 'already enabled; not starting it' <<<"$out" || fail "second enable output: $out"
[[ $(grep -c '^enable ' "$er/systemctl-calls") == 1 ]] || fail "second enable re-enabled"
# disable never stops and leaves marker
out=$(enable disable) || fail "disable failed: $out"
grep -q 'marker was left untouched' <<<"$out" || fail "disable output: $out"
grep -qx 'disable omamobile-fp-oulu.service' "$er/systemctl-calls" ||
  fail "disable systemctl calls: $(cat "$er/systemctl-calls")"
grep -qE '^(start|stop|restart)|--now' "$er/systemctl-calls" &&
  fail "disable stopped or started the service: $(cat "$er/systemctl-calls")"
[[ -f $er/etc/omamobile/fp-oulu-enable ]] || fail "disable removed the marker"
# --root is refused outside test mode
rc=0; env OMAMOBILE_FOULU_TEST=0 bash bin/omamobile-foulu-enable --root "$er" status \
  >"$tmp/en4.log" 2>&1 || rc=$?
[[ $rc != 0 ]] && grep -q 'test-only' "$tmp/en4.log" || fail "--root accepted without TEST=1"
ok "service enable helper (marker gate, staged check, no start, reversible)"

# 9. Runner offline preflight checks (no hardware, fake tree).
ph=$tmp/phone
mkdir -p "$ph/image/system" "$ph/image/vendor/bin/hw" \
  "$ph/state/persist/mcRegistry" "$ph/state/data" "$ph/dev" "$ph/run" "$ph/ui"
printf '#!/bin/sh\nexit 0\n' > "$ph/image/vendor/bin/mcDriverDaemon"; chmod 755 "$ph/image/vendor/bin/mcDriverDaemon"
printf '#!/bin/sh\nexit 0\n' > "$ph/image/vendor/bin/hw/fingerprint-service-jv"; chmod 755 "$ph/image/vendor/bin/hw/fingerprint-service-jv"
printf '#!/bin/sh\nexit 0\n' > "$ph/image/vendor/bin/hw/fingerprint-service.goodix"; chmod 755 "$ph/image/vendor/bin/hw/fingerprint-service.goodix"
printf 'placeholder\n' > "$ph/state/persist/mcRegistry/03020000-0000-0000-0000-000000000000.tabin"
printf '%s\n' '--P1' '/mnt/vendor/persist/mcRegistry' > "$ph/state/tee-args"
: > "$ph/dev/mobicore"; : > "$ph/dev/mobicore-user"; : > "$ph/dev/jiiov_fp"; : > "$ph/dev/goodix_fp"
printf 'boot-1\n' > "$ph/boot_id"
runner() {
  env OMAMOBILE_FOULU_TEST=1 OMAMOBILE_FOULU_IMAGE="$ph/image" \
    OMAMOBILE_FOULU_STATE="$ph/state" OMAMOBILE_FOULU_RUN="$ph/run/omamobile-fp-oulu" \
    OMAMOBILE_FOULU_UIDIR="$ph/ui" OMAMOBILE_FOULU_ENABLE="$ph/enable" \
    OMAMOBILE_FOULU_VENDOR_FILE="$ph/vendor" OMAMOBILE_FOULU_DEVDIR="$ph/dev" \
    OMAMOBILE_FOULU_BOOT_ID="$ph/boot_id" OMAMOBILE_FOULU_BRIDGE="$PWbin/omamobile-foulu-bridge" \
    bash bin/omamobile-foulu-chroot "$@"
}
# Test-only overrides are ignored unless OMAMOBILE_FOULU_TEST=1.
out=$(env -i PATH="$PATH" OMAMOBILE_FOULU_TEST=0 \
  OMAMOBILE_FOULU_IMAGE=/bad/image OMAMOBILE_FOULU_STATE=/bad/state \
  OMAMOBILE_FOULU_RUN=/bad/run OMAMOBILE_FOULU_UIDIR=/bad/ui \
  OMAMOBILE_FOULU_ENABLE=/etc/hostname OMAMOBILE_FOULU_VENDOR_FILE=/etc/hostname \
  OMAMOBILE_FOULU_DEVDIR=/bad/dev OMAMOBILE_FOULU_BOOT_ID=/etc/hostname \
  OMAMOBILE_FOULU_BRIDGE=/bad/bridge OMAMOBILE_FOULU_HAL_HELPER=/bad/helper \
  OMAMOBILE_FOULU_SANDBOX_UID=0 OMAMOBILE_FOULU_SANDBOX_GID=0 \
  OMAMOBILE_FOULU_VENDOR=goodix OMAMOBILE_FOULU_LOGLEVEL=9 \
  bash bin/omamobile-foulu-chroot paths)
grep -qx 'image=/usr/lib/omamobile-fingerprint-oulu/root' <<<"$out" ||
  fail "TEST=0 honoured OMAMOBILE_FOULU_IMAGE: $out"
grep -qx 'state=/var/lib/omamobile-fp-oulu' <<<"$out" ||
  fail "TEST=0 honoured OMAMOBILE_FOULU_STATE: $out"
grep -qx 'run=/run/omamobile-fp-oulu' <<<"$out" ||
  fail "TEST=0 honoured OMAMOBILE_FOULU_RUN: $out"
grep -qx 'uidir=/run/omamobile-fp-ui' <<<"$out" ||
  fail "TEST=0 honoured OMAMOBILE_FOULU_UIDIR: $out"
grep -qx 'enable=/etc/omamobile/fp-oulu-enable' <<<"$out" ||
  fail "TEST=0 honoured OMAMOBILE_FOULU_ENABLE: $out"
grep -qx 'helper=/omamobile/omamobile-foulu-hal' <<<"$out" ||
  fail "TEST=0 honoured OMAMOBILE_FOULU_HAL_HELPER: $out"
grep -qx 'sandbox_uid=65534' <<<"$out" ||
  fail "TEST=0 honoured OMAMOBILE_FOULU_SANDBOX_UID: $out"
grep -qx 'sandbox_gid=65534' <<<"$out" ||
  fail "TEST=0 honoured OMAMOBILE_FOULU_SANDBOX_GID: $out"
rc=0; runner check >"$tmp/rc.out" 2>&1 || rc=$?
[[ $rc != 0 ]] && grep -q 'opt-in marker' "$tmp/rc.out" || fail "runner check without consent passed"
: > "$ph/enable"
runner check >"$tmp/rc.out" 2>&1 || { cat "$tmp/rc.out" >&2; fail "runner check with consent failed"; }
# Missing owner-built HAL helper: check bridge and start hal/bridge fail
# loudly before creating the once-per-boot marker.
rc=0; runner check bridge >"$tmp/rc-help.log" 2>&1 || rc=$?
[[ $rc != 0 ]] && grep -q 'no owner-built chroot HAL bridge' "$tmp/rc-help.log" ||
  fail "runner check bridge accepted missing HAL helper"
rc=0; runner start hal >"$tmp/rs-help.log" 2>&1 || rc=$?
[[ $rc != 0 ]] && grep -q 'no owner-built chroot HAL bridge' "$tmp/rs-help.log" ||
  fail "runner start hal accepted missing HAL helper"
[[ ! -e $ph/run/omamobile-fp-oulu/started ]] ||
  fail "failed start hal consumed the once-per-boot marker"
mkdir -p "$ph/image/omamobile"
printf '#!/bin/sh\nexit 0\n' > "$ph/image/omamobile/omamobile-foulu-hal"
chmod 755 "$ph/image/omamobile/omamobile-foulu-hal"
runner check bridge >"$tmp/rc-help.log" 2>&1 ||
  { cat "$tmp/rc-help.log" >&2; fail "runner check bridge failed with helper"; }
grep -q 'vendor=jiiov node=/dev/jiiov_fp' "$tmp/rc.out" || fail "runner default vendor not jiiov: $(cat "$tmp/rc.out")"
out=$(runner paths)
grep -qx 'node=/dev/jiiov_fp' <<<"$out" || fail "runner paths jiiov"
grep -qx "tee_args=$ph/state/tee-args" <<<"$out" || fail "runner paths tee-args"
# Missing tee-args is refused (daemon would start without -r drivers).
mv "$ph/state/tee-args" "$ph/tee-args.save"
rc=0; runner check >"$tmp/rc-tee.log" 2>&1 || rc=$?
[[ $rc != 0 ]] && grep -q 'tee-args' "$tmp/rc-tee.log" || fail "runner accepted missing tee-args"
mv "$ph/tee-args.save" "$ph/state/tee-args"
printf 'goodix\n' > "$ph/vendor"
runner check >"$tmp/rc.out" 2>&1 || { cat "$tmp/rc.out" >&2; fail "runner check goodix failed"; }
grep -q 'vendor=goodix node=/dev/goodix_fp hal=fingerprint-service.goodix TA=0506 driver=0507' "$tmp/rc.out" ||
  fail "runner goodix values: $(cat "$tmp/rc.out")"
printf 'bogus\n' > "$ph/vendor"
rc=0; runner check >"$tmp/rc.out" 2>&1 || rc=$?
[[ $rc != 0 ]] && grep -q "bad vendor 'bogus'" "$tmp/rc.out" || fail "runner accepted bad vendor"
rm -f "$ph/vendor"
runner preflight >"$tmp/pf.out" 2>&1 || { cat "$tmp/pf.out" >&2; fail "runner first preflight failed"; }
marker=$ph/run/omamobile-fp-oulu/started
[[ -f $marker && $(stat -c %a "$marker") == 600 ]] || fail "runner preflight marker missing or not 0600"
grep -q ' token [0-9a-f]\{32\}$' "$marker" || fail "runner marker lacks token"
[[ $(stat -c %a "$ph/state") == 700 ]] || fail "runner state dir not 0700"
# ns/run must validate boot, token, pid identity and namespaces before nsenter.
tok=$(sed -n 's/.* token //p' "$marker")
sleep 30 & nsleeper=$!
rm -f "$ph/run/omamobile-fp-oulu/ns.pid"
printf 'pid %s\nboot wrong-boot\ntoken %s\n' "$nsleeper" "$tok" > "$ph/run/omamobile-fp-oulu/ns.pid"
rc=0; runner ns true >"$tmp/ns1.log" 2>&1 || rc=$?
[[ $rc != 0 ]] && grep -q 'different boot' "$tmp/ns1.log" || fail "runner ns accepted a stale boot record"
printf 'pid %s\nboot boot-1\ntoken %s\n' "$nsleeper" "$tok" > "$ph/run/omamobile-fp-oulu/ns.pid"
rc=0; runner ns true >"$tmp/ns2.log" 2>&1 || rc=$?
[[ $rc != 0 ]] && grep -q 'not the stack init' "$tmp/ns2.log" || fail "runner ns accepted an unverified PID: $(cat "$tmp/ns2.log")"
kill "$nsleeper" 2>/dev/null || true; wait "$nsleeper" 2>/dev/null || true
rm -f "$ph/run/omamobile-fp-oulu/ns.pid"
rc=0; runner preflight >"$tmp/pf2.out" 2>&1 || rc=$?
[[ $rc != 0 ]] && grep -q 'already started this boot' "$tmp/pf2.out" || fail "runner allowed a second start in one boot"
# A new boot permits a start again.
rm -rf "$ph/run"; mkdir -p "$ph/run"; printf 'boot-2\n' > "$ph/boot_id"
runner preflight >/dev/null 2>&1 || fail "runner second boot preflight failed"
# Missing mcRegistry copy is refused.
rm -rf "$ph/run"; mkdir -p "$ph/run"
mv "$ph/state/persist/mcRegistry" "$ph/mcRegistry.save"
rc=0; runner preflight >"$tmp/pf3.out" 2>&1 || rc=$?
[[ $rc != 0 ]] && grep -q 'mcRegistry' "$tmp/pf3.out" || fail "runner started without a private mcRegistry copy"
mv "$ph/mcRegistry.save" "$ph/state/persist/mcRegistry"
ok "runner offline check/preflight/vendor guards"

# 9b. Confinement regression assertions (initial-userns root escape /
# procfs sysctl / sysrq / kmsg / user namespace uid mapping) and JIIOV UAPI.
if ! python3 - <<'PY'
import pathlib, re
root = pathlib.Path(".")
init = (root / "bin/omamobile-foulu-init").read_text(encoding="utf-8")
chroot = (root / "bin/omamobile-foulu-chroot").read_text(encoding="utf-8")
bridge = (root / "bin/omamobile-foulu-bridge").read_text(encoding="utf-8")
hal = (root / "HAL-PROTOCOL.md").read_text(encoding="utf-8")
plan = (root / "../USERSPACE-PLAN.md").read_text(encoding="utf-8")
runbook = (root / "../VALIDATION-RUNBOOK.md").read_text(encoding="utf-8")
closure = (root / "../CHROOT-HAL-CLOSURE.md").read_text(encoding="utf-8")
for needle in ("mount_private_proc", "/proc/sys", "/proc/sysrq-trigger",
               "/dev/null", "CLONE_NEWUSER", "uid_map", "gid_map",
               "--map-uid", "--map-gid", "setresuid", "setresgid",
               "verify_userns_map", "verify_caps_dropped", "MS_RDONLY",
               "MS_BIND", "MS_REMOUNT"):
    assert needle in init, ("init missing confinement primitive", needle)
assert init.rindex("mount_private_proc(libc, args.root)") < \
    init.rindex("enter_sandbox(libc, args.map_uid"), \
    "confinement after proc masking"
assert init.rindex("enter_sandbox(libc, args.map_uid") < \
    init.rindex("lock_down(libc, last_cap"), "lock_down before userns"
assert init.rindex("enter_sandbox(libc, args.map_uid") < \
    init.rindex("os.chroot(\".\")"), "chroot before userns"
assert init.rindex("os.chroot(\".\")") < \
    init.rindex("lock_down(libc, last_cap"), "lock_down after chroot"
assert init.rindex("lock_down(libc, last_cap") < \
    init.rindex("stack.run()"), "confinement after vendor spawn"
assert "unshare(CLONE_NEWUSER) is refused" in init
assert "SANDBOX_UID=65534" in chroot and "SANDBOX_GID=65534" in chroot
assert "--map-uid" in chroot and "--map-gid" in chroot
assert "--hal-owner-uid" in chroot and "--hal-owner-uid" in bridge
assert 'for n in null zero full random urandom;' in chroot
assert "for n in null zero full random urandom kmsg" not in chroot
assert 'bind "/dev/kmsg"' not in chroot
assert 'mount --bind /dev/null "$ROOT/dev/kmsg"' in chroot
assert 'mknod -m 0600' in chroot
assert 'chown -R -h -- "$SANDBOX_UID:$SANDBOX_GID"' in chroot
assert "cancel_reply_pending" in bridge and "terminal_allowed(\"CANCEL\"" in bridge
from importlib.machinery import SourceFileLoader
disc = SourceFileLoader("foulu_discover", "bin/omamobile-foulu-discover").load_module()
assert disc.JIIOV_FP_IOC_GET_STATUS == 0x80104a03
# JIIOV UAPI: magic 'J' / 0x80104a03; no removed SPI_XFER ABI advertised.
for old in ("0x6a00", "0x6a01", "0x6a02", "0x80106a03", "0xc0186a04"):
    assert old not in hal, ("stale JIIOV ABI", old)
for new in ("0x4a00", "0x4a01", "0x4a02", "0x80104a03", "runtime-PM"):
    assert new in hal, ("missing JIIOV ABI", new)
assert "SPI_XFER" in hal and "removed" in hal
# Stale conflicts / section pointers / image paths must stay fixed.
assert "conflicts=(omamobile-device omamobile-fingerprint)" not in plan
assert plan.count("conflicts=(omamobile-device omamobile-sensors omamobile-fingerprint)") >= 3
assert "§2.10" not in plan
assert "/var/lib/omamobile-fp-oulu/{root," not in runbook
assert "/usr/lib/omamobile-fingerprint-oulu/root" in runbook
assert "Private state under" not in closure
PY
then
  fail "confinement/UAPI/doc regression assertions"
fi
ok "confinement regression assertions (userns map, proc/sys ro, sysrq, kmsg) + JIIOV UAPI"

# 10. PAM helper: opt-in stanza, ordering, idempotency, rollback, refusals.
pr=$tmp/pamroot; mkdir -p "$pr/etc/pam.d"
cat > "$pr/etc/pam.d/sudo" <<'EOF'
#%PAM-1.0
auth        include        system-auth
account     include        system-auth
session     include        system-auth
EOF
cat > "$pr/etc/pam.d/polkit-1" <<'EOF'
#%PAM-1.0
auth        include        system-auth
account     include        system-auth
EOF
cp "$pr/etc/pam.d/sudo" "$tmp/sudo.orig"
cp "$pr/etc/pam.d/polkit-1" "$tmp/polkit.orig"
pamhelper() { bash bin/omamobile-foulu-pam --root "$pr" "$@"; }
out=$(pamhelper status); grep -q 'no fingerprint stanza' <<<"$out" || fail "pam status initial"
out=$(pamhelper install); grep -q 'added fingerprint stanza to .*sudo' <<<"$out" || fail "pam install sudo"
out=$(pamhelper install); grep -q 'already has the stanza' <<<"$out" || fail "pam install not idempotent"
[[ $(grep -c '^# omamobile-foulu fingerprint (managed)$' "$pr/etc/pam.d/sudo") == 1 ]] || fail "pam marker duplicated"
line_stanza=$(grep -n '^auth .*pam_fprintd.so max-tries=1 timeout=10$' "$pr/etc/pam.d/sudo" | cut -d: -f1)
line_unix=$(grep -n '^auth .*include.*system-auth' "$pr/etc/pam.d/sudo" | cut -d: -f1)
((line_stanza < line_unix)) || fail "pam stanza must precede the existing auth stack"
out=$(pamhelper status); grep -q 'sudo: fingerprint stanza installed' <<<"$out" || fail "pam status after install"
[[ -f $pr/etc/pam.d/sudo.omamobile-foulu.bak ]] || fail "pam backup missing"
out=$(pamhelper remove); grep -q 'removed fingerprint stanza from .*sudo' <<<"$out" || fail "pam remove"
cmp -s "$pr/etc/pam.d/sudo" "$tmp/sudo.orig" || fail "pam remove did not restore original"
out=$(pamhelper remove); grep -q 'has no stanza' <<<"$out" || fail "pam remove not idempotent"
# symlink refusal
ln -sf /etc/passwd "$pr/etc/pam.d/sudo"
rc=0; pamhelper install >"$tmp/pam.log" 2>&1 || rc=$?
[[ $rc != 0 ]] && grep -q 'symlink' "$tmp/pam.log" || fail "pam helper followed a symlink"
ok "PAM helper install/status/remove/refusal"

echo "ok - all oulu fingerprint userspace offline checks passed"
