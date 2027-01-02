// SPDX-License-Identifier: MIT
import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// A button on the Mobile network and eSIM pages: the accent fill for the
// primary action, urgent text for a destructive one (the eSIM Delete); an
// optional glyph before the label (the QR buttons), not part of its name.
BorderSurface {
  id: actionItem
  property string label: ""
  property string glyph: ""
  property bool primary: false
  property bool danger: false
  property color foreground: Commons.Color.popups.text
  readonly property int touchSize: Math.max(44, Style.space(48))
  signal tapped()
  height: visible ? actionItem.touchSize : 0
  radius: Style.cornerRadius
  opacity: enabled ? 1 : 0.45
  color: actionTouch.pressed ? Style.pressedFillFor(actionItem.foreground, Commons.Color.accent)
    : actionItem.primary ? Util.alpha(Commons.Color.accent, Style.selectedFillAlpha)
    : Style.normalFillFor(actionItem.foreground, Commons.Color.accent)
  borderSpec: Border.controlSpec(actionItem.primary ? "selected" : "normal", actionItem.foreground, Commons.Color.accent)
  Accessible.role: Accessible.Button
  Accessible.name: actionItem.label

  Text {
    anchors.centerIn: parent
    width: parent.width - Style.spacing.lg * 2
    horizontalAlignment: Text.AlignHCenter
    textFormat: Text.PlainText
    text: (actionItem.glyph !== "" ? actionItem.glyph + " " : "") + actionItem.label
    color: actionItem.danger && actionItem.enabled ? Commons.Color.urgent
      : actionItem.primary ? Commons.Color.accent : actionItem.foreground
    font.family: Style.font.family
    font.pixelSize: Style.font.subtitle
    font.bold: true
    elide: Text.ElideRight
  }

  MouseArea {
    id: actionTouch
    anchors.fill: parent
    enabled: actionItem.enabled
    onClicked: actionItem.tapped()
  }
}
