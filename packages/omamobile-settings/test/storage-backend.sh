#!/bin/bash
# SPDX-License-Identifier: MIT
# backends/storage.sh with the real du on a scratch home and root, and stub df and journalctl.
set -euo pipefail
src=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d); trap 'rm -rf -- "$tmp"' EXIT
tmp=$(cd -P -- "$tmp" && pwd -P)
H="$tmp/ho me" R=$tmp/root
mkdir -p "$tmp/bin" "$tmp/slow" "$tmp/slowflat" "$tmp/says" "$tmp/outside" "$tmp/empty/home" "$tmp/empty/root"
fill() { mkdir -p -- "$(dirname -- "$1")"; head -c "$2" /dev/urandom > "$1"; }
fill "$H/Videos/a" 900000; fill "$H/we\"ird\\<b>/a" 800000; fill "$H/nl"$'\n'"tab"$'\t'"x/a" 700000; fill "$H/bad"$'\xff'"name/a" 600000
for i in 1 2 3 4; do fill "$H/d$i/a" 500000; done
fill "$H/small1/a" 40000; fill "$H/small2/a" 40000; fill "$H/loose file" 300000
fill "$H/.cache/a" 400000; fill "$H/.local/share/flatpak/a" 1000000
fill "$R/var/cache/pacman/pkg/a" 250000; fill "$R/var/lib/flatpak/a" 2000000
fill "$tmp/outside/a" 9000000; ln -s "$tmp/outside" "$H/link"
cat > "$tmp/bin/df" <<'S'
#!/bin/bash
[[ $LC_ALL == C && "${*:1:4}" == "-B1 --output=size,used,avail,source -- /" && $5 == "$HOME" ]] || { echo "unexpected df: $*" >&2; exit 1; }
[[ ${CASE:-} != *nodf ]] || exit 1
echo "   1B-blocks        Used       Avail Filesystem"
echo " 100000 40000 55000 /dev/sda1"
if [[ ${CASE:-} == ownhome ]]; then echo "200000 50000 150000 /dev/sda2"; else echo " 100000 40000 55000 /dev/sda1"; fi
S
cat > "$tmp/bin/journalctl" <<'S'
#!/bin/bash
[[ ${CASE:-} != nolog ]] || exit 1
[[ ${CASE:-} != noread ]] || { echo "Archived and active journals take up 0B in the file system."; exit; }
if [[ ${CASE:-} == slow* ]]; then echo $$ > "$PIDS"; exec sleep 30; fi
echo "Archived and active journals take up 1.5M in the file system."
S
cat > "$tmp/slow/du" <<'S'
#!/bin/bash
[[ " $* " == *" --max-depth=1 "* ]] || exec /usr/bin/du "$@"
printf '5000\t%s/Videos\0' "$HOME"; exec sleep 30
S
cat > "$tmp/slowflat/du" <<'S'
#!/bin/bash
[[ ${*: -1} != "$HOME/.local/share/flatpak" ]] || exec sleep 30
exec /usr/bin/du "$@"
S
cat > "$tmp/says/du" <<'S'
#!/bin/bash
/usr/bin/du "$@" || exit
[[ " $* " != *" --max-depth=1 "* ]] || { echo "du: cannot $SAYS" >&2; exit 1; }
S
chmod +x "$tmp/bin/"* "$tmp/slow/du" "$tmp/slowflat/du" "$tmp/says/du"
export PIDS=$tmp/pid
run() { HOME=$H OMAMOBILE_STORAGE_ROOT=$R PATH="${FIRST:+$FIRST:}$tmp/bin:/usr/bin" bash "$src/backends/storage.sh" "$@"; }
check() { python3 -I -c 'import json, sys
d = json.loads(sys.argv[1])
by = {f["name"]: f["bytes"] for f in d.get("folders", [])}
'"$2" "$1" || { echo "FAIL ($3): $1" >&2; exit 1; }; }

out=$(run get)
[[ $(wc -l <<< "$out") == 1 ]] || { echo "FAIL: more than one line" >&2; exit 1; }
check "$out" '
assert d["volumes"] == [{"home": False, "total": 100000, "used": 40000, "free": 55000}]
names = [f["name"] for f in d["folders"]]
assert names == ["Videos", "we\"ird\\<b>", "nl tab x", "bad\ufffdname", "d1", "d2", "d3", "d4"], names
assert 900000 <= by["Videos"] < 950000
assert 400000 <= d["hidden"] < 450000     # without the Flatpak data under .local
assert 3000000 <= d["flatpak"] < 3050000  # the system and the home folder
assert 380000 <= d["other"] < 450000      # the two small folders and the loose file, not what the link points to
assert 250000 <= d["packages"] < 300000
assert d["logs"] == 1572864 and d["partial"] is False and d["unread"] is False
' figures

check "$(CASE=ownhome run get)" 'assert d["volumes"][1] == {"home": True, "total": 200000, "used": 50000, "free": 150000}' "a home of its own"
check "$(CASE=nolog run get)" 'assert d["logs"] is None and d["packages"] and d["partial"] is False' "no journal"
check "$(CASE=nodf run get)" 'assert d == {"error": "cannot read the free space"}' "no df"

check "$(CASE=noread run get)" 'assert d["logs"] is None and d["partial"] is False' "a journal that can't be read"

# one that hangs costs only its own figure
start=$SECONDS
check "$(CASE=slow OMAMOBILE_STORAGE_SECONDS=3 run get)" 'assert d["logs"] is None and d["partial"] is True and d["other"] and d["packages"]' "slow journal"
(( SECONDS - start <= 10 )) || { echo "FAIL: a hung journalctl held it for $((SECONDS - start)) s" >&2; exit 1; }
# and none outlives its time, also when the script ended long before
PIDS=$tmp/pid2
check "$(CASE=slownodf OMAMOBILE_STORAGE_SECONDS=3 run get)" 'assert "error" in d' "no df, slow journal"
for _ in {1..50}; do [[ ! -s $PIDS ]] || break; sleep 0.1; done
pid=$(< "$PIDS")
for _ in {1..50}; do kill -0 "$pid" 2> /dev/null || break; sleep 0.2; done
! kill -0 "$pid" 2> /dev/null || { echo "FAIL: a hung journalctl was left running" >&2; exit 1; }
# one of Flatpak's two folders cut off: neither its sum nor the hidden data without it can be told
check "$(FIRST=$tmp/slowflat OMAMOBILE_STORAGE_SECONDS=3 run get)" 'assert d["flatpak"] is None and d["hidden"] is None and d["partial"] is True and d["other"]' "slow Flatpak"
# du cut off: the folders it had finished stay, the sums that need all of it are missing
check "$(FIRST=$tmp/slow OMAMOBILE_STORAGE_SECONDS=3 run get)" 'assert by == {"Videos": 5000} and d["hidden"] is None and d["other"] is None and d["partial"] is True and d["packages"]' "slow du"

# a folder this user may not read: what there is stays, and the answer says so. A file that was just deleted is nothing
check "$(FIRST=$tmp/says SAYS="read directory '$H/d1/x': Permission denied" run get)" 'assert d["unread"] is True and d["partial"] is False and d["hidden"] and by["Videos"]' "an unreadable folder"
check "$(FIRST=$tmp/says SAYS="access '$H/.cache/b': No such file or directory" run get)" 'assert d["unread"] is False and d["partial"] is False and d["hidden"]' "a deleted file"

# Flatpak's folder moved elsewhere: measured, and not taken off the hidden data, which never had it
mkdir -p "$tmp/moved/.local/share" "$tmp/moved/.cache"; cp "$H/.cache/a" "$tmp/moved/.cache/a"
ln -s "$H/.local/share/flatpak" "$tmp/moved/.local/share/flatpak"
check "$(H=$tmp/moved; run get)" 'assert d["hidden"] >= 400000 and 3000000 <= d["flatpak"] < 3050000' "Flatpak elsewhere"

# nothing there to measure
check "$(H=$tmp/empty/home R=$tmp/empty/root; run get)" 'assert d["packages"] is None and d["flatpak"] is None and d["folders"] == [] and d["hidden"] == 0 and d["partial"] is False' "an empty home"
for bad in "" "set" "get x"; do
  # shellcheck disable=SC2086
  [[ $(run $bad || true) == '{"error":"usage: get"}' ]] || { echo "FAIL: accepted '$bad'" >&2; exit 1; }
done
echo "ok - storage backend"
