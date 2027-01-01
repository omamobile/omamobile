// SPDX-License-Identifier: MIT
import QtQuick

// Stand-in for Quickshell's polkit agent: the test sets flow and isActive
// and sends the signals, as polkit would.
QtObject {
  property string path: ""
  property bool isActive: false
  property bool isRegistered: false
  property var flow: null
  signal authenticationRequestStarted()
}
