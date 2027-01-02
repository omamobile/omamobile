// SPDX-License-Identifier: MIT
// dodge: turn the screen off after inactivity, no lock (Martin's choice
// for now). A separate Quickshell instance next to omarchy-shell. After
// OMAMOBILE_IDLE_OFF_SECONDS (default 150) without input it runs
// `omarchy-brightness-display off` (DPMS off plus bl_power 4); the first
// input after that (touch, key) runs `omarchy-brightness-display on`.
// Honours idle inhibitors (video, `noidle` windows) and Omarchy's
// stay-awake toggle. After the screen is off, wait
// OMAMOBILE_IDLE_SUSPEND_SECONDS (default 30) and ask logind to suspend
// with `systemctl suspend`, the same path omamobile-sleepd uses.
// Screen and suspend commands use separate Process objects so one
// cannot clobber the other while a command is still running.
// UNTESTED (needs phone).
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

ShellRoot {
  id: root
  readonly property int seconds: {
    var v = parseInt(Quickshell.env("OMAMOBILE_IDLE_OFF_SECONDS") || "150")
    return v > 0 ? v : 150
  }
  readonly property int suspendSeconds: {
    var v = parseInt(Quickshell.env("OMAMOBILE_IDLE_SUSPEND_SECONDS") || "30")
    return v > 0 ? v : 30
  }
  property bool turnedOff: false

  function runScreen(cmd) {
    if (screenProc.running)
      return
    screenProc.command = ["bash", "-lc", cmd]
    screenProc.running = true
  }

  function runSuspend() {
    if (suspendProc.running)
      return
    suspendProc.command = ["bash", "-lc",
      "[[ -f $HOME/.local/state/omarchy/indicators/stay-awake ]] && exit 0; systemctl suspend"]
    suspendProc.running = true
  }

  IdleMonitor {
    id: monitor
    timeout: root.seconds
    respectInhibitors: true
    onIsIdleChanged: {
      if (isIdle) {
        console.log("omamobile-idle-off: idle " + root.seconds + " s, screen off")
        root.turnedOff = true
        suspendTimer.restart()
        root.runScreen("[[ -f $HOME/.local/state/omarchy/indicators/stay-awake ]] && exit 0; omarchy-brightness-display off")
      } else if (root.turnedOff) {
        console.log("omamobile-idle-off: activity, screen on")
        root.turnedOff = false
        suspendTimer.stop()
        root.runScreen("omarchy-brightness-display on")
      }
    }
  }

  Timer {
    id: suspendTimer
    interval: root.suspendSeconds * 1000
    repeat: false
    onTriggered: {
      if (!root.turnedOff)
        return
      console.log("omamobile-idle-off: idle suspend, requesting s2idle")
      root.runSuspend()
    }
  }

  Process { id: screenProc }
  Process { id: suspendProc }

  Component.onCompleted: console.log("omamobile-idle-off: ready, " + root.seconds + " s, suspend +" + root.suspendSeconds + " s")
}
