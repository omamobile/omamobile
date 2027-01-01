#!/bin/bash
# SPDX-License-Identifier: MIT
# backends/appmgr.sh (state and Stop) on a scratch HOME and XDG dirs, with stub pacman and systemctl on PATH: nothing
# on the host is read or stopped.
set -euo pipefail
src=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d); trap 'rm -rf -- "$tmp"' EXIT
tmp=$(cd -P -- "$tmp" && pwd -P)
H=$tmp/home S=$tmp/sys P=$tmp/pac
mkdir -p "$H/.local/share/applications" "$S/applications" "$tmp/bin" "$P"
entry() { printf '[Desktop Entry]\nType=Application\n%s\n' "$2" > "$1"; }
entry "$S/applications/org.test.Toy.desktop" $'Name=Toy\nExec=/usr/bin/toyapp --x'
entry "$S/applications/needed.desktop" $'Name=Needed\nExec=needed'
printf '%s\n' "$S/applications/org.test.Toy.desktop toy-pkg" "$S/applications/needed.desktop needed-pkg" "$tmp/bin/toyapp toy-pkg" > "$P/owners"
cat > "$tmp/bin/pacman" <<'EOT'
#!/bin/bash
[[ $LC_ALL == C ]] || { echo "no LC_ALL=C" >&2; exit 1; }
case $1 in
  -Qqo) o=$(awk -v f="$3" '$1==f{print $2}' "$PAC/owners"); [[ -n $o ]] && { echo "$o"; exit 0; }; exit 1 ;;
  -Qi) printf 'Name            : %s\nVersion         : 1.0-1\nInstalled Size  : 1.00 MiB\n' "$3" ;;
  *) echo "unexpected pacman: $*" >&2; exit 1 ;;
esac
EOT
printf '#!/bin/bash\nsleep 1\n' | tee "$tmp/bin/toyapp" "$tmp/bin/office" > "$tmp/bin/viewer"
# one package, two entries, one program; and an entry that runs another package's program
entry "$S/applications/calc.desktop" $'Name=Calc\nExec=office --calc'
entry "$S/applications/writer.desktop" $'Name=Writer\nExec=env A=1 "/usr/bin/office" --writer'
entry "$S/applications/page.desktop" $'Name=Page\nExec=viewer https://example.org'
printf '%s\n' "$S/applications/calc.desktop office-pkg" "$S/applications/writer.desktop office-pkg" "$tmp/bin/office office-pkg" \
  "$S/applications/page.desktop page-pkg" "$tmp/bin/viewer viewer-pkg" >> "$P/owners"
# systemctl: --user units from $UNITS ("unit slice cgroup" lines); anything else is unexpected
cat > "$tmp/bin/systemctl" <<'EOT'
#!/bin/bash
args=("$@")
[[ $1 == --user ]] || { echo "unexpected systemctl ${args[*]}" >&2; exit 1; }
shift; [[ $1 == --no-ask-password ]] && shift
case $1 in
  list-units) [[ ! -e $PAC/down ]] || exit 1
    [[ " $* " == *" --state=running app-*.scope app-*.service "* ]] || { echo "unexpected systemctl ${args[*]}" >&2; exit 1; }
    awk '{print $1" loaded active running x"}' "$UNITS" ;;
  # the unit name through ENVIRON: awk -v would turn its \x2d into a dash
  show) if [[ $3 == ControlGroup ]]; then U=$5 awk '$1==ENVIRON["U"]{print $3}' "$UNITS"; else U=$5 awk '$1==ENVIRON["U"]{print $2}' "$UNITS"; fi ;;
  stop) [[ ! -e $PAC/stuck ]] || exit 1
    shift 2; for u; do echo "$u" >> "$PAC/stopped"; grep -v "^$u " "$UNITS" > "$UNITS.n"; mv "$UNITS.n" "$UNITS"; done ;;
  *) echo "unexpected systemctl ${args[*]}" >&2; exit 1 ;;
esac
EOT
chmod +x "$tmp/bin/"*
export PAC=$P UNITS=$tmp/units
: > "$UNITS"
run() { env -i PATH="$tmp/bin:/usr/bin:/bin" HOME="$H" XDG_DATA_DIRS="$S" XDG_CONFIG_HOME="$H/.config" XDG_CACHE_HOME="$tmp/cache" \
  XDG_CURRENT_DESKTOP=Hyprland PAC="$P" UNITS="$UNITS" \
  OMAMOBILE_APPMGR_CGROOT="${OMAMOBILE_APPMGR_CGROOT:-}" OMAMOBILE_APPMGR_PROC="${OMAMOBILE_APPMGR_PROC:-}" \
  bash -p "$src/backends/appmgr.sh" "$@" || true; }
fail() { echo "FAIL: $*" >&2; exit 1; }
has() { [[ $1 == *"$2"* ]] || fail "$1 lacks $2"; }

# usage and ids; there is no remove verb
has "$(run)" '"error":"usage'
has "$(run state)" '"error":"usage'
has "$(run state ../x)" '"error":"bad app id"'
has "$(run state nosuch)" '"error":"no such app"'
has "$(run remove org.test.Toy 0000000000000000)" '"error":"usage'
out=$(run state org.test.Toy); has "$out" '"package":"toy-pkg"'; has "$out" '"units":[]'
# stop: only this app's units in app*.slice; never another app's, never one outside app.slice
printf '%s\n' 'app-Hyprland-toyapp-1a2b3c4d.scope app-graphical.slice' 'app-Hyprland-org.test.Toy@5e6f.service app-graphical.slice' \
  'app-Hyprland-toyappx-11111111.scope app-graphical.slice' 'app-Hyprland-toyapp-22222222.scope session.slice' > "$UNITS"
