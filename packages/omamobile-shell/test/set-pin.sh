#!/bin/bash
# SPDX-License-Identifier: MIT
# omamobile-set-pin with a password, --check and the exit codes, against a
# stand-in passwd (never the real one). test/all has the PIN's own cases.
set -euo pipefail
cd "$(dirname "$0")/.."
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
fail() { echo "not ok - $1" >&2; exit 1; }
export HOME=$t/home; mkdir -p "$HOME" "$t/bin"
toggles=$HOME/.local/state/omarchy/toggles; record=$HOME/.config/omamobile/credential
sed "s|^passwd=/usr/bin/passwd$|passwd=$t/passwd|" bin/omamobile-set-pin >"$t/set-pin"
grep -q "^passwd=$t/passwd$" "$t/set-pin" || fail "the test swaps in the fake passwd"
# like the real one: a wrong current one ends it before it asks for the new one
cat >"$t/passwd" <<'STUB'
#!/bin/bash
d=${0%/*}; : >"$d/asked"
if [[ ! -e $d/none ]]; then
  IFS= read -rsp "Current password: " a; echo; echo current >>"$d/asked"
  [[ $a == "$(cat "$d/secret")" ]] || { echo "passwd: Authentication token manipulation error"; exit 10; }
fi
IFS= read -rsp "New password: " b || exit 1; echo; echo new >>"$d/asked"
[[ ! -e $d/refuse ]] || { echo "BAD PASSWORD: no"; exit 10; }
IFS= read -rsp "Retype new password: " c; echo; [[ $b == "$c" ]] || exit 10
printf '%s' "$b" >"$d/secret"; echo "passwd: password updated successfully"
STUB
chmod +x "$t/passwd"
sp() { rc=0; out=$(timeout 20 bash "$t/set-pin" "$@" 2>&1) || rc=$?; }
change() { sp --change ${4:+"$4"} < <(printf '%s\n%s\n%s\n' "$1" "$2" "$3"); }
secret() { [[ $(cat "$t/secret") == "$1" ]]; }

printf 7391 >"$t/secret"
change 7391 'Gate-27x' 'Gate-27x' password
(( rc == 0 )) && secret 'Gate-27x' || fail "a password is set (rc $rc): $out"
[[ $(cat "$record") == password && -e $toggles/credential-password && -e $toggles/lock-keypad ]] || fail "the choice is saved for a password"
[[ $out != *Gate* ]] || fail "the password is never printed: $out"
change 'Gate-27x' 4321 4321 pin
(( rc == 0 )) && secret 4321 && [[ $(cat "$record") == pin && ! -e $toggles/credential-password ]] || fail "and back to a PIN (rc $rc): $out"
echo "ok - a password and a PIN are set, and the choice follows"

: >"$t/asked"
for bad in abc12 '' 'καλημέρα' 'pässword' $'tab\there' '12345'; do
  change 4321 "$bad" "$bad" password; (( rc == 1 )) || fail "password '$bad' is refused (rc $rc)"
done
change 4321 'abcdef' 'abcdeg' password; (( rc == 1 )) && [[ $out == *"do not match"* ]] || fail "passwords that differ are refused: $out"
change 4321 'καλημέρα' 'καλημέρα' password; [[ $out == *"letters A to Z"* ]] || fail "the reason for letters that can't be typed: $out"
change 4321 abcdef abcdef pin; (( rc == 1 )) || fail "letters are no PIN"
change 4321 abcdef abcdef; (( rc == 1 )) || fail "without a type it is a PIN"
change 4321 abcdef abcdef letters; (( rc == 2 )) || fail "an unknown type is refused (rc $rc)"
long=$(printf 'a%.0s' {1..512}); change 4321 "$long" "$long" password; (( rc == 1 )) && [[ $out == *"at most 511"* ]] || fail "512 characters are too long: $out"
[[ ! -s $t/asked ]] && secret 4321 && [[ $(cat "$record") == pin ]] || fail "what is refused here never reaches passwd"
for good in 'abcdef' 'with a space' ' ~!"#$%&`\*' "$(printf 'a%.0s' {1..511})"; do
  change "$(cat "$t/secret")" "$good" "$good" password; (( rc == 0 )) && secret "$good" || fail "password '$good' is taken (rc $rc): $out"
done
echo "ok - at least 6 characters the lock screen's keyboard has, at most 511"

change abcdef 7391 7391 pin; (( rc == 76 )) || fail "a wrong current one is status 76 (rc $rc)"
[[ $(cat "$record") == password && $out == *"manipulation error"* ]] || fail "then the choice stays, and passwd's words are shown: $out"
touch "$t/refuse"; change "$(cat "$t/secret")" 7391 7391 pin; rm "$t/refuse"
(( rc == 77 )) && [[ $(cat "$record") == password && $out == *"BAD PASSWORD"* ]] || fail "a refused new one is status 77 (rc $rc): $out"
printf 7391 >"$t/secret"; change 7391 4321 4321
(( rc == 0 )) && secret 4321 && [[ $(cat "$record") == password ]] || fail "without a type nothing is recorded (rc $rc)"
rm "$record"; mkdir "$record.new"; change 4321 7391 7391 pin; rmdir "$record.new"
(( rc == 78 )) && secret 7391 && [[ $out == *"was changed"* ]] || fail "changed, but the choice can't be saved: status 78 (rc $rc): $out"
cp "$t/passwd" "$t/passwd.good"; echo password >"$record"
sed -i 's/^IFS= read -rsp "Retype.*/&\nprintf 4321 >"$d\/secret"; kill -9 $$/' "$t/passwd"; change 7391 4321 4321 pin
(( rc == 75 )) && [[ $(cat "$record") == password && $out == *"may or may not"* ]] || fail "a passwd killed after the retype is unknown, status 75 (rc $rc): $out"
sed 's/^IFS= read -rsp "Retype.*/&\nsleep 5; exit 1/' "$t/passwd.good" >"$t/passwd"; OMAMOBILE_PIN_WAIT=1 OMAMOBILE_PIN_DONE_WAIT=1 change 4321 7391 7391 pin
(( rc == 75 )) && [[ $(cat "$record") == password ]] || fail "unknown with a type: the choice is not recorded (rc $rc): $out"
cp "$t/passwd.good" "$t/passwd"
# the caller is killed while passwd works: it finishes, and the choice is still saved
sed 's/^IFS= read -rsp "Retype.*/&\n: >"$d\/working"; while [[ ! -e $d\/gone ]]; do sleep 0.1; done/' "$t/passwd.good" >"$t/passwd"; secret 4321 || printf 4321 >"$t/secret"; echo pin >"$record"; rm -f "$t/working" "$t/gone"
printf '%s\n' 4321 'Gate-27x' 'Gate-27x' >"$t/in"
bash -c 'err=$(bash "$1/set-pin" --change password 2>&1 >/dev/null <"$1/in")' _ "$t" 2>/dev/null & caller=$!
for _ in $(seq 100); do [[ -e $t/working ]] && break; sleep 0.1; done
kill -9 "$caller" && secret 4321 || fail "the caller is killed before passwd is done"
wait "$caller" 2>/dev/null || true; touch "$t/gone"
for _ in $(seq 100); do [[ $(cat "$record") == password && -e $toggles/credential-password ]] && break; sleep 0.1; done
secret 'Gate-27x' && [[ $(cat "$record") == password && -e $toggles/credential-password ]] || fail "the caller is gone: the change is finished and its choice saved ($(cat "$record"))"
cp "$t/passwd.good" "$t/passwd"
echo "ok - each way it can fail has its own status"

# System > PIN, password chosen: the same rules, a retry after a refusal
printf '#!/bin/bash\ncase $1 in choose) printf "%%s\\n" "$@" | grep "^Password" ;; confirm) echo >>"%s/confirm" ;; esac\n' "$t" >"$t/bin/gum"; chmod +x "$t/bin/gum"
printf 7391 >"$t/secret"; echo pin >"$record"; rm -f "$toggles/credential-password" "$toggles/lock-on-start"
inner() { rc=0; out=$(PATH="$t/bin:$PATH" timeout 20 bash "$t/set-pin" --inner 2>&1) || rc=$?; }
inner < <(printf '%s\n' 7391 abc abc 7391 'Gate-27x' 'Gate-27x')
(( rc == 0 )) && secret 'Gate-27x' && [[ $(wc -l <"$t/confirm") == 1 && $(cat "$record") == password && -e $toggles/credential-password && -e $toggles/lock-on-start ]] || fail "--inner sets a password after one that was too short (rc $rc): $out"
[[ $out == *"at least 6"* && $out == *"Password set."* && $out != *Gate* ]] || fail "--inner says why, and never the password: $out"
echo "ok - System > PIN sets a password by the same rules"

check() { sp --check < <(printf '%s\n' "$1"); }
printf 7391 >"$t/secret"
start=$SECONDS
check 7391; (( rc == 0 )) && [[ $(cat "$t/asked") == current ]] && secret 7391 || fail "--check says yes and sends no new one (rc $rc): $out"
(( SECONDS - start < 5 )) || fail "--check ends passwd at once"
check 7392; (( rc == 76 )) && secret 7391 || fail "--check says no with status 76 (rc $rc)"
check ''; (( rc == 76 )) || fail "--check: nothing typed is wrong (rc $rc)"
touch "$t/none"; check 7391; rm "$t/none"; (( rc == 1 )) && [[ $out == *"No PIN"* ]] || fail "--check on a phone without one (rc $rc): $out"
printf '#!/bin/bash\nread -rsp "Current password: " a; exit 0\n' >"$t/passwd"
check 7391; (( rc == 76 )) || fail "--check is only yes when passwd asks for the new one (rc $rc)"
echo "ok - --check tells right from wrong and changes nothing"
