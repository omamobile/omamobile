// SPDX-License-Identifier: MIT
import QtQuick
import Quickshell

// Reads Quickshell.files; as the real one, "" for a file it can't read.
QtObject {
  property string path: ""
  property bool blockLoading: false
  property bool printErrors: true
  function text() { return Quickshell.files[path] !== undefined ? Quickshell.files[path] : "" }
}
