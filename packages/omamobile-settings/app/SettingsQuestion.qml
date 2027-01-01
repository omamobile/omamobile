// SPDX-License-Identifier: MIT
// A serious question in the middle of the screen (something is lost, or cannot be undone): large text in the theme's
// foreground on its solid background, over a dimmed page. Nothing outside it can be tapped, and a tap outside does not
// close it. Its content scrolls when it is taller than the screen; the buttons (the footer) stay in view.
// Escape and Back only emit backRequested(): the page decides. (The window's own Escape does not fire under a modal popup.)
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."
Popup {
    id: question
    property alias title: heading.text
    default property alias body: bodyColumn.data
    property alias buttons: buttonColumn.data
    property bool showButtons: true
    signal backRequested()
    parent: Overlay.overlay
    readonly property real roomX: parent ? parent.width : 420
    readonly property real roomY: parent ? parent.height : 880
    x: Math.round((roomX - width) / 2)
    y: Math.round((roomY - height) / 2)
    width: Math.min(roomX - 32, 520)
    padding: 20
    modal: true
    focus: true
    closePolicy: Popup.NoAutoClose
    enter: null
    exit: null
    Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, .65) }
    background: Rectangle {
        color: Qt.rgba(SettingsStyle.background.r, SettingsStyle.background.g, SettingsStyle.background.b, 1)
        radius: SettingsStyle.radius(width, height)
        border.color: SettingsStyle.foreground
        border.width: 2
    }
    contentItem: ColumnLayout {
        spacing: 16
        SettingsLabel {
            id: heading
            objectName: "questionTitle"
            color: SettingsStyle.foreground; font.pixelSize: SettingsStyle.fontPx(24); font.weight: Font.DemiBold
            wrapMode: Text.Wrap; Layout.fillWidth: true
        }
        Flickable {
            objectName: "questionBody"
            Layout.fillWidth: true
            Layout.preferredHeight: bodyColumn.implicitHeight
            Layout.maximumHeight: Math.max(60, question.roomY - 32 - 2 * question.padding - heading.implicitHeight - buttonColumn.implicitHeight - 32)
            contentWidth: width; contentHeight: bodyColumn.implicitHeight
            clip: true; boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: SettingsScrollBar { visible: size < 1 }
            ColumnLayout { id: bodyColumn; width: parent.width; spacing: 12 }
        }
        ColumnLayout { id: buttonColumn; visible: question.showButtons; Layout.fillWidth: true; spacing: 10 }
        Shortcut { sequences: ["Escape", "Back"]; enabled: question.opened; onActivated: question.backRequested() }
    }
}
