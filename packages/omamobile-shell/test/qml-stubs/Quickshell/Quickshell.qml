// SPDX-License-Identifier: MIT
pragma Singleton
import QtQuick

// Records the commands a plugin starts instead of running them.
QtObject {
  property string shellDir: "/stub/shell"
  property double clockMs: 1700000000000
  property var executed: []
  property var envVars: ({})
  function execDetached(argv) { executed = executed.concat([argv]) }
  function env(name) { return envVars[name] !== undefined ? String(envVars[name]) : "" }
}
