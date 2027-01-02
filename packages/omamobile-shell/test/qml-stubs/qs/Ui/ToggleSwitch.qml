// SPDX-License-Identifier: MIT
import QtQuick

// Omarchy's ToggleSwitch: the caller owns `checked`; nothing drawn.
Item {
  property bool checked: false
  signal toggled()
  implicitWidth: 44; implicitHeight: 24
  MouseArea { anchors.fill: parent; onClicked: parent.toggled() }
}
