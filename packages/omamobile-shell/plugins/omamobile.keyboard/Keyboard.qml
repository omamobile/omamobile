// SPDX-License-Identifier: MIT
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import "KeyboardModel.js" as KeyboardModel

// The on-screen keyboard's show and hide calls, for the rest of the shell:
// squeekboard's sm.puri.OSK0 SetVisible, with its visibility from
// bin/omamobile-osk-watch (squeekboard's Visible on the session bus).
//
// It draws nothing. The controls live on the home pill (omamobile.launcher):
// while the keyboard is up over an app, the pill sits in a strip of its own
// under the keyboard, and a double tap on the pill shows or hides it (since
// 0.2.61 the strip is just the pill, as on Android). The launcher reaches
// these through IPC (`hideKeyboard`, `toggleKeyboard`), as plugins reach each
// other here.
//
// This plugin used to draw a floating "hide keyboard" button just above the
// keyboard's top-left corner (a layer-shell window, bottom-left, normal
// exclusion). Wherever it sat, it covered something in the app: at the right,
// Send and Next; at the left, a terminal's input line. The strip under the
// keyboard covers nothing. (A hide key inside squeekboard's layouts would
// cover nothing either, but the text layouts are squeekboard's own, one per
// language; overriding them means carrying and updating copies of all of
// them.) Since 0.2.61 the US English and terminal layouts we carry
// (squeekboard/keyboards/) have a Hide key in their action row, which
// hypr/phone.lua binds to hideKeyboard; other languages have the double tap.
//
// The one thing it draws, only when asked: the language sheet (since 0.2.65).
// squeekboard's globe key opened squeekboard's own GTK popover, mouse-sized,
// sticking out above the keyboard's surface where taps didn't land. Every
// layout we carry now sends XF86MediaLanguageMenu from the globe instead
// (squeekboard/generate), and hypr/phone.lua binds it to `languages` here: a
// bottom sheet (LanguageWindow.qml, LanguageSheet.qml) with a row per
// language. bin/omamobile-keyboard-languages lists and switches them through
// org.gnome.desktop.input-sources, as squeekboard's popover does.
Item {
  id: root

  // Injected by the host.
  property var shell: null
  property var manifest: null

  // Nothing to summon: it follows the keyboard.
  function open(payloadJson) {
    Qt.callLater(function() {
      if (root.shell && typeof root.shell.hide === "function") root.shell.hide((root.manifest && root.manifest.id) || "omamobile.keyboard")
    })
  }
  function close() {}

  // `shell call omamobile.keyboard state ''`
  function state() {
    return JSON.stringify({ keyboard: oskOpen, watcher: oskWatch.running, shownByHand: shownByHand, home: homeOnScreen,
                            languages: languagesOpen, listing: listing })
  }

  // ------------------------------------------------------- the language sheet

  // `shell call omamobile.keyboard languages ''`: the keyboard's globe key
  // (hypr/phone.lua). Opens once the list is read, so the sheet comes up
  // with its rows; a second call while it is open closes it.
  function languages() {
    if (languagesOpen) { closeLanguages(); return "closing" }
    languagesWanted = true
    refreshLanguages()
    return "opening"
  }
  // `shell call omamobile.keyboard closeLanguages ''`
  function closeLanguages() {
    languagesWanted = false
    languagesOpen = false
    return "ok"
  }
  // `shell call omamobile.keyboard pickLanguage 'de'`: switch (adding it when
  // it isn't on the list) and close.
  function pickLanguage(name) {
    var n = String(name || "")
    if (n === "") return "no layout"
    change(["set", n], false)
    closeLanguages()
    return "ok"
  }
  // `shell call omamobile.keyboard removeLanguage 'de'`: take it off the
  // list; the sheet stays open with the new list.
  function removeLanguage(name) {
    var n = String(name || "")
    if (n === "") return "no layout"
    change(["remove", n], true)
    return "ok"
  }

  property bool languagesWanted: false
  property bool languagesOpen: false
  property var listing: null
  property bool relistAfterChange: false

  function refreshLanguages() {
    if (!languagesList.running) languagesList.running = true
  }
  function change(args, relist) {
    if (languagesChange.running) return
    relistAfterChange = relist
    languagesChange.command = ["omamobile-keyboard-languages"].concat(args)
    languagesChange.running = true
  }

  Process {
    id: languagesList
    command: ["omamobile-keyboard-languages", "list"]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        root.listing = KeyboardModel.parseListing(text)
        if (!root.listing) console.warn("omamobile.keyboard: omamobile-keyboard-languages list gave no listing")
        if (root.languagesWanted) root.languagesOpen = true
      }
    }
  }

  Process {
    id: languagesChange
    onExited: function(code) {
      if (code !== 0) console.warn("omamobile.keyboard: " + languagesChange.command.join(" ") + " failed (" + code + ")")
      if (root.relistAfterChange && root.languagesOpen) root.refreshLanguages()
    }
  }

  // Back (omamobile.back's BackLink.js): the language sheet goes back a page
  // or closes. It sits on the keyboard, so it is asked before the keyboard.
  Loader {
    source: Qt.resolvedUrl("../omamobile.back/BackLinkClient.qml")
    onLoaded: {
      item.name = "keyboard languages"
      item.tier = "on-keyboard"
      item.handler = function() { if (!languageWindow.back()) root.closeLanguages() }
      item.active = Qt.binding(function() { return root.languagesOpen })
    }
  }

  LanguageWindow {
    id: languageWindow
    opened: root.languagesOpen
    listing: root.listing
    onPicked: function(name) { root.pickLanguage(name) }
    onRemoved: function(name) { root.removeLanguage(name) }
    onDismissed: root.closeLanguages()
  }

  // `shell call omamobile.keyboard hideKeyboard ''` / `showKeyboard ''` /
  // `toggleKeyboard ''` (not show/hide: the IPC command line takes `show`
  // for itself)
  function hideKeyboard() { setVisible(false); return "ok" }
  function showKeyboard() { setVisible(true); return "ok" }
  function toggleKeyboard() {
    var show = KeyboardModel.toggleTarget(oskOpen, lastRequest, Date.now() - lastRequestAt)
    setVisible(show)
    return show ? "showing" : "hiding"
  }

  // The last show or hide asked for, and when (KeyboardModel.toggleTarget).
  property var lastRequest: null
  property real lastRequestAt: 0

  function setVisible(visible) {
    lastRequest = visible
    lastRequestAt = Date.now()
    shownByHand = visible
    Quickshell.execDetached(["busctl", "--user", "call", "sm.puri.OSK0", "/sm/puri/OSK0",
                             "sm.puri.OSK0", "SetVisible", "b", visible ? "true" : "false"])
  }

  property bool oskOpen: false

  // Back puts the keyboard away before anything else, as on Android: while
  // it is up, the back gesture hides it and sends nothing to the app; the
  // next Back does what it would have done. Through squeekboard's own
  // SetVisible (hideKeyboard), never the screen-keyboard-enabled setting,
  // which turns the keyboard off. Without the watcher (oskOpen stays false)
  // Back goes on as before.
  Loader {
    source: Qt.resolvedUrl("../omamobile.back/BackLinkClient.qml")
    onLoaded: {
      item.name = "keyboard"
      item.tier = "keyboard"
      item.handler = function() { root.hideKeyboard() }
      item.active = Qt.binding(function() { return root.oskOpen })
    }
  }

  // A keyboard this plugin showed (KeyboardModel.js has why it matters) is
  // put away when the home screen comes up, as a text field's keyboard is.
  property bool shownByHand: false
  readonly property bool homeOnScreen: KeyboardModel.homeOnScreen(Hyprland.focusedWorkspace)
  function checkHome() {
    if (!KeyboardModel.shouldHide(shownByHand, oskOpen, homeOnScreen)) return
    console.log("omamobile.keyboard: home screen up, hiding the keyboard shown by hand")
    setVisible(false)
  }
  onOskOpenChanged: {
    // It went away by itself, or a field on the home screen (the drawer's
    // search) has just shown it: nothing is left over.
    leftOver.stop()
    shownByHand = KeyboardModel.shownByHandAfter(shownByHand, oskOpen)
    checkHome()
  }
  onHomeOnScreenChanged: {
    checkHome()
    if (KeyboardModel.mayBeLeftOver(oskOpen, homeOnScreen)) leftOver.restart()
    else leftOver.stop()
  }

  // A text field's keyboard that was up on the way home and is still up a
  // moment later (KeyboardModel.js): put it away.
  Timer {
    id: leftOver
    interval: KeyboardModel.LEFT_OVER_MS
    onTriggered: {
      if (!KeyboardModel.mayBeLeftOver(root.oskOpen, root.homeOnScreen)) return
      console.log("omamobile.keyboard: home screen up, hiding the keyboard an app left open")
      root.leftOpenWindows = KeyboardModel.windowsOn(Hyprland.workspaces, root.lastAppWorkspace)
      root.leftOpenOn = KeyboardModel.leftOpenOn(root.lastAppWorkspace, root.workspaceId, root.leftOpenWindows)
      root.setVisible(false)
    }
  }

  // The app whose keyboard that was never saw its field lose focus, so going
  // back to it brings no keyboard by itself: show it again there, once. As
  // squeekboard's own, not by hand, so the next way home does the same.
  readonly property int workspaceId: Hyprland.focusedWorkspace ? Hyprland.focusedWorkspace.id : 0
  // In one binding, not from homeOnScreen: that one updates after workspaceId,
  // and home would pass for an app in between.
  readonly property int appWorkspace: !Hyprland.focusedWorkspace || KeyboardModel.homeOnScreen(Hyprland.focusedWorkspace)
    ? 0 : Hyprland.focusedWorkspace.id
  property int lastAppWorkspace: 0
  property int leftOpenOn: 0
  property var leftOpenWindows: []
  onAppWorkspaceChanged: {
    if (appWorkspace <= 0) return
    var show = KeyboardModel.shouldRestore(leftOpenOn, appWorkspace, oskOpen)
    leftOpenOn = 0
    lastAppWorkspace = appWorkspace
    if (!show) return
    console.log("omamobile.keyboard: back in the app, showing its keyboard again")
    setVisible(true)
    shownByHand = false
  }
  // That app closed from the home screen (Recents): the next one to open gets
  // its workspace number, and not its keyboard.
  Connections {
    target: Hyprland
    function onRawEvent(event) {
      if (event.name === "closewindow" && KeyboardModel.holdsWindow(root.leftOpenWindows, event.data)) root.leftOpenOn = 0
    }
  }

  Process {
    id: oskWatch
    command: ["omamobile-osk-watch"]
    running: true
    stdout: SplitParser {
      onRead: function(line) {
        var words = String(line).trim().split(" ")
        if (words[0] === "visible") root.oskOpen = words[1] === "true"
      }
    }
    onExited: {
      root.oskOpen = false
      restart.restart()
    }
  }

  Timer {
    id: restart
    interval: 3000
    onTriggered: oskWatch.running = true
  }
}
