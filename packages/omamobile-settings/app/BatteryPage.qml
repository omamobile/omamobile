// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import QtQuick.Templates as T
import "."
// The charge limit: a switch turns it on or off, a slider picks where charging stops (50 to 100 % in steps of 5).
// Off is a limit of 100 %. The slider applies when it is let go (or moved with the keys), not while it is dragged,
// so one drag starts one omamobile-charge-limit@N.service.
ColumnLayout {
    id: page
    spacing: 14
    property int limit: -1             // what the charger holds; 100 is no limit
    property int chosen: page.fallback // the slider's value, kept while the limit is off
    property bool available: false
    property string status: qsTr("Reading the charger...")
    property bool busy: true
    property int reqId: -1
    readonly property int minimum: 50
    readonly property int maximum: 100
    readonly property int step: 5
    readonly property int fallback: 80 // where the slider starts when the limit has never been on
    readonly property bool limiting: limit >= minimum && limit < maximum
    function apply(r) {
        busy = false
        // a click on the switch broke its binding; the answer puts it back, so it shows what the charger holds
        toggle.checked = Qt.binding(() => page.limiting)
        if (r.error) { status = r.error; return }
        available = r.available === true
        if (!available) { status = qsTr("Settings cannot set a charge limit on this phone."); return }
        if (r.limit === undefined) { status = qsTr("The charger backend gave no value."); return }
        limit = r.limit
        if (limiting) chosen = limit
        status = limiting ? qsTr("Charging stops at %1\u00a0% and starts again at %2\u00a0%.").arg(limit).arg(Math.max(limit - 5, 0))
                          : qsTr("Off: the battery charges to 100\u00a0%.")
    }
    function set(value) {
        if (busy) return false
        busy = true
        reqId = actions.run("charge", ["set", "limit", String(value)])
        return true
    }
    // The switch: on applies the slider's value (or the fallback, when the slider sits at 100), off applies 100.
    function setEnabled(on) {
        if (!on) return set(maximum)
        if (chosen >= maximum) chosen = fallback
        return set(chosen)
    }
    // The slider, once let go: snapped to a step; 100 turns the limit off.
    function commit(value) {
        const v = Math.min(maximum, Math.max(minimum, Math.round(value / step) * step))
        chosen = v
        return v === limit ? false : set(v)
    }
    Connections { target: actions; function onFinished(tool, r, id) { if (tool === "charge" && id === page.reqId) page.apply(r) } }
    Component.onCompleted: reqId = actions.run("charge", ["get"])
    RowLayout {
        visible: page.available
        Layout.fillWidth: true; spacing: 12
        SettingsLabel {
            text: qsTr("Limit charging")
            font.weight: Font.DemiBold; color: backend.foreground; wrapMode: Text.Wrap; Layout.fillWidth: true
        }
        SettingsSwitch {
            id: toggle
            objectName: "chargeLimitSwitch"
            Accessible.name: qsTr("Limit charging")
            checked: page.limiting
            enabled: !page.busy && page.limit > 0
            onToggled: page.setEnabled(checked)
        }
    }
    SettingsLabel {
        visible: page.available
        text: qsTr("Stop at %1\u00a0%").arg(Math.round(slider.value))
        color: page.limiting ? backend.foreground : backend.muted; Layout.fillWidth: true; Layout.topMargin: 4
    }
    SettingsSlider {
        id: slider
        objectName: "chargeLimitSlider"
        visible: page.available
        Layout.fillWidth: true
        Accessible.name: qsTr("Charge limit")
        from: page.minimum; to: page.maximum; stepSize: page.step; snapMode: T.Slider.SnapAlways
        value: page.chosen
        enabled: page.limiting && !page.busy
        onPressedChanged: if (!pressed) page.commit(value)
        onMoved: if (!pressed) page.commit(value) // the arrow keys
    }
    RowLayout {
        visible: page.available
        Layout.fillWidth: true
        SettingsLabel { text: page.minimum + "\u00a0%"; color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13) }
        Item { Layout.fillWidth: true }
        SettingsLabel { text: page.maximum + "\u00a0%"; color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13) }
    }
    SettingsLabel { text: page.status; color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13); wrapMode: Text.Wrap; Layout.fillWidth: true }
    Item { Layout.fillHeight: true }
}
