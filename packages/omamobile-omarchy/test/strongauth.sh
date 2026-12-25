#!/bin/bash
# SPDX-License-Identifier: MIT
# The lock's strong-auth marker: lib/strong-auth-check's rules on scratch
# markers, lib/strongauth's helpers, and, run as root (a throwaway
# container), the service end to end: a real PAM check for a throwaway
# user, the marker root's and unwritable by the user, the lockout reset
# only after a verified PIN and only when latched. Never on a host.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
fail() { printf 'not ok - %s\n' "$1" >&2; exit 1; }
pass() { printf 'ok - %s\n' "$1"; }
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
check=$PWD/lib/strong-auth-check
me=$(id -u)
myname=$(id -un)

# --- strong-auth-check ---
mkdir -m 755 "$t/run"
boot=0b1e5b2c-1111-4222-8333-444455556666
echo "$boot" >"$t/boot_id"
up() { echo "$1 123.45" >"$t/uptime"; }
mark() { printf '%s\n' "$1" >"$t/run/strong-auth"; chmod 644 "$t/run/strong-auth"; }
# the bridge's state file; "" for none
mkdir -m 755 "$t/ui"
state() { if [[ -n $1 ]]; then printf '%s\n' "$1" >"$t/ui/state.json"; chmod 644 "$t/ui/state.json"; else rm -f "$t/ui/state.json"; fi; }
latch() { if [[ -n $1 ]]; then printf '%s\n' "$1" >"$t/ui/last-lockout"; chmod 644 "$t/ui/last-lockout"; else rm -f "$t/ui/last-lockout"; fi; }
verdict() { PAM_USER=${user-$myname} "$check" --test "$t/run/strong-auth" "$t/boot_id" "$t/uptime" "${1:-$me}" "$t/ui/state.json" \
  && echo valid || echo invalid; }
state ""
up 5000.50
mark "$boot 4000.10 $me";            [[ $(verdict) == valid ]] || fail "check: a fresh marker from this boot"
mark "$boot 4000.10 $me";            [[ $(verdict 0) == invalid || $me == 0 ]] || fail "check: a marker not root's"
mark "aaaaaaaa-1111-4222-8333-444455556666 4000 $me"; [[ $(verdict) == invalid ]] || fail "check: another boot's marker"
mark "$boot 6000 $me";               [[ $(verdict) == invalid ]] || fail "check: a marker from the future (negative age)"
mark "garbage";                  [[ $(verdict) == invalid ]] || fail "check: garbage"
mark "$boot 4000 $me extra";     [[ $(verdict) == invalid ]] || fail "check: a fourth field"
mark "$boot 4000";               [[ $(verdict) == invalid ]] || fail "check: no uid"
mark "$boot -1 $me";                 [[ $(verdict) == invalid ]] || fail "check: a negative time"
mark "";                         [[ $(verdict) == invalid ]] || fail "check: an empty marker"
up $((72 * 3600 + 101)).0; mark "$boot 100.0 $me"; [[ $(verdict) == invalid ]] || fail "check: 72 h old"
up $((72 * 3600 + 99)).0;  mark "$boot 100.0 $me"; [[ $(verdict) == valid ]] || fail "check: just under 72 h"
up 0900.5; mark "$boot 0800.5 $me";  [[ $(verdict) == valid ]] || fail "check: leading zeros are decimal"
up 5000; mark "$boot 4000 $me"; chmod 664 "$t/run/strong-auth"; [[ $(verdict) == invalid ]] || fail "check: a group-writable marker"
mark "$boot 4000 $me"; chmod 777 "$t/run"; [[ $(verdict) == invalid ]] || fail "check: a world-writable directory"
chmod 755 "$t/run"
mv "$t/run/strong-auth" "$t/real"; ln -s "$t/real" "$t/run/strong-auth"; [[ $(verdict) == invalid ]] || fail "check: a link"
rm "$t/run/strong-auth";         [[ $(verdict) == invalid ]] || fail "check: no marker"
echo garbage >"$t/uptime"; mark "$boot 4000 $me"; [[ $(verdict) == invalid ]] || fail "check: unreadable uptime"
# whose PIN it was
up 5000; mark "$boot 4000 $((me + 1))"; [[ $(verdict) == invalid ]] || fail "check: another uid's marker"
mark "$boot 4000 $me"; [[ $(user= verdict) == invalid ]] || fail "check: no PAM_USER"
[[ $(user=no-such-user-here verdict) == invalid ]] || fail "check: an unknown PAM_USER"
# a lockout since the PIN (the bridge's last_lockout_uptime, never reset)
state '{"op":"idle","lockout_until":0,"last_lockout_uptime":0}'; [[ $(verdict) == valid ]] || fail "check: no lockout this boot"
state '{"op":"idle","lockout_until":0,"last_lockout_uptime":3999}'; [[ $(verdict) == valid ]] || fail "check: a lockout before the PIN"
state '{"op":"idle","lockout_until":0,"last_lockout_uptime":4000}'; [[ $(verdict) == invalid ]] || fail "check: a lockout in the PIN's second"
state '{"op":"idle","lockout_until":0,"last_lockout_uptime":4500}'; [[ $(verdict) == invalid ]] || fail "check: a lockout after the PIN, cleared since"
state '{"op":"idle","lockout_until":0}'; [[ $(verdict) == invalid ]] || fail "check: a bridge without last_lockout_uptime"
state 'garbage'; [[ $(verdict) == invalid ]] || fail "check: a state file that doesn't parse"
state '{"last_lockout_uptime":0}'; chmod 666 "$t/ui/state.json"; [[ $(verdict) == invalid ]] || fail "check: a state file anyone can write"
state ""; [[ $(verdict) == valid ]] || fail "check: no state file, no latch, no lockout"
# the bridge restarted after a lockout: its state file says 0 again, the
# last-lockout file beside it keeps the lockout
state '{"op":"idle","lockout_until":0,"last_lockout_uptime":0}'; latch 4500
[[ $(verdict) == invalid ]] || fail "check: a lockout from before a bridge restart still voids the marker"
state ""; [[ $(verdict) == invalid ]] || fail "check: the latch counts without a state file"
latch 3000; [[ $(verdict) == valid ]] || fail "check: a latched lockout before the PIN"
latch garbage; [[ $(verdict) == invalid ]] || fail "check: a latch that doesn't parse"
latch 3000; chmod 666 "$t/ui/last-lockout"; [[ $(verdict) == invalid ]] || fail "check: a latch anyone can write"
latch 3000; chmod 777 "$t/ui"; [[ $(verdict) == invalid ]] || fail "check: a state directory anyone can write"
chmod 755 "$t/ui"; latch ""
mv "$t/ui" "$t/ui-real"; ln -s "$t/ui-real" "$t/ui"; [[ $(verdict) == invalid ]] || fail "check: a linked state directory"
rm "$t/ui"; [[ $(verdict) == valid ]] || fail "check: no state directory (no bridge this boot), no lockout"
mv "$t/ui-real" "$t/ui"
out=$(BASH_ENV=$t/evil PATH=$t/nowhere "$check" 2>&1; echo "rc=$?")
[[ $out == *rc=1 ]] || [[ -e /run/omamobile-lock/strong-auth ]] || fail "check: no marker at the fixed path is invalid ($out)"
grep -q '^#!/usr/bin/bash -p$' "$check" || fail "check: bash -p (no BASH_ENV)"
pass "strong-auth-check: same boot, age 0 to 72 h, this user's PIN, no lockout since, root's files, nothing else"

