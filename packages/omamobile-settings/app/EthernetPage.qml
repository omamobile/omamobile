// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Layouts
import "."
// Ethernet through a USB adapter: the link, its addresses, and the profile's IPv4/IPv6, MTU and metered settings.
// Runs backends/ethernet.sh; reads it again every 3 s while open, so plugging the adapter or the cable in or out
// shows here (only while the app is active). The form fields are filled from the profile when the page opens,
// and after a change only the section that change touched, never by the 3 s reads, so typing is not overwritten.
// A method set elsewhere (shared, link-local, ...) is shown as it is; the page does not apply over it.
Flickable {
    id: page
    contentHeight: column.implicitHeight; clip: true
    boundsBehavior: Flickable.StopAtBounds
    property var info: ({})
    property string status: qsTr("Reading the adapter...")
    // the last action's error; the 3 s poll leaves it, the next action clears it
    property string error: ""
    property bool busy: true
    property bool filled: false
    property bool showMac: false
    property int reqId: -1
    // which part of the form the running request may refill: "all", "ipv4", "ipv6", "mtu" or ""
    property string reqSection: "all"
    property string method4: "auto"
    property string method6: "auto"
    readonly property bool present: info.present === true
    readonly property bool connected: info.state === "connected"
    readonly property bool editable4: method4 === "auto" || method4 === "manual"
    readonly property bool editable6: method6 === "auto" || method6 === "manual" || method6 === "disabled"
    function run(args) {
        busy = true
        error = ""
        reqSection = args[0] === "get" ? "all" : (["ipv4", "ipv6", "mtu"].indexOf(args[0]) >= 0 ? args[0] : "")
        reqId = actions.run("ethernet", args)
    }
    function methodName(m) {
        return ({ shared: qsTr("Shared to other devices"), "link-local": qsTr("Link-local only"), disabled: qsTr("Disabled"),
                  ignore: qsTr("Ignored"), dhcp: qsTr("DHCPv6 only") })[m] || m
    }
    function fill(r, section) {
        if (section === undefined) section = "all"
        if (section === "all" || section === "ipv4") {
            method4 = r.method4 || "auto"
            addr4.text = r.addr4 || ""; gw4.text = r.gw4 || ""; dns4.text = r.dns4 || ""
        }
        if (section === "all" || section === "ipv6") {
            method6 = r.method6 || "auto"
            addr6.text = r.addr6 || ""; gw6.text = r.gw6 || ""; dns6.text = r.dns6 || ""
        }
        if (section === "all" || section === "mtu") mtu.text = r.mtu > 0 ? String(r.mtu) : ""
        if (section === "all") filled = true
    }
    function apply(r, poll) {
        busy = false
        if (r.error) { if (poll) status = r.error; else error = r.error; return }
        info = r
        if (r.available === false) { status = qsTr("NetworkManager is not installed."); return }
        if (!r.present) { status = qsTr("No cable / no adapter. Plug in a USB Ethernet adapter."); filled = false; return }
        if (!filled) fill(r, "all")
        else if (!poll) fill(r, reqSection)
        status = r.state === "unavailable" ? qsTr("No cable in the adapter.") : ""
    }
    // A blank field is "-" (none) for the backend.
    function orNone(t) { t = t.trim().replace(/\s+/g, ""); return t === "" ? "-" : t }
    Connections {
        target: actions
        function onFinished(tool, r, id) {
            if (tool !== "ethernet") return
            if (id === page.reqId) page.apply(r, false)
            else if (id === poll.reqId && !page.busy) page.apply(r, true)
        }
    }
    Component.onCompleted: run(["get"])
    Timer {
        id: poll
        property int reqId: -1
        // also one read right away when the app comes back to the front
        interval: 3000; repeat: true; triggeredOnStart: true
        running: page.visible && Qt.application.state === Qt.ApplicationActive
        onTriggered: if (!page.busy) reqId = actions.run("ethernet", ["get"])
    }
    ColumnLayout {
        id: column
        width: page.width; spacing: 14
        SettingsLabel {
            visible: page.present
            text: page.connected ? (page.info.speed > 0 ? qsTr("Connected, %1 Mb/s").arg(page.info.speed) : qsTr("Connected"))
                                 : page.info.state === "unavailable" ? qsTr("No cable") : qsTr("Disconnected")
            font.weight: Font.DemiBold; color: backend.foreground; Layout.fillWidth: true
        }
        SettingsButton {
            visible: page.present && page.info.state !== "unavailable"
            text: page.connected ? qsTr("Disconnect") : qsTr("Connect"); enabled: !page.busy
            onClicked: page.run([page.connected ? "down" : "up"])
        }
        SettingsLabel {
            visible: page.connected
            text: [qsTr("Adapter: %1").arg(page.info.device || ""),
                   (page.info.ipv4 || []).length ? qsTr("IPv4: %1").arg(page.info.ipv4.join(", ")) : "",
                   page.info.gateway4 ? qsTr("Gateway: %1").arg(page.info.gateway4) : "",
                   (page.info.ipv6 || []).length ? qsTr("IPv6: %1").arg(page.info.ipv6.join(", ")) : "",
                   page.info.gateway6 ? qsTr("IPv6 gateway: %1").arg(page.info.gateway6) : "",
                   (page.info.dns || []).length ? qsTr("DNS: %1").arg(page.info.dns.join(", ")) : ""].filter(function(s) { return s !== "" }).join("\n")
            color: backend.foreground; font.pixelSize: SettingsStyle.fontPx(14); wrapMode: Text.WrapAnywhere; Layout.fillWidth: true
        }
        SettingsButton {
            objectName: "ethernetMac"
            visible: page.present && (page.info.mac || "") !== ""
            flat: true
            text: page.showMac ? qsTr("Hardware address: %1").arg(page.info.mac) : qsTr("Show hardware address")
            onClicked: page.showMac = !page.showMac
        }

        SettingsLabel { visible: page.present; text: qsTr("IPv4"); font.weight: Font.DemiBold; color: backend.foreground; Layout.topMargin: 8 }
        Flow {
            visible: page.present; Layout.fillWidth: true; spacing: 8
            SettingsButton { text: qsTr("Automatic (DHCP)"); highlighted: page.method4 === "auto"; enabled: !page.busy; onClicked: page.method4 = "auto" }
            SettingsButton { text: qsTr("Manual"); highlighted: page.method4 === "manual"; enabled: !page.busy; onClicked: page.method4 = "manual" }
        }
        SettingsLabel {
            visible: page.present && !page.editable4; Layout.fillWidth: true; wrapMode: Text.Wrap
            text: qsTr("Set elsewhere: %1. Pick Automatic or Manual to change it here.").arg(page.methodName(page.method4))
            color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13)
        }
        SettingsTextField { id: addr4; visible: page.present && page.method4 === "manual"; Layout.fillWidth: true; placeholderText: qsTr("Address/prefix, e.g. 192.168.1.20/24"); inputMethodHints: Qt.ImhNoPredictiveText }
        SettingsTextField { id: gw4; visible: page.present && page.method4 === "manual"; Layout.fillWidth: true; placeholderText: qsTr("Gateway (optional)"); inputMethodHints: Qt.ImhNoPredictiveText }
        SettingsTextField { id: dns4; visible: page.present && page.method4 === "manual"; Layout.fillWidth: true; placeholderText: qsTr("DNS servers, comma separated (optional)"); inputMethodHints: Qt.ImhNoPredictiveText }
        SettingsButton {
            visible: page.present; text: qsTr("Apply IPv4"); enabled: !page.busy && page.editable4
            onClicked: page.run(page.method4 === "auto" ? ["ipv4", "auto"]
                                                       : ["ipv4", "manual", page.orNone(addr4.text), page.orNone(gw4.text), page.orNone(dns4.text)])
        }

        SettingsLabel { visible: page.present; text: qsTr("IPv6"); font.weight: Font.DemiBold; color: backend.foreground; Layout.topMargin: 8 }
        Flow {
            visible: page.present; Layout.fillWidth: true; spacing: 8
            SettingsButton { text: qsTr("Automatic"); highlighted: page.method6 === "auto"; enabled: !page.busy; onClicked: page.method6 = "auto" }
            SettingsButton { text: qsTr("Manual"); highlighted: page.method6 === "manual"; enabled: !page.busy; onClicked: page.method6 = "manual" }
            SettingsButton { text: qsTr("Disabled"); highlighted: page.method6 === "disabled"; enabled: !page.busy; onClicked: page.method6 = "disabled" }
        }
        SettingsLabel {
            visible: page.present && !page.editable6; Layout.fillWidth: true; wrapMode: Text.Wrap
            text: qsTr("Set elsewhere: %1. Pick a method above to change it here.").arg(page.methodName(page.method6))
            color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13)
        }
        SettingsTextField { id: addr6; visible: page.present && page.method6 === "manual"; Layout.fillWidth: true; placeholderText: qsTr("Address/prefix, e.g. fd00::20/64"); inputMethodHints: Qt.ImhNoPredictiveText }
        SettingsTextField { id: gw6; visible: page.present && page.method6 === "manual"; Layout.fillWidth: true; placeholderText: qsTr("Gateway (optional)"); inputMethodHints: Qt.ImhNoPredictiveText }
        SettingsTextField { id: dns6; visible: page.present && page.method6 === "manual"; Layout.fillWidth: true; placeholderText: qsTr("DNS servers, comma separated (optional)"); inputMethodHints: Qt.ImhNoPredictiveText }
        SettingsButton {
            visible: page.present; text: qsTr("Apply IPv6"); enabled: !page.busy && page.editable6
            onClicked: page.run(page.method6 !== "manual" ? ["ipv6", page.method6]
                                                         : ["ipv6", "manual", page.orNone(addr6.text), page.orNone(gw6.text), page.orNone(dns6.text)])
        }

        SettingsLabel { visible: page.present; text: qsTr("MTU"); font.weight: Font.DemiBold; color: backend.foreground; Layout.topMargin: 8 }
        RowLayout {
            visible: page.present; Layout.fillWidth: true; spacing: 8
            SettingsTextField { id: mtu; Layout.fillWidth: true; placeholderText: qsTr("Automatic"); inputMethodHints: Qt.ImhDigitsOnly; validator: IntValidator { bottom: 0; top: 9000 } }
            SettingsButton { text: qsTr("Apply"); enabled: !page.busy; onClicked: page.run(["mtu", mtu.text.trim() === "" ? "0" : mtu.text.trim()]) }
        }

        SettingsLabel { visible: page.present; text: qsTr("Metered connection"); font.weight: Font.DemiBold; color: backend.foreground; Layout.topMargin: 8 }
        Flow {
            visible: page.present; Layout.fillWidth: true; spacing: 8
            Repeater {
                model: [{ v: "auto", t: qsTr("Automatic") }, { v: "yes", t: qsTr("Metered") }, { v: "no", t: qsTr("Not metered") }]
                delegate: SettingsButton {
                    required property var modelData
                    text: modelData.t; highlighted: page.info.metered === modelData.v; enabled: !page.busy
                    onClicked: page.run(["metered", modelData.v])
                }
            }
        }
        SettingsLabel { text: page.error !== "" ? page.error : page.status; visible: text !== ""; color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13); wrapMode: Text.Wrap; Layout.fillWidth: true }
    }
}
