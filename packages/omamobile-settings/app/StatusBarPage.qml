// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."
// Status bar: which icons the shell's top bar shows and how it draws the battery (backends/statusbar.sh: shell.json
// bar.statusIcons and bar.batteryStyle, then the shell reloads its settings). The charging bolt has no switch: the bar always shows it while charging. The call chip has none either:
// it is the way back to a call in progress.
ScrollView {
    id: page
    contentWidth: availableWidth
    clip: true
    ScrollBar.vertical: SettingsScrollBar {}
    property string style: ""
    property var icons: ({})
    property bool busy: true
    property int reqId: -1
    property string error: ""
    readonly property var styles: [
        { v: "icon", t: qsTr("Icon") },
        { v: "percent", t: qsTr("Percentage") },
        { v: "icon-percent", t: qsTr("Icon and percentage") },
        { v: "horizontal", t: qsTr("Wide icon") },
        { v: "horizontal-percent", t: qsTr("Wide icon with percentage inside") }
    ]
    readonly property var iconRows: [
        { v: "bluetooth", t: qsTr("Bluetooth") },
        { v: "wifi", t: qsTr("Wi-Fi and Ethernet") },
        { v: "cell", t: qsTr("Mobile signal") },
        { v: "dnd", t: qsTr("Do not disturb") },
        { v: "unread", t: qsTr("Unread notifications count") }
    ]
    signal answered()
    function apply(r) {
        busy = false
        // the state read back counts even when the answer carries an error (saved, but the shell did not reload)
        if (typeof r.batteryStyle === "string") style = r.batteryStyle
        if (r.icons && typeof r.icons === "object") icons = r.icons
        error = r.error ? String(r.error) : ""
        if (error !== "") contentItem.contentY = 0  // the message is at the top
        answered()
    }
    function run(args) { busy = true; error = ""; reqId = actions.run("statusbar", args) }
    Connections { target: actions; function onFinished(tool, r, id) { if (tool === "statusbar" && id === page.reqId) page.apply(r) } }
    Component.onCompleted: reqId = actions.run("statusbar", ["get"])

    ColumnLayout {
    width: page.availableWidth
    spacing: 14
    SettingsLabel {
        visible: page.error !== ""
        text: page.error
        color: backend.foreground; font.pixelSize: SettingsStyle.fontPx(13); wrapMode: Text.Wrap; Layout.fillWidth: true
    }
    SettingsButton {
        objectName: "tryAgain"
        visible: !page.busy && (page.style === "" || page.error !== "")
        text: qsTr("Try again")
        // after a failed reload it asks the shell again; after any other error it reads the file again
        onClicked: page.run(page.style !== "" && page.error.indexOf("did not reload") >= 0 ? ["reload"] : ["get"])
    }
    SettingsLabel { text: qsTr("Battery"); font.weight: Font.DemiBold; color: backend.foreground; Layout.fillWidth: true }
    Flow {
        Layout.fillWidth: true; spacing: 8
        Repeater {
            model: page.styles
            delegate: SettingsButton {
                required property var modelData
                objectName: "style-" + modelData.v
                width: Math.min(implicitWidth, parent.width)  // large text: the long name wraps instead of leaving the page
                text: modelData.t; highlighted: page.style === modelData.v; enabled: !page.busy && page.style !== ""
                onClicked: if (page.style !== modelData.v) page.run(["battery", modelData.v])
            }
        }
    }
    SettingsLabel {
        text: qsTr("While the phone charges, the bar always shows a charging bolt, in every style.")
        color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13); wrapMode: Text.Wrap; Layout.fillWidth: true
    }
    SettingsLabel { text: qsTr("Icons"); font.weight: Font.DemiBold; color: backend.foreground; Layout.fillWidth: true; Layout.topMargin: 8 }
    Repeater {
        model: page.iconRows
        delegate: RowLayout {
            required property var modelData
            Layout.fillWidth: true; spacing: 8
            SettingsLabel { text: modelData.t; color: backend.foreground; wrapMode: Text.Wrap; Layout.fillWidth: true }
            SettingsSwitch {
                id: toggle
                objectName: "icon-" + modelData.v
                readonly property bool shown: page.icons[modelData.v] !== false
                checked: shown
                enabled: !page.busy && page.style !== ""
                Accessible.name: modelData.t
                onToggled: page.run(["icon", modelData.v, checked ? "on" : "off"])
                // a tap broke the binding; the answer puts it back, so the switch shows what shell.json holds
                Connections { target: page; function onAnswered() { toggle.checked = Qt.binding(() => toggle.shown) } }
            }
        }
    }
    SettingsLabel {
        text: qsTr("The mobile signal shows only when the phone has a modem. A call in progress always shows its chip: a tap on it goes back to the call.")
        color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13); wrapMode: Text.Wrap; Layout.fillWidth: true
    }
    }
}