# --- lib/strongauth's helpers, as this user ---
python3 -I - "$PWD/lib/strongauth" "$t" <<'PY' || fail "strongauth helpers"
import importlib.machinery, importlib.util, json, os, sys
loader = importlib.machinery.SourceFileLoader("strongauth", sys.argv[1])
spec = importlib.util.spec_from_loader("strongauth", loader)
m = importlib.util.module_from_spec(spec); loader.exec_module(m)
t = sys.argv[2]
st = os.path.join(t, "state.json")
def latched(v):
    with open(st, "w") as f: f.write(v)
    return m.lockout_latched(st)
assert not m.lockout_latched(os.path.join(t, "none"))
assert not latched('{"op":"idle"}') and not latched('{"lockout_until":0}') and not latched("garbage")
assert not latched('{"lockout_until":false}') and not latched('{"lockout_until":"1"}') and not latched("[1]")
assert latched('{"lockout_until":-1}') and latched('{"lockout_until":1764950000000}')
d = os.path.join(t, "mk"); os.mkdir(d, 0o755)
assert m.run_dir_ok(d)
m.write_marker(d, 4711)
line = open(os.path.join(d, "strong-auth")).read()
assert line.split()[0] == open("/proc/sys/kernel/random/boot_id").read().strip() and len(line.split()) == 3
assert line.split()[2] == "4711"
assert oct(os.stat(os.path.join(d, "strong-auth")).st_mode & 0o777) == "0o644"
m.drop_marker(d); m.drop_marker(d)
assert not os.path.exists(os.path.join(d, "strong-auth"))
os.chmod(d, 0o777); assert not m.run_dir_ok(d)
os.symlink(d, d + "-link"); assert not m.run_dir_ok(d + "-link")
src = open(sys.argv[1]).read()
assert "SO_PEERCRED" in src and "log(" in src
assert '".strong-auth.%d.new" % os.getpid()' in src
os.makedirs(os.path.join(t, "mu"), 0o755); open(os.path.join(t, "mu", "strong-auth"), "w").write("b 1.0 4711\n")
assert m.marker_uid(os.path.join(t, "mu")) == 4711 and m.marker_uid(os.path.join(t, "none")) is None
assert "finally:\n            del cbuf\n            wipe(buf)" in src, "the PIN buffer is wiped after the check"
b = bytearray(b"VERIFY 2468\n"); m.wipe(b); assert b == bytearray(12)
assert not any("secret" in l and "log(" in l for l in src.splitlines()), "the PIN is never logged"
PY
pass "strongauth: lockout_until read as latched only when non-zero, marker written 0644 and dropped"

