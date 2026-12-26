// SPDX-License-Identifier: MIT
import QtQuick

// Reads nothing.
QtObject {
  property string path: ""
  property bool blockLoading: false
  property bool printErrors: true
  function text() { return "" }
}