out=$(run state org.test.Toy); has "$out" '"units":["app-Hyprland-toyapp-1a2b3c4d.scope","app-Hyprland-org.test.Toy@5e6f.service"]'
has "$(run stop org.test.Toy)" '"ok":true'
[[ $(cat "$P/stopped") == $'app-Hyprland-toyapp-1a2b3c4d.scope\napp-Hyprland-org.test.Toy@5e6f.service' ]] || fail "stopped: $(cat "$P/stopped")"
has "$(run stop org.test.Toy)" 'nothing to stop'
has "$(run stop needed)" 'nothing to stop'
# a program two entries share, or another package's program, never says which app runs; the ID still does
printf '%s\n' 'app-Hyprland-office-aaaa1111.scope app-graphical.slice' 'app-Hyprland-viewer-aaaa2222.scope app-graphical.slice' \
  'app-Hyprland-calc-aaaa3333.scope app-graphical.slice' > "$UNITS"
has "$(run state calc)" '"units":["app-Hyprland-calc-aaaa3333.scope"]'
has "$(run state page)" '"units":[]'
# an entry the user added for the same program makes it shared
printf '%s\n' 'app-Hyprland-toyapp-aaaa4444.scope app-graphical.slice' > "$UNITS"
entry "$H/.local/share/applications/mine.desktop" $'Name=Mine\nExec=toyapp --mine'
has "$(run state org.test.Toy)" '"units":[]'
rm "$H/.local/share/applications/mine.desktop"
has "$(run state org.test.Toy)" '"units":["app-Hyprland-toyapp-aaaa4444.scope"]'
# systemd does not answer, or refuses: an error, not "nothing to stop" or "stopped"
touch "$P/down"; has "$(run state org.test.Toy)" '"error":"could not ask systemd'; rm "$P/down"
touch "$P/stuck"; has "$(run stop org.test.Toy)" '"error":"could not stop'; rm "$P/stuck"
# started from the drawer: `uwsm-app -- gtk-launch ID.desktop` names the unit after gtk-launch; the entry in the process
# environment (GIO_LAUNCHED_DESKTOP_FILE) says which app it is. Another app's gtk-launch unit is left alone.
mkdir -p "$tmp/cg/a" "$tmp/cg/b" "$tmp/proc/101" "$tmp/proc/202"
echo 101 > "$tmp/cg/a/cgroup.procs"; echo 202 > "$tmp/cg/b/cgroup.procs"
printf 'A=1\0GIO_LAUNCHED_DESKTOP_FILE=/usr/share/applications/org.test.Toy.desktop\0GIO_LAUNCHED_DESKTOP_FILE_PID=101\0' > "$tmp/proc/101/environ"
printf 'GIO_LAUNCHED_DESKTOP_FILE=/usr/share/applications/needed.desktop\0GIO_LAUNCHED_DESKTOP_FILE_PID=202\0' > "$tmp/proc/202/environ"
# a browser scope holding a child that inherited the toy's variable (its PID is not the one in the variable): never the toy
mkdir -p "$tmp/cg/c" "$tmp/proc/303"; echo 303 > "$tmp/cg/c/cgroup.procs"
printf 'GIO_LAUNCHED_DESKTOP_FILE=/usr/share/applications/org.test.Toy.desktop\0GIO_LAUNCHED_DESKTOP_FILE_PID=101\0' > "$tmp/proc/303/environ"
printf '%s\n' 'app-Hyprland-gtk\x2dlaunch-033ef4db.scope app-graphical.slice /a' 'app-Hyprland-gtk\x2dlaunch-6825102d.scope app-graphical.slice /b' 'app-Hyprland-gtk\x2dlaunch-7777aaaa.scope app-graphical.slice /c' 'app-Hyprland-chromium-8888bbbb.scope app-graphical.slice /a' > "$UNITS"
out=$(OMAMOBILE_APPMGR_CGROOT=$tmp/cg OMAMOBILE_APPMGR_PROC=$tmp/proc run stop org.test.Toy); has "$out" '"stopped":["app-Hyprland-gtk\\x2dlaunch-033ef4db.scope"]'
# two different apps, each with its own PID in the variable, in one gtk-launch unit: ambiguous, nothing to stop
mkdir -p "$tmp/proc/404"; printf 'GIO_LAUNCHED_DESKTOP_FILE=/usr/share/applications/needed.desktop\0GIO_LAUNCHED_DESKTOP_FILE_PID=404\0' > "$tmp/proc/404/environ"
mkdir -p "$tmp/cg/d"; printf '101\n404\n' > "$tmp/cg/d/cgroup.procs"
printf '%s\n' 'app-Hyprland-gtk\x2dlaunch-dddd0000.scope app-graphical.slice /d' > "$UNITS.amb"; cp "$UNITS" "$UNITS.keep"; cp "$UNITS.amb" "$UNITS"
has "$(OMAMOBILE_APPMGR_CGROOT=$tmp/cg OMAMOBILE_APPMGR_PROC=$tmp/proc run stop org.test.Toy)" 'nothing to stop'
cp "$UNITS.keep" "$UNITS"
grep -qE '6825102d|7777aaaa|8888bbbb' "$P/stopped" && fail "stopped another app's unit (other ID, inherited variable, or not a gtk-launch unit)"
echo "appmgr-backend: ok"
