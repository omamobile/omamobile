// SPDX-License-Identifier: MIT
import QtQuick

// Never runs anything: a test calls exited() itself.
QtObject {
  property var command: []
  property bool running: false
  property bool stdinEnabled: false
  property var stdout
  signal started()
  signal exited(int exitCode)
  function write(text) {}
}
