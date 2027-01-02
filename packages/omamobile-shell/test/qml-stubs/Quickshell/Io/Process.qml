// SPDX-License-Identifier: MIT
import QtQuick

QtObject {
  property var command: []
  property bool running: false
  property QtObject stdout: null
  property QtObject stderr: null
  signal exited(int exitCode, int exitStatus)
  function emitStdout(line) {
    if (stdout && typeof stdout.feed === "function") stdout.feed(line)
  }
  function finish(code) {
    if (stdout && typeof stdout.finish === "function") stdout.finish()
    running = false
    exited(code, 0)
  }
}
