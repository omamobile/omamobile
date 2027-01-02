// SPDX-License-Identifier: MIT
import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import Quickshell.Wayland
import qs.Commons
import qs.Commons as Commons
import "BackModel.js" as BackModel
import "BackLink.js" as BackLink

// The back gesture, as on Android (TOUCH-PLAN 1.2): swipe in from the left
// or right edge of the screen and let go to go back. "Back" is Escape, sent
// to whatever has the keyboard focus (BackModel.js has how): it closes app
// dialogs, menus and popovers that have no other way out on a touch screen,
// and the shell's own sheets and drawer, which all close on Escape. An app
// goes back one level on it, and at its top level asks for the home screen
// (omamobile-home), as Back at an app's first screen does on Android.
//
// Each edge is a thin strip on the Overlay layer, like the home pill: its
// window is wide enough to draw the arrow that follows the finger, but its
// input mask leaves only the outer few pixels to the gesture, and everything
// else passes through to what is below. Normal exclusion keeps the strips
// between the status bar and the on-screen keyboard (or the dock), so they
// never take the keyboard's edge keys. A plain tap on a strip is not for
// Back: it is clicked through to what is below (a browser's own back arrow
// and menu button reach the screen's edge). They hide for a real fullscreen
// window (video, the screensaver), as the home pill does, and they are not
// drawn over the lock screen (hypr/phone.lua gives them no above_lock rule).
Item {
  id: root

  // Injected by the host.
  property var shell: null
  property var manifest: null

  // Nothing to summon: the strips are always there.
  function open(payloadJson) {
    Qt.callLater(function() {
      if (root.shell && typeof root.shell.hide === "function") root.shell.hide((root.manifest && root.manifest.id) || "omamobile.back")
    })
  }
  function close() {}

  // `shell call omamobile.back back ''`: the same as the gesture. One Back
  // does one thing (BackLink.js): the on-screen keyboard is put away, or
  // else the topmost shell surface that registered closes, or else Escape
  // goes to the focused window. Returns what used it.
  function back() {
    var used = BackLink.back()
    if (used !== "") {
      console.log("omamobile-back:", used)
      return used
    }
    Quickshell.execDetached(BackModel.ESCAPE_ARGV)
    return "ok"
  }

  // `shell call omamobile.back home ''`: the home screen, as an app at its
  // top level asks for it (bin/omamobile-home).
  function home() {
    Quickshell.execDetached(BackModel.HOME_ARGV)
    return "ok"
  }

  // Optional feedback uses the same event as the launcher's voice hold.
  function haptic() {
    Quickshell.execDetached(["sh", "-c", "command -v fbcli >/dev/null 2>&1 && exec fbcli -E button-pressed"])
  }

  // `shell call omamobile.back state ''`
  function state() {
    return JSON.stringify({ fullscreen: fullscreenOnScreen, strips: !fullscreenOnScreen, edge: edge, threshold: BackModel.THRESHOLD,
                            asks: BackLink.names() })
  }

  // The touchable strip at each edge, and the width its window draws in.
  readonly property int edge: 14
  readonly property int arrowSize: Math.max(40, Style.space(40))
  readonly property int reach: arrowSize + 24

  // A real fullscreen window (mode bit 2; a maximized one reports 1) on the
  // focused workspace, debounced as the home pill does it
  // (omamobile.launcher): Hyprland's events arrive before its IPC answer.
  property int hyprRevision: 0
  readonly property bool fullscreenOnScreen: {
    var revision = hyprRevision
    var workspace = Hyprland.focusedWorkspace
    if (!workspace) return false
    var windows = workspace.toplevels ? workspace.toplevels.values : []
    for (var i = 0; i < windows.length; i++) {
      var ipc = windows[i].lastIpcObject || {}
      if ((Number(ipc.fullscreen) & 2) !== 0) return true
    }
    return false
  }

  Connections {
    target: Hyprland
    function onRawEvent(event) {
      switch (event.name) {
      case "fullscreen": case "openwindow": case "closewindow": case "movewindowv2":
      case "activewindowv2": case "workspacev2": case "focusedmonv2": case "changefloatingmode":
        hyprRefresh.restart()
      }
    }
  }

  Timer {
    id: hyprRefresh
    interval: 100
    onTriggered: { Hyprland.refreshToplevels(); hyprSettle.restart() }
  }

  Timer {
    id: hyprSettle
    interval: 250
    onTriggered: root.hyprRevision++
  }

  Variants {
    model: Quickshell.screens
    EdgeWindow {
      required property var modelData
      screen: modelData
      rightEdge: false
    }
  }

  Variants {
    model: Quickshell.screens
    EdgeWindow {
      required property var modelData
      screen: modelData
      rightEdge: true
    }
  }

  component EdgeWindow: PanelWindow {
    id: win

    property bool rightEdge: false

    visible: !root.fullscreenOnScreen
    anchors { top: true; bottom: true; left: !win.rightEdge; right: win.rightEdge }
    implicitWidth: root.reach
    exclusionMode: ExclusionMode.Normal
    color: "transparent"
    WlrLayershell.namespace: "omamobile-back"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    // Only the strip at the very edge takes touches.
    // None while a tap is clicked through, so the click lands below.
    mask: Region { item: tapThrough.running ? null : strip }

    Process { id: tapThrough }

    Item {
      anchors.fill: parent

      Item {
        id: strip
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        x: win.rightEdge ? parent.width - width : 0
        width: root.edge

        // Cancelled once the finger moves past the drag threshold or stays
        // (a long press, from bin/omamobile-longpress-menu's 0.5 s on), so
        // neither a swipe nor a hold clicks. A quick tap whose finger slipped
        // past that threshold is the DragHandler's below, and still a tap.
        function clickThrough(x, y) {
          if (tapThrough.running || !win.screen) return
          var at = strip.mapToItem(null, x, y)
          tapThrough.command = BackModel.tapArgv(win.screen.name, win.rightEdge, at.x, at.y)
          tapThrough.running = true
        }

        TapHandler {
          id: tap
          property real pressedAt: 0
          onPressedChanged: if (pressed) pressedAt = Date.now()
          acceptedDevices: PointerDevice.TouchScreen
          gesturePolicy: TapHandler.DragThreshold
          longPressThreshold: 0.5
          onTapped: function(point) { strip.clickThrough(point.position.x, point.position.y) }
        }

        // The touch stays with this surface once it lands on the strip,
        // so the drag keeps arriving after the finger leaves it.
        DragHandler {
          id: swipe
          target: null
          readonly property real inward: active ? BackModel.inwardFor(win.rightEdge, activeTranslation.x) : 0
          readonly property real across: active ? activeTranslation.y : 0
          readonly property real progress: BackModel.progress(inward, BackModel.THRESHOLD)
          readonly property bool armed: BackModel.fires(inward, across, BackModel.THRESHOLD)
          property real atY: 0
          property bool wasArmed: false
          // Where the finger landed, and how far from there it has been.
          property point landed
          property real strayed: 0
          function stray() {
            landed = centroid.pressPosition
            strayed = Math.max(strayed, Math.hypot(centroid.position.x - landed.x, centroid.position.y - landed.y))
          }
          onCentroidChanged: if (active) { atY = centroid.position.y; stray() }
          // One threshold tick per gesture, even if the finger crosses back.
          property bool feedbackSent: false
          onArmedChanged: {
            if (!active) return
            wasArmed = armed
            if (armed && !feedbackSent) {
              feedbackSent = true
              root.haptic()
            }
          }
          onActiveChanged: {
            if (active) { went.stop(); atY = centroid.position.y; wasArmed = false; feedbackSent = false; strayed = 0; stray(); return }
            console.log("omamobile-back: swipe", win.rightEdge ? "right" : "left", wasArmed ? "back" : "")
            if (wasArmed) { went.restart(); root.back() }
            else if (BackModel.slippedTap(strayed, Date.now() - tap.pressedAt)) strip.clickThrough(landed.x, landed.y)
          }
        }
      }

      // The arrow: comes in with the finger and fills in once letting go
      // would go back. It stays a moment after that: a quick swipe is over
      // before anyone sees it, and the thumb covers it until then.
      Rectangle {
        id: arrow
        readonly property real shown: went.running ? 1 : swipe.progress
        readonly property bool filled: went.running || swipe.armed
        property real leaving: 0
        visible: went.running || (swipe.active && shown > 0)
        width: root.arrowSize
        height: root.arrowSize
        radius: width / 2
        x: win.rightEdge ? parent.width - shown * (width + 12) : -width + shown * (width + 12)
        y: Math.max(0, Math.min(parent.height - height, swipe.atY - height / 2))
        opacity: (0.6 + 0.4 * shown) * (1 - leaving)
        color: filled ? Commons.Color.accent : Commons.Color.bar.background
        border.width: 1
        border.color: Commons.Color.accent

        SequentialAnimation {
          id: went
          onStarted: arrow.leaving = 0
          onStopped: arrow.leaving = 0
          PauseAnimation { duration: 180 }
          NumberAnimation { target: arrow; property: "leaving"; from: 0; to: 1; duration: 220 }
        }

        Text {
          anchors.centerIn: parent
          textFormat: Text.PlainText
          // nf-md-chevron_left / chevron_right: pointing back at the edge
          text: String.fromCodePoint(win.rightEdge ? 0xF0142 : 0xF0141)
          color: arrow.filled ? Commons.Color.background : Commons.Color.bar.text
          font.family: Style.font.family
          font.pixelSize: Math.round(root.arrowSize * 0.6)
        }
      }
    }
  }
}
