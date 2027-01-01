// SPDX-License-Identifier: MIT
// Patch 0056: the polkit prompt's plain words for Omamobile's own units,
// PolkitModel.omamobileActionLabel from the patched shell.
//   node polkit-prompt45.cjs SHELL_DIR
const fs = require('fs')
const vm = require('vm')
const assert = require('assert/strict')
const path = require('path')

const root = process.argv[2]
assert(root, 'usage: node polkit-prompt45.cjs SHELL')
const scope = { module: { exports: {} } }
vm.createContext(scope)
vm.runInContext(fs.readFileSync(path.join(root, 'plugins/polkit/PolkitModel.js'), 'utf8'), scope)
const label = scope.module.exports.omamobileActionLabel
assert.equal(typeof label, 'function', 'PolkitModel exports omamobileActionLabel')

const units = 'org.freedesktop.systemd1.manage-units'
const msg = (verb, unit) => `Authentication is required to ${verb} '${unit}'.`
const cases = [
  ['start', 'omamobile-privacy@nfc-off.service', 'Turn NFC off'],
  ['start', 'omamobile-privacy@nfc-on.service', 'Turn NFC on'],
  ['start', 'omamobile-firewall@on.service', 'Turn the firewall on'],
  ['start', 'omamobile-firewall@off.service', 'Turn the firewall off'],
  ['start', 'omamobile-hotspot.service', 'Turn the Wi-Fi hotspot on'],
  ['stop', 'omamobile-hotspot.service', 'Turn the Wi-Fi hotspot off'],
  ['start', 'omamobile-charge-limit@80.service', 'Set the charge limit to 80 %'],
  ['start', 'omamobile-charge-limit@100.service', 'Set the charge limit to 100 %'],
  ['start', 'omamobile-earpiece@on.service', 'Turn the earpiece on'],
  ['start', 'omamobile-earpiece@off.service', 'Turn the earpiece off'],
  ['start', 'omamobile-mirror-firewall.service', 'Open the screen mirroring port on the USB link'],
  ['stop', 'omamobile-mirror-firewall.service', 'Close the screen mirroring port on the USB link'],
  ['start', 'omamobile-app-remove@org.foo\\x2dbar:0123456789abcdef.service', 'Uninstall org.foo-bar'],
  ['start', 'omamobile-gnss-location@on.service', 'Turn location on'],
  ['start', 'omamobile-wifi-powersave@off.service', 'Turn Wi-Fi power saving off'],
  ['stop', 'omamobile-sit-data.service', 'Turn the mobile data fallback off'],
]
for (const [verb, unit, want] of cases) assert.equal(label(units, msg(verb, unit)), want, `${verb} ${unit}`)

// Near misses and anything else: no plain words, the prompt keeps its line.
const none = [
  [units, msg('start', 'omamobile-privacy@nfc-offx.service')],
  [units, msg('start', 'xomamobile-privacy@nfc-off.service')],
  [units, msg('start', 'omamobile-privacy@mic-off.service')],
  [units, msg('stop', 'omamobile-privacy@nfc-off.service')],
  [units, msg('start', 'omamobile-charge-limit@50.service')],
  [units, msg('start', 'omamobile-app-remove@foo:0123.service')],
  [units, msg('start', 'sshd.service')],
  [units, msg('restart', 'omamobile-hotspot.service')],
  [units, msg('start', 'omamobile-privacy@nfc-off.service') + ' extra'],
  ['org.freedesktop.policykit.exec', msg('start', 'omamobile-privacy@nfc-off.service')],
  ['', msg('start', 'omamobile-privacy@nfc-off.service')],
  [units, ''],
]
for (const [action, message] of none) assert.equal(label(action, message), '', `no label: ${action} ${message}`)
console.log('ok - polkit plain words for Omamobile units (%d cases)', cases.length + none.length)
