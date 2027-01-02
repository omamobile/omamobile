// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."
// Storage (backends/storage.sh): how full the phone is and what takes up the room. It only shows, nothing is deleted here.
Flickable {
    id: page
    contentWidth: width; contentHeight: column.implicitHeight
    interactive: contentHeight > height
    boundsBehavior: Flickable.StopAtBounds
    clip: true
    // shown only while the page moves, and no finger can catch it
    ScrollBar.vertical: SettingsScrollBar { objectName: "pageBar"; interactive: false; opacity: active ? 0.65 : 0 }
    property var info: ({})
    property string status: qsTr("Measuring...")
    property int reqId: -1
    // the lists: what is null (not there, or not measured) is left out
    readonly property var groups: [
        { title: qsTr("Your files"), rows: (info.folders || []).map(f => ({ name: f.name, bytes: f.bytes })).concat([
            { name: qsTr("Hidden app data"), bytes: info.hidden }, { name: qsTr("Other files"), bytes: info.other }]) },
        { title: qsTr("System"), rows: [{ name: qsTr("Package cache"), bytes: info.packages }, { name: qsTr("System logs"), bytes: info.logs },
            { name: qsTr("Flatpak apps"), bytes: info.flatpak }] }
    ].map(g => ({ title: g.title, rows: g.rows.filter(r => r.bytes !== undefined && r.bytes !== null) })).filter(g => g.rows.length > 0)
    // 1 GB = 1000 MB
    function size(bytes) {
        const units = ["B", "kB", "MB", "GB", "TB"]
        let i = 0
        while (bytes >= 999.5 && i < units.length - 1) { bytes /= 1000; i++ }
        return (i === 0 || bytes >= 99.95 ? Math.round(bytes) : bytes.toFixed(1)) + " " + units[i]
    }
    function apply(r) {
        if (r.error) { status = r.error; return }
        info = r
        status = [r.partial ? qsTr("Measuring took too long, so some sizes are missing.") : "",
            r.unread ? qsTr("Some folders in the home folder can't be read, so their sizes are missing.") : ""].filter(s => s).join(" ")
    }
    Connections { target: actions; function onFinished(tool, r, id) { if (tool === "storage" && id === page.reqId) page.apply(r) } }
    Component.onCompleted: reqId = actions.run("storage", ["get"])

    ColumnLayout {
        id: column
        width: page.width
        spacing: 14
        SettingsLabel {
            objectName: "storageStatus"
            visible: page.status !== ""; text: page.status
            color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13); wrapMode: Text.Wrap; Layout.fillWidth: true
        }
        Repeater {
            model: page.info.volumes || []
            delegate: ColumnLayout {
                id: volume
                required property var modelData
                Layout.fillWidth: true; spacing: 6
                SettingsLabel {
                    text: volume.modelData.home ? qsTr("Home folder") : qsTr("This phone")
                    font.weight: Font.DemiBold; color: backend.foreground; Layout.fillWidth: true
                }
                Rectangle {
                    Layout.fillWidth: true; implicitHeight: 10
                    radius: SettingsStyle.radius(width, height); color: SettingsStyle.separator
                    Rectangle {
                        objectName: "usedBar"
                        width: parent.width * Math.min(1, volume.modelData.used / Math.max(1, volume.modelData.total)); height: parent.height
                        radius: SettingsStyle.radius(width, height); color: backend.accent
                    }
                }
                SettingsLabel {
                    objectName: "volumeText"
                    text: qsTr("%1 used of %2, %3 free").arg(page.size(volume.modelData.used)).arg(page.size(volume.modelData.total)).arg(page.size(volume.modelData.free))
                    color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13); wrapMode: Text.Wrap; Layout.fillWidth: true
                }
            }
        }
        Repeater {
            model: page.groups
            delegate: ColumnLayout {
                id: group
                required property var modelData
                Layout.fillWidth: true; Layout.topMargin: 6; spacing: 10
                SettingsLabel { text: group.modelData.title; font.weight: Font.DemiBold; color: backend.foreground; Layout.fillWidth: true }
                Repeater {
                    model: group.modelData.rows
                    delegate: RowLayout {
                        id: row
                        required property var modelData
                        Layout.fillWidth: true; spacing: 12
                        SettingsLabel { text: row.modelData.name; textFormat: Text.PlainText; color: backend.foreground; elide: Text.ElideMiddle; Layout.fillWidth: true }
                        SettingsLabel { objectName: "rowSize"; text: page.size(row.modelData.bytes); color: backend.muted }
                    }
                }
            }
        }
    }
}
