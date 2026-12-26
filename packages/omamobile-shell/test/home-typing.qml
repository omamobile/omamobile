// SPDX-License-Identifier: MIT
import QtQuick
import "home" as Home

// The real HomeSheets.qml over a stand-in home that keeps what Save hands it
// (test/home-typing).
Item {
  id: root
  width: 480; height: 1000

  function open(which, type, config) {
    home.sheet = ""
    home.saved = ""
    home.created = ""
    home.createText = ""
    home.layout = { home: 0, grid: { columns: 4, rows: 6 }, pages: [{ items: [{ id: "w1", kind: "widget", type: type, config: JSON.parse(config) }] }] }
    home.sheet = which
  }

  QtObject {
    id: home
    objectName: "home"
    property string sheet: ""
    property string settingsId: "w1"
    property color foreground: "#c0caf5"
    property color dimForeground: "#7a82a8"
    property var layout: ({ pages: [] })
    property var userCatalog: ({ "demo": { name: "Demo", schema: [{ key: "city", type: "string", label: "City", description: "" }] } })
    property var userScan: ({ ok: true, widgets: [] })
    property string createMode: "create"
    property string createTarget: ""
    property string createText: ""
    property string createError: ""
    property bool helperBusy: false
    property string saved: ""
    property string created: ""
    function userCard(id) { return { state: "ok", message: "" } }
    function setConfig(id, patch) { saved = JSON.stringify(patch) }
    function createWidgetNow(text) { created = text }
  }
  function back() { sheets.back() }
  Home.HomeSheets { id: sheets; anchors.fill: parent; home: home }
}
