#!/bin/bash
# SPDX-License-Identifier: MIT
# The Do Not Disturb read in the quick-settings tile (in-process IpcRegistry)
# and the home toggles (stand-in `qs`): Omarchy 4.5's notification service
# answers isDnd and rejects 4.0's dndState, and 4.0's the other way round.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
fail() { printf 'not ok - %s\n' "$1" >&2; exit 1; }
pass() { printf 'ok - %s\n' "$1"; }
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT

# 1) QuickSettings.qml reads DND in-process through Commons.IpcRegistry.call.
node - plugins/omamobile.quicksettings/QuickSettings.qml <<'JS' || fail "QuickSettings.qml reads isDnd on Omarchy 4.5 and falls back to dndState on 4.0"
const fs = require("fs")
const vm = require("vm")
const src = fs.readFileSync(process.argv[2], "utf8")
const m = src.match(/^( *)function refreshDnd\(\)\s*\{[\s\S]*?\n\1\}/m)
if (!m) throw new Error("missing refreshDnd() in QuickSettings.qml")
if (/\bid:\s*dndProc\b/.test(src)) throw new Error("unused dndProc still present")

function run(have, state, initial) {
  const calls = []
  const scope = {
    dnd: { enabled: initial },
    Commons: {
      IpcRegistry: {
        call(target, method, args) {
          if (target !== "notifications" || args.length !== 0) throw new Error("bad call " + target + "." + method)
          calls.push(method)
          return method === have ? { ran: true, output: state } : { ran: false }
        }
      }
    }
  }
  vm.createContext(scope)
  vm.runInContext(m[0] + "\nrefreshDnd()", scope)
  return { enabled: scope.dnd.enabled, calls }
}

let r = run("isDnd", "on", false)
if (r.enabled !== true || r.calls.join(",") !== "isDnd") throw new Error("4.5 on: " + JSON.stringify(r))
r = run("isDnd", "off", true)
if (r.enabled !== false || r.calls.join(",") !== "isDnd") throw new Error("4.5 off: " + JSON.stringify(r))
r = run("dndState", "on", false)
if (r.enabled !== true || r.calls.join(",") !== "isDnd,dndState") throw new Error("4.0 on: " + JSON.stringify(r))
r = run("neither", "on", true)
if (r.enabled !== true || r.calls.join(",") !== "isDnd,dndState") throw new Error("neither: " + JSON.stringify(r))
JS

# 2) Home toggles still read DND through qs ipc.
line() {
  python3 - "$1" <<'PY'
import json, re, sys
m = re.search(r'\["sh", "-c", ("(?:[^"\\]|\\.)*"), "sh", Quickshell\.shellDir\]', open(sys.argv[1]).read().split("isDnd", 1)[0][-400:] + "isDnd" + open(sys.argv[1]).read().split("isDnd", 1)[1][:400])
if not m: sys.exit("no Do Not Disturb read in " + sys.argv[1])
print(json.loads(m.group(1)), end="")
PY
}
home_line=$(line plugins/omamobile.home/TogglesWidget.qml) || fail "found the home toggles' read"
mkdir -p "$t/bin"
cat > "$t/bin/qs" <<'QS'
#!/bin/sh
# qs ipc -p DIR call notifications METHOD
echo "$6" >> "$T/calls"
if [ "$6" = "$HAVE" ]; then echo "$STATE"; else echo "Function not found."; fi
QS
chmod +x "$t/bin/qs"
ask() { : > "$t/calls"; T=$t HAVE=$1 STATE=$2 PATH="$t/bin:$PATH" sh -c "$home_line" sh /some/dir; }
[[ $(ask isDnd on) == on && $(cat "$t/calls") == isDnd ]] || fail "Omarchy 4.5: isDnd is asked first and its answer is used"
[[ $(ask isDnd off) == off ]] || fail "Omarchy 4.5: off is read as off"
[[ $(ask dndState on) == on && $(tr '\n' ' ' < "$t/calls") == "isDnd dndState " ]] || fail "Omarchy 4.0: dndState is asked when isDnd isn't there"
[[ -z $(ask neither on) ]] || fail "neither name: nothing is printed, so the tile keeps its state"
pass "Do Not Disturb is read with isDnd on Omarchy 4.5 and dndState on 4.0"