if [[ $me != 0 ]]; then
  pass "strongauth end to end # SKIP not root (run in a throwaway container)"
  exit 0
fi

# --- end to end, as root in a container ---
command -v useradd >/dev/null && command -v chpasswd >/dev/null || { pass "strongauth end to end # SKIP no useradd"; exit 0; }
[[ -f /usr/lib/security/pam_unix.so || -f /lib/security/pam_unix.so || -f /usr/lib64/security/pam_unix.so ]] \
  || { pass "strongauth end to end # SKIP no pam_unix"; exit 0; }
id omamobile-sa-test >/dev/null 2>&1 || useradd -M -u 4711 omamobile-sa-test
echo 'omamobile-sa-test:2468' | chpasswd
id omamobile-sa-other >/dev/null 2>&1 || useradd -M -u 4712 omamobile-sa-other
echo 'omamobile-sa-other:9999' | chpasswd
svc=omamobile-sa-test-$$
install -m644 pam/omamobile-lock-strongauth "/etc/pam.d/$svc"
trap 'rm -rf "$t" "/etc/pam.d/$svc"; faillock --user omamobile-sa-test --reset >/dev/null 2>&1 || true; faillock --user omamobile-sa-other --reset >/dev/null 2>&1 || true' EXIT
chmod 755 "$t"
mkdir -p -m 755 "$t/lockrun" "$t/bin"
cat >"$t/bin/fp-ctl" <<SH
#!/bin/bash
echo "\$*" >>"$t/fp-ctl.calls"
SH
printf '#!/bin/bash\nexit 0\n' >"$t/bin/systemctl"
chmod 755 "$t/bin/fp-ctl" "$t/bin/systemctl"
echo '{"op":"idle","lockout_until":0}' >"$t/state.json"
# the bridge's socket: a real one
python3 -I -c 'import socket,sys,os; s=socket.socket(socket.AF_UNIX); s.bind(sys.argv[1])' "$t/bridge.sock"

# One request from UID through a real socket to the service, its answer
ask() {
  PATH=$t/bin:$PATH python3 -I - "$PWD/lib/strongauth" "$t" "$svc" "$1" "$2" <<'PY'
import os, socket, subprocess, sys
tool, t, svc, uid, req = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
path = os.path.join(t, "sa.sock")
if os.path.exists(path): os.unlink(path)
srv = socket.socket(socket.AF_UNIX); srv.bind(path); os.chmod(path, 0o666); srv.listen(1)
pid = os.fork()
if pid == 0:
    os.setgid(uid); os.setuid(uid)
    c = socket.socket(socket.AF_UNIX); c.connect(path)
    if req.startswith("CLOSE "):  # the lock never waits: send and hang up
        c.sendall(req[6:].encode() + b"\n"); c.close(); print("CLOSED", flush=True); os._exit(0)
    c.sendall(req.encode() + b"\n")
    c.settimeout(30); print(c.recv(64).decode().strip() or "EOF", flush=True); os._exit(0)
conn, _ = srv.accept()
subprocess.run([tool, "--run", os.path.join(t, "lockrun"), "--fp-state", os.path.join(t, "state.json"),
                "--fp-sock", os.path.join(t, "bridge.sock"), "--fp-ctl", os.path.join(t, "bin", "fp-ctl"),
                "--pam-service", svc, "--reset-flag", os.path.join(t, "reset-flag")], stdin=conn, stderr=open(os.path.join(t, "service.log"), "a"), timeout=60)
conn.close(); os.waitpid(pid, 0)
PY
}
uid=$(id -u omamobile-sa-test)
m=$t/lockrun/strong-auth
[[ $(ask "$uid" "VERIFY 1357") == FAIL && ! -e $m ]] || fail "service: a wrong PIN is refused, no marker"
[[ $(ask "$uid" "VERIFY ") == FAIL && ! -e $m ]] || fail "service: an empty PIN is refused"
[[ $(ask "$uid" "HELLO") == FAIL && ! -e $m ]] || fail "service: an unknown request is refused"
[[ $(ask "$uid" "VERIFY $(head -c 600 /dev/zero | tr '\0' 1)") == FAIL && ! -e $m ]] || fail "service: an overlong request is refused"
[[ $(ask 999 "VERIFY 2468") == FAIL && ! -e $m ]] || fail "service: a system account is refused"
[[ ! -e $t/fp-ctl.calls ]] || fail "service: no lockout reset without a verified PIN"
faillock --user omamobile-sa-test --reset
[[ $(ask "$uid" "VERIFY 2468") == OK && -f $m ]] || fail "service: the right PIN writes the marker ($(cat "$t/service.log"))"
[[ $(stat -c '%U %a' "$m") == "root 644" ]] || fail "service: the marker is root's, 0644"
PAM_USER=omamobile-sa-test "$check" --test "$m" /proc/sys/kernel/random/boot_id /proc/uptime 0 "$t/none.json" \
  || fail "service: the marker it writes is valid"
