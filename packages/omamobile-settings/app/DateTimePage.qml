// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."
Flickable {
    id: page
    // The list takes the room that is left. Where there is none (the phone on its side) the page itself scrolls.
    contentWidth: width; contentHeight: Math.max(height, column.implicitHeight)
    interactive: contentHeight > height
    boundsBehavior: Flickable.StopAtBounds
    clip: true
    // shown only while the page moves, and no finger can catch it
    ScrollBar.vertical: SettingsScrollBar { objectName: "pageBar"; interactive: false; opacity: active ? 0.65 : 0 }
    // On its side with the keyboard up the page scrolls during a search too: the field must be in view
    onSearchingChanged: if (searching) contentY = 0
    property bool available: false
    property bool ntp: false
    property bool canNtp: false
    property bool synced: false
    property string timezone: ""
    property string clock: ""
    property string offset: ""
    property string status: qsTr("Reading the clock...")
    property string setStatus: ""    // the result of the last change (waiting, done, refused); reads and searches never touch it
    property string listStatus: ""   // what the last search said; the clock's reads never touch it
    // While a zone is searched the clock and the automatic time make room for the list: with the on-screen keyboard up there is no room for
    // more. It stays so until Back or a change that worked, since a tap on a zone takes the focus from the field.
    property bool searching: false
    readonly property bool canGoBack: searching
    function goBack() { searching = false; field.text = ""; field.focus = false; Qt.inputMethod.hide() }
    property int setsPending: 0   // set calls that may be waiting for the administrator password
    property int loads: 0         // reads (clock, zone list) in flight
    readonly property bool changing: setsPending > 0   // the controls wait for a change only: the clock is read every 5 s
    readonly property bool busy: changing || loads > 0
    property bool needSearch: false
    property var zones: []        // the same entries as zoneModel, for the tests
    property bool more: false
    property int total: 0
    property string term: ""
    property bool listWanted: true   // no list yet, or its last read failed: the next clock read asks again
    property int searchOffset: 0
    property bool everGood: false // a read has succeeded: later failed reads keep the last values
    property int getGen: 0        // a clock read older than the last set's answer is dropped
    property var kinds: ({})     // request id -> "get<generation>", "set" or "zones<generation>:<offset>"
    property int zonesGen: 0     // a zones answer for an older search is dropped
    property int zonesDone: 0    // the last search that has been answered
    readonly property bool listSettled: zonesDone === zonesGen && !debounce.running   // the list shown belongs to the text typed
    function request(kind, args) {
        const id = actions.run("datetime", args)
        kinds[id] = kind
        if (kind === "set") setsPending++; else loads++
        return id
    }
    function refresh() { if (!busy) request("get" + getGen, ["get"]) }
    // Zone names carry / and _, which the runner does not pass, and it passes only ASCII: the query is folded to
    // lowercase letters and digits here (Sao -> sao, Zürich -> zurich), at most 64 of them, sent as words of 16.
    function word(text) {
        const map = { "ß": "ss", "æ": "ae", "œ": "oe", "ø": "o", "ł": "l", "đ": "d", "ð": "d", "þ": "th", "ı": "i" }
        return text.toLowerCase().replace(/[ßæœøłđðþı]/g, c => map[c]).normalize("NFD").replace(/[^a-z0-9]/g, "").substring(0, 64)
    }
    function words(text) { const w = word(text); const out = []; for (let i = 0; i < w.length; i += 16) out.push(w.substring(i, i + 16)); return out }
    function search(offset) {
        zonesGen++
        searchOffset = offset
        const w = word(term)
        request("zones" + zonesGen + ":" + offset, w === "" ? ["list", String(offset)] : ["find", String(offset)].concat(words(term)))
    }
    function setZone(z) {
        setStatus = qsTr("Waiting for the password…")
        request("set", ["timezone", String(z.i), String(z.c)])
    }
    function apply(r, kind) {
        const isSet = kind === "set"
        const isGet = kind.indexOf("get") === 0
        if (isSet) setsPending = Math.max(0, setsPending - 1); else loads = Math.max(0, loads - 1)
        const isZones = kind.indexOf("zones") === 0
        let parts = []
        if (isZones) {
            parts = kind.substring(5).split(":")
            if (Number(parts[0]) !== zonesGen) return   // an older search: the newer one still runs
        }
        if (isSet) getGen++    // a read sent before this answer must not overwrite it
        else if (isGet && Number(kind.substring(3)) !== getGen) return
        // while a set waits for the password its own answer carries the state; a read that ended meanwhile is dropped
        if (!isSet && setsPending > 0) { if (isZones) needSearch = true; return }
        if (isZones) zonesDone = zonesGen
        if (isSet && needSearch) { needSearch = false; search(searchOffset) }   // a search dropped while the set waited runs after any set answer
        if (isSet) setStatus = r.error ? r.error : qsTr("Done.")
        if (r.error) {
            if (isZones) {
                listStatus = r.error
                if (Number(parts[1]) === 0) { listWanted = true; more = false }   // "Show more" would add to another search's list
            } else if (!isSet) status = r.error
            return
        }
        if (isSet && searching) goBack()
        if (isZones) {
            if (r.zones === undefined) return
            const first = Number(parts[1]) === 0
            listWanted = false
            if (first) zoneModel.clear()
            for (const z of r.zones) zoneModel.append({ i: z.i, name: z.name, c: String(z.c) })   // appended: the list keeps its position
            zones = first ? r.zones : zones.concat(r.zones)
            more = r.more === true; total = r.total || 0
            listStatus = total === 0 ? qsTr("No time zone matches.")
                     : (term !== "" && word(term) === "" ? qsTr("Search needs Latin letters or digits, as in Europe/Berlin. Showing all zones.") : "")
            return
        }
        if (r.available !== true) {
            // only a first read can say that the page is unavailable; a failed read later keeps the last values
            if (everGood) { status = qsTr("The clock could not be read just now. Showing the last values."); return }
            available = false
            status = qsTr("This phone's clock settings cannot be read.")
            return
        }
        available = true; everGood = true
        ntp = r.ntp === true; canNtp = r.canNtp === true; synced = r.synced === true
        timezone = r.timezone || ""; clock = r.time || ""; offset = r.offset || ""
        status = ""
        if (isGet && listWanted && listSettled) search(0)   // the first read opens the list
    }
    Connections {
        target: actions
        function onFinished(tool, r, id) {
            if (tool !== "datetime" || page.kinds[id] === undefined) return
            const kind = page.kinds[id]
            delete page.kinds[id]
            page.apply(r, kind)
        }
    }
    Component.onCompleted: request("get" + getGen, ["get"])
    // The page exists only while it is shown (the Loader); the clock (hours and minutes) is read every 5 s, not while
    // a set waits for the password or the app is in the background.
    Timer {
        interval: 5000; repeat: true
        running: page.visible && !page.changing && Qt.application.state === Qt.ApplicationActive
        onTriggered: page.refresh()
    }
    Timer { id: debounce; interval: 250; onTriggered: page.search(0) }
    ListModel { id: zoneModel; objectName: "zoneModel" }

    ColumnLayout {
        id: column
        width: page.width; height: page.contentHeight
        spacing: 14

        SettingsLabel {
            visible: page.status !== ""; text: page.status
            color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13); wrapMode: Text.Wrap; Layout.fillWidth: true
        }

        SettingsLabel {
            objectName: "clockLabel"
            visible: page.available && !page.searching
            text: page.clock + (page.offset !== "" ? "  (UTC" + page.offset.substring(0, 3) + ":" + page.offset.substring(3) + ")" : "")
            font.pixelSize: SettingsStyle.fontPx(20); font.weight: Font.DemiBold; color: backend.foreground; wrapMode: Text.Wrap; Layout.fillWidth: true
        }
        SettingsLabel { visible: page.available && !page.searching; text: qsTr("Automatic time"); font.weight: Font.DemiBold; color: backend.foreground; Layout.fillWidth: true }
        RowLayout {
            visible: page.available && !page.searching
            Layout.fillWidth: true; spacing: 8
            SettingsButton {
                objectName: "automaticOn"
                text: qsTr("On"); highlighted: page.ntp; enabled: !page.changing && page.canNtp
                onClicked: if (!page.ntp) { page.setStatus = qsTr("Waiting for the password…"); page.request("set", ["ntp", "on"]) }
            }
            SettingsButton {
                text: qsTr("Off"); highlighted: !page.ntp; enabled: !page.changing && page.canNtp
                onClicked: if (page.ntp) { page.setStatus = qsTr("Waiting for the password…"); page.request("set", ["ntp", "off"]) }
            }
        }
        SettingsLabel {
            visible: page.available && !page.searching
            text: !page.canNtp ? qsTr("No time synchronization service is installed.")
                  : page.ntp ? (page.synced ? qsTr("The clock is synchronized from the network.") : qsTr("Waiting for the network to set the clock."))
                  : qsTr("The clock is not set from the network.")
            color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13); wrapMode: Text.Wrap; Layout.fillWidth: true
        }
        SettingsLabel {
            visible: page.available
            text: qsTr("Time zone: %1").arg(page.timezone)
            font.weight: Font.DemiBold; color: backend.foreground; wrapMode: Text.Wrap; Layout.fillWidth: true; Layout.topMargin: 8
        }
        SettingsTextField {
            id: field
            objectName: "zoneField"
            visible: page.available
            placeholderText: qsTr("Search time zones, e.g. Berlin")
            Layout.fillWidth: true
            enabled: !page.changing
            onTextChanged: { page.term = text; if (text !== "") page.setStatus = ""; debounce.restart() }
            onActiveFocusChanged: if (activeFocus) page.searching = true
            onAccepted: Qt.inputMethod.hide()
        }
        SettingsLabel {
            visible: page.setStatus !== ""; text: page.setStatus
            color: backend.foreground; font.pixelSize: SettingsStyle.fontPx(13); wrapMode: Text.Wrap; Layout.fillWidth: true
        }
        SettingsLabel {
            visible: page.available && page.listStatus !== ""; text: page.listStatus
            color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13); wrapMode: Text.Wrap; Layout.fillWidth: true
        }
        // It stops at its ends, so that a drag there scrolls the page instead
        ListView {
            id: list
            objectName: "zoneList"
            visible: page.available
            Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: 120
            clip: true; spacing: 6
            boundsBehavior: Flickable.StopAtBounds
            onMovementStarted: Qt.inputMethod.hide()
            model: zoneModel
            delegate: SettingsButton {
                required property int i
                required property string name
                required property string c
                width: ListView.view.width
                text: name; highlighted: name === page.timezone; enabled: !page.changing
                onClicked: page.setZone({ i: i, c: c })
            }
            footer: SettingsButton {
                objectName: "showMore"
                visible: page.more; width: ListView.view.width; height: visible ? implicitHeight : 0; enabled: !page.changing && page.listSettled
                text: qsTr("Show more"); onClicked: page.search(page.zones.length)
            }
        }
    }
}
