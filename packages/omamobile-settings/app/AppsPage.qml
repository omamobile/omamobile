// SPDX-License-Identifier: MIT
// Apps: the apps the app drawer shows (the same desktop entries and filters), and one app's detail: its package,
// version and installed size from pacman and Open, then Manage (appmgr.sh): Stop for this session, and Uninstall, a
// question in the middle of the screen: what gets removed (pacman's own dry run), confirm, the owner's PIN (polkit), then
// the result with the reinstall command. The list loads only when this page opens: the saved list shows at once, a fresh
// scan (nice 10, idle I/O) replaces it.
import QtQuick
import QtQuick.Layouts
import "."
ColumnLayout {
    id: page
    objectName: "appsPage"
    spacing: 12
    property var apps: []
    property bool scanning: true
    property bool freshOk: false         // the fresh scan answered with a list (a saved list arriving later is then ignored)
    property string status: qsTr("Reading the installed apps...")
    property int listReq: -1
    property int cachedReq: -1
    property var app: null               // the open app's list entry, null for the list
    property var info: ({})
    property bool infoBusy: false
    property string infoStatus: ""
    property int infoReq: -1
    property int openReq: -1
    property bool partial: false
    property var mgr: ({})               // appmgr.sh state for the open app
    property bool mgrBusy: false
    property string mgrStatus: ""
    property int mgrReq: -1
    property int actReq: -1
    property string wizard: ""           // "" | "confirm" | "removing" | "done" | "failed"
    property var asked: ({})              // mgr as it was when the question opened: what is shown is what is sent
    property string doneText: ""         // the result: how to install it again, or why it was not removed
    onWizardChanged: if (wizard !== "") question.open(); else question.close()
    readonly property bool canGoBack: app !== null
    function goBack() {
        if (wizard === "removing") return
        if (wizard !== "") {
            const gone = wizard === "done", failed = wizard === "failed"
            wizard = ""; doneText = ""
            if (failed) loadMgr()
            if (!gone) return
            listReq = actions.run("apps", ["list"])
        }
        app = null; info = ({}); infoStatus = ""; infoReq = -1; openReq = -1; resetMgr()
    }
    function resetMgr() { mgr = ({}); mgrBusy = false; mgrStatus = ""; mgrReq = -1; actReq = -1 }
    function refreshMgr() {
        if (!app || app.open === false || wizard !== "" || mgrReq !== -1 || actReq !== -1) return
        mgrStatus = ""   // "Stopped." may not be true any more
        loadMgr()
    }
    function loadMgr() { mgrBusy = true; mgrReq = actions.run("appmgr", ["state", app.id]) }
    function iconSource(name) {
        const n = String(name || "")
        // encodeURI leaves # and ? alone, and a URL would cut the path there
        if (n.charAt(0) === "/") return "file://" + encodeURI(n).replace(/#/g, "%23").replace(/\?/g, "%3F")
        // a theme name is one path segment of the image URL: encoded, so # ? / % stay in the name (the provider decodes it)
        return "image://appicon/" + encodeURIComponent(n === "" ? "application-x-executable" : n)
    }
    function showApp(entry) {
        // a late answer for the previous app (its info, open or stop) must not land on this one
        app = entry; info = ({}); infoStatus = ""; infoBusy = false; infoReq = -1; openReq = -1
        resetMgr(); wizard = ""; doneText = ""
        if (entry.open === false) { infoStatus = qsTr("Settings cannot show or open this app: its ID (%1) has characters Settings does not accept. Open it from the app drawer.").arg(entry.id); return }
        infoBusy = true
        infoReq = actions.run("apps", ["info", entry.id])
        loadMgr()
    }
    function applyList(r, fresh) {
        if (fresh) scanning = false
        if (r.error) { if (fresh) status = apps.length ? "" : r.error; return }
        // r.apps arrives as a converted list, not always a JS Array: copy it
        const list = r.apps
        if (!list || typeof list.length !== "number") { if (fresh) status = apps.length ? "" : qsTr("Settings could not read the installed apps."); return }
        if (!fresh && freshOk) return
        if (fresh) freshOk = true
        const next = []
        for (let i = 0; i < list.length; i++) if (list[i] && list[i].id) next.push(list[i])
        // the same list again (the usual case after the saved one): keep the view where it is
        if (JSON.stringify(next) !== JSON.stringify(apps)) apps = next
        if (fresh || !freshOk) partial = r.partial === true
        status = next.length ? "" : qsTr("No apps found.")
    }
    // back from the app itself (Open, then return here): what runs may have changed
    Connections {
        target: Qt.application
        function onStateChanged() {
            if (Qt.application.state === Qt.ApplicationActive) page.refreshMgr()
        }
    }
    Connections {
        target: actions
        function onFinished(tool, r, id) {
            if (tool === "appmgr") {
                if (id === page.mgrReq) { page.mgrBusy = false; page.mgrReq = -1; if (r.error) page.mgrStatus = r.error; else page.mgr = r }
                else if (id === page.actReq) {
                    page.actReq = -1
                    if (page.wizard === "removing") {
                        page.doneText = r.error ? r.error : [r.warning || "", r.reinstall ? qsTr("To install it again from a terminal: %1").arg(r.reinstall) : ""].filter(t => t !== "").join("\n\n")
                        page.wizard = r.error ? "failed" : "done"
                    } else {
                        page.mgrStatus = r.error ? r.error : r.stopped ? qsTr("Stopped.") : ""
                        page.loadMgr()
                    }
                }
                return
            }
            if (tool !== "apps") return
            if (id === page.listReq) page.applyList(r, true)
            else if (id === page.cachedReq) page.applyList(r, false)
            else if (id === page.infoReq) {
                page.infoBusy = false
                if (r.error) page.infoStatus = r.error
                else page.info = r
            } else if (id === page.openReq) {
                page.infoStatus = r.error ? r.error : qsTr("Opening %1...").arg(page.app ? page.app.name : "")
            }
        }
    }
    Component.onCompleted: { cachedReq = actions.run("apps", ["cached"]); listReq = actions.run("apps", ["list"]) }

    // Uninstall: exactly what goes, the PIN, then the result
    SettingsQuestion {
        id: question
        objectName: "uninstallQuestion"
        readonly property bool isPackage: page.asked.kind === "package"
        readonly property string appName: page.app ? page.app.name : ""
        title: page.wizard === "done" ? qsTr("%1 is uninstalled").arg(appName)
             : page.wizard === "failed" ? qsTr("%1 was not uninstalled").arg(appName)
             : page.wizard === "removing" ? qsTr("Uninstalling %1...").arg(appName) : qsTr("Uninstall %1?").arg(appName)
        showButtons: page.wizard !== "removing"
        onBackRequested: page.goBack()
        component Say: SettingsLabel { color: SettingsStyle.foreground; font.pixelSize: SettingsStyle.fontPx(18); wrapMode: Text.Wrap; Layout.fillWidth: true }
        Say {
            visible: page.wizard === "confirm"
            text: question.isPackage ? qsTr("These packages will be removed from the phone:")
                  : page.asked.kind === "webapp" ? qsTr("The web app's launcher and icon will be removed. Its data in the browser stays.")
                  : page.asked.kind === "tui" ? qsTr("The terminal app's launcher and icon will be removed. The program itself stays.")
                  : qsTr("The launcher file in your folder will be deleted. This cannot be undone.")
        }
        Repeater {
            model: page.wizard === "confirm" ? (page.asked.targets || []) : []
            delegate: Say {
                required property var modelData
                text: "• " + modelData.name + " " + modelData.version
                font.weight: Font.DemiBold; wrapMode: Text.Wrap
            }
        }
        Say {
            visible: page.wizard === "confirm" && (page.asked.optional_for || "") !== ""
            text: qsTr("Optional for: %1. Those keep working, without what this app added to them.").arg(page.asked.optional_for)
        }
        Say {
            visible: page.wizard === "confirm" && (page.asked.reinstall || "") !== ""
            text: qsTr("To install it again later: %1").arg(page.asked.reinstall); wrapMode: Text.Wrap
        }
        Say { visible: page.wizard === "confirm" && question.isPackage; text: qsTr("Your PIN is needed for this.") }
        Say {
            objectName: "removingText"
            visible: page.wizard === "removing"
            text: question.isPackage ? qsTr("Enter your PIN within 25 seconds. Without it nothing is removed.") : qsTr("One moment.")
        }
        Say { objectName: "doneText"; visible: (page.wizard === "done" || page.wizard === "failed") && page.doneText !== ""; text: page.doneText; wrapMode: Text.Wrap }
        buttons: [
            SettingsButton {
                objectName: "cancelUninstall"
                visible: page.wizard === "confirm"
                text: qsTr("Cancel"); font.pixelSize: SettingsStyle.fontPx(18); topPadding: 16; bottomPadding: 16
                Layout.fillWidth: true
                onClicked: page.goBack()
            },
            SettingsButton {
                objectName: "confirmUninstall"
                visible: page.wizard === "confirm"
                text: qsTr("Uninstall"); font.pixelSize: SettingsStyle.fontPx(18); topPadding: 16; bottomPadding: 16
                Layout.fillWidth: true
                onClicked: { page.wizard = "removing"; page.actReq = actions.run("appmgr", ["remove", page.app.id, page.asked.hash || "0"]) }
            },
            SettingsButton {
                objectName: "closeUninstall"
                visible: page.wizard === "done" || page.wizard === "failed"
                text: page.wizard === "done" ? qsTr("Back to apps") : qsTr("OK"); font.pixelSize: SettingsStyle.fontPx(18); topPadding: 16; bottomPadding: 16
                Layout.fillWidth: true
                onClicked: page.goBack()
            }
        ]
    }

    // the list
    ListView {
        id: list
        objectName: "appsList"
        visible: page.app === null
        Layout.fillWidth: true; Layout.fillHeight: true
        clip: true; boundsBehavior: Flickable.StopAtBounds
        cacheBuffer: 0
        model: page.apps
        delegate: SettingsItemDelegate {
            required property var modelData
            width: list.width
            onClicked: page.showApp(modelData)
            contentItem: RowLayout {
                spacing: 12
                Image {
                    source: page.iconSource(modelData.icon)
                    sourceSize.width: 40; sourceSize.height: 40
                    Layout.preferredWidth: 40; Layout.preferredHeight: 40
                    fillMode: Image.PreserveAspectFit; cache: true
                }
                SettingsLabel { text: modelData.name; color: backend.foreground; elide: Text.ElideRight; Layout.fillWidth: true }
            }
        }
        header: SettingsLabel {
            width: list.width; bottomPadding: 8
            text: page.apps.length > 0 ? qsTr("Apps in the app drawer: %1").arg(page.apps.length) + (page.scanning ? qsTr(" (checking for changes...)") : "") + (page.partial ? "\n" + qsTr("The list may be incomplete: there are more apps than Settings can show.") : "") : ""
            color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13); wrapMode: Text.Wrap
        }
        footer: SettingsLabel {
            width: list.width; topPadding: 12
            text: qsTr("Default apps and app permissions are not in Settings yet.")
            color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13); wrapMode: Text.Wrap
        }
    }
    SettingsLabel {
        objectName: "appsStatus"
        visible: page.app === null && page.status !== ""
        text: page.status; color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13); wrapMode: Text.Wrap; Layout.fillWidth: true
    }

    // one app
    Flickable {
        visible: page.app !== null
        Layout.fillWidth: true; Layout.fillHeight: true
        contentWidth: width; contentHeight: detail.implicitHeight; clip: true
        boundsBehavior: Flickable.StopAtBounds
        ColumnLayout {
            id: detail
            width: parent.width
            spacing: 10
            RowLayout {
                spacing: 14
                Image {
                    source: page.app ? page.iconSource(page.app.icon) : ""
                    sourceSize.width: 64; sourceSize.height: 64
                    Layout.preferredWidth: 64; Layout.preferredHeight: 64
                    fillMode: Image.PreserveAspectFit
                }
                SettingsLabel {
                    text: page.app ? page.app.name : ""
                    color: backend.foreground; font.pixelSize: SettingsStyle.fontPx(20); font.weight: Font.DemiBold
                    wrapMode: Text.Wrap; Layout.fillWidth: true
                }
            }
            SettingsButton {
                objectName: "openApp"
                text: qsTr("Open")
                enabled: page.app !== null && page.app.open !== false
                Layout.fillWidth: true
                onClicked: { page.infoStatus = ""; page.openReq = actions.run("apps", ["open", page.app.id]) }
            }
            SettingsLabel { visible: page.infoBusy; text: qsTr("Asking pacman..."); color: backend.muted; Layout.fillWidth: true }
            Repeater {
                model: page.infoBusy || page.info.id === undefined ? [] : [
                    { label: qsTr("Package"), value: page.info.package === null ? qsTr("Not from a pacman package") : page.info.package },
                    { label: qsTr("Version"), value: page.info.version },
                    { label: qsTr("Installed size"), value: page.info.size },
                    { label: qsTr("App ID"), value: page.info.id },
                    { label: qsTr("Desktop entry"), value: page.info.path }
                ]
                delegate: ColumnLayout {
                    required property var modelData
                    visible: modelData.value !== null && modelData.value !== undefined && modelData.value !== ""
                    Layout.fillWidth: true; spacing: 2
                    SettingsLabel { text: modelData.label; color: backend.foreground; Layout.fillWidth: true }
                    SettingsLabel { text: String(modelData.value); color: backend.muted; wrapMode: Text.WrapAnywhere; Layout.fillWidth: true }
                }
            }
            // Manage: stop, uninstall
            ColumnLayout {
                objectName: "appManage"
                visible: page.mgr.id !== undefined
                Layout.fillWidth: true; spacing: 8
                SettingsButton {
                    objectName: "stopApp"
                    text: qsTr("Stop for this session")
                    enabled: (page.mgr.units || []).length > 0 && !page.mgrBusy && page.actReq === -1
                    Layout.fillWidth: true
                    onClicked: { page.mgrStatus = ""; page.actReq = actions.run("appmgr", ["stop", page.app.id]) }
                }
                SettingsLabel {
                    visible: (page.mgr.units || []).length === 0 && page.mgrStatus === ""
                    text: qsTr("Not running in its own unit (or not running): nothing to stop.")
                    color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13); wrapMode: Text.Wrap; Layout.fillWidth: true
                }
                SettingsButton {
                    objectName: "uninstallApp"
                    text: qsTr("Uninstall...")
                    enabled: page.mgr.removable === true && !page.mgrBusy && page.actReq === -1
                    Layout.fillWidth: true
                    onClicked: { page.mgrStatus = ""; page.asked = page.mgr; page.wizard = "confirm" }
                }
                SettingsLabel {
                    visible: page.mgr.removable !== true && page.mgr.why !== ""
                    text: qsTr("Cannot be uninstalled: %1").arg(page.mgr.why)
                    color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13); wrapMode: Text.Wrap; Layout.fillWidth: true
                }
            }
            SettingsLabel { visible: page.mgrBusy; text: qsTr("Checking what can be done..."); color: backend.muted; Layout.fillWidth: true }
            SettingsLabel { objectName: "mgrStatus"; visible: page.mgrStatus !== ""; text: page.mgrStatus; color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13); wrapMode: Text.Wrap; Layout.fillWidth: true }
            SettingsLabel { visible: page.infoStatus !== ""; text: page.infoStatus; color: backend.muted; font.pixelSize: SettingsStyle.fontPx(13); wrapMode: Text.Wrap; Layout.fillWidth: true }
        }
    }
}