[[ ! -e $t/fp-ctl.calls ]] || fail "service: no lockout reset when none is latched"
setpriv --reuid "$uid" --regid "$uid" --clear-groups bash -c "echo forged >'$m'" 2>/dev/null && fail "the user can overwrite the marker"
setpriv --reuid "$uid" --regid "$uid" --clear-groups bash -c "echo x >'$t/lockrun/forged'" 2>/dev/null && fail "the user can write in the marker's directory"
grep -q 2468 "$t/service.log" && fail "service: the PIN is in its log"
# Another account's PIN: refused for this account's peer, and the marker
# another account gets is not valid for this one
other=$(id -u omamobile-sa-other)
[[ $(ask "$other" "VERIFY 2468") == FAIL ]] || fail "service: a PIN is checked for the peer's own account only"
faillock --user omamobile-sa-other --reset
[[ $(ask "$other" "VERIFY 9999") == OK ]] || fail "service: the other account's own PIN"
[[ $(cut -d' ' -f3 "$m") == "$other" ]] || fail "service: the marker records whose PIN it was"
PAM_USER=omamobile-sa-test "$check" --test "$m" /proc/sys/kernel/random/boot_id /proc/uptime 0 "$t/none.json" \
  && fail "another account's PIN makes the marker valid for this one"
PAM_USER=omamobile-sa-other "$check" --test "$m" /proc/sys/kernel/random/boot_id /proc/uptime 0 "$t/none.json" \
  || fail "the other account's marker is valid for it"
echo '{"op":"idle","lockout_until":-1}' >"$t/state.json"
faillock --user omamobile-sa-test --reset
[[ $(ask "$uid" "VERIFY 2468") == OK && ! -e $t/fp-ctl.calls ]] || fail "service: the lockout reset is off without its flag file"
touch "$t/reset-flag"
[[ $(ask "$uid" "VERIFY 1357") == FAIL ]] || fail "service: a wrong PIN with a lockout latched"
[[ ! -e $t/fp-ctl.calls ]] || fail "service: a wrong PIN never resets the lockout"
faillock --user omamobile-sa-test --reset
[[ $(ask "$uid" "VERIFY 2468") == OK ]] || fail "service: the right PIN with a lockout latched"
[[ $(cat "$t/fp-ctl.calls" 2>/dev/null) == "--socket $t/bridge.sock --timeout 10 RESETLOCKOUT" ]] \
  || fail "service: RESETLOCKOUT after a verified PIN when latched ($(cat "$t/fp-ctl.calls" 2>/dev/null))"
rm -f "$t/fp-ctl.calls"
[[ $(ask "$uid" "CLOSE VERIFY 2468") == CLOSED ]] && sleep 1
[[ $(cat "$t/fp-ctl.calls" 2>/dev/null) == *RESETLOCKOUT ]] || fail "service: the reset runs when the lock hung up before the answer"
rm -f "$t/fp-ctl.calls"; rm "$t/bridge.sock"
[[ $(ask "$uid" "VERIFY 2468") == OK && ! -e $t/fp-ctl.calls ]] || fail "service: no reset when the bridge is not running"
[[ $(ask "$other" "DROP") == OK && -e $m ]] || fail "service: another user's DROP leaves the marker"
[[ $(ask "$uid" "DROP") == OK && ! -e $m ]] || fail "service: DROP takes the marker away"
for i in $(seq 1 10); do ask "$uid" "VERIFY 0000" >/dev/null; done
[[ $(ask "$uid" "VERIFY 2468") == FAIL && ! -e $m ]] || fail "service: faillock holds the right PIN after 10 wrong ones"
pass "strongauth end to end: PAM checked, root's marker, user can't forge it, reset only after a verified PIN and only when latched, faillock"
