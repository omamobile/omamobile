// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Controls

// Omarchy's TextField is a Controls TextField with its theme's border.
TextField {
  property color foreground: "#c0caf5"
  property bool password: false
  readonly property var _borderSpec: ({})
}
