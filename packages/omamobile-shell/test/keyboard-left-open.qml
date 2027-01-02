// SPDX-License-Identifier: MIT
// The way home from an app with its keyboard up, and what opens next
// (test/keyboard-left-open runs this).
import QtQuick
import QtTest
import Quickshell
import Quickshell.Hyprland
import "keyboard"

Item {
  id: top
  width: 100
  height: 100

  Component { id: keyboardComponent; Keyboard {} }
  Component {
    id: workspaceComponent
    QtObject {
      property int id: 0
      property QtObject toplevels: QtObject { property var values: [] }
    }
  }

  TestCase {
    id: test
    name: "KeyboardLeftOpen"
    when: windowShown

    property var keyboard: null

    function init() {
      Hyprland.focusedWorkspace = null
      Hyprland.workspaces.values = []
      keyboard = createTemporaryObject(keyboardComponent, top)
      verify(keyboard)
      Quickshell.executed = []
    }

    // What squeekboard was last asked for, and it does as it's told.
    function asked() {
      var last = ""
      Quickshell.executed.forEach(function(argv) { if (argv.indexOf("SetVisible") >= 0) last = argv[argv.length - 1] })
      Quickshell.executed = []
      if (last !== "") keyboard.oskOpen = last === "true"
      return last
    }

    function workspace(id) { return Hyprland.workspaces.values.filter(function(w) { return w.id === id })[0] || null }

    // As Hyprland does it: the workspace first, its window a moment later.
    function open(id, address) {
      var w = workspace(id)
      if (!w) {
        w = workspaceComponent.createObject(top, { id: id })
        Hyprland.workspaces.values = Hyprland.workspaces.values.concat([w])
      }
      Hyprland.focusedWorkspace = w
      w.toplevels.values = w.toplevels.values.concat([{ address: address }])
      Hyprland.rawEvent({ name: "openwindow", data: address + "," + id + ",app,App" })
    }

    // An empty workspace nobody looks at is gone.
    function close(id, address) {
      var w = workspace(id)
      w.toplevels.values = w.toplevels.values.filter(function(t) { return t.address !== address })
      Hyprland.rawEvent({ name: "closewindow", data: address })
      if (w.toplevels.values.length === 0 && Hyprland.focusedWorkspace !== w)
        Hyprland.workspaces.values = Hyprland.workspaces.values.filter(function(x) { return x !== w })
    }

    function goHome() {
      var w = workspaceComponent.createObject(top, { id: 2 })
      Hyprland.workspaces.values = Hyprland.workspaces.values.concat([w])
      Hyprland.focusedWorkspace = w
    }

    function homeFromAnAppWithItsKeyboardUp() {
      open(1, "aaaa01")
      keyboard.oskOpen = true
      goHome()
      compare(asked(), "", "squeekboard has its moment first")
      tryVerify(function() { return Quickshell.executed.length > 0 }, 2000)
      compare(asked(), "false", "the keyboard is put away")
    }

    function test_back_in_the_app_it_comes_back() {
      homeFromAnAppWithItsKeyboardUp()
      Hyprland.focusedWorkspace = workspace(1)
      compare(asked(), "true")
    }

    function test_another_app_on_the_same_workspace_gets_none() {
      homeFromAnAppWithItsKeyboardUp()
      close(1, "aaaa01")
      open(1, "bbbb02")
      compare(asked(), "", "the closed app's keyboard is not the new one's")
    }

    // Hyprland's addresses are pointers, so a new window can have an old one's.
    function test_another_app_with_the_same_address_gets_none() {
      homeFromAnAppWithItsKeyboardUp()
      close(1, "aaaa01")
      open(1, "aaaa01")
      compare(asked(), "")
    }

    function test_the_app_closes_before_the_keyboard_is_put_away() {
      open(1, "aaaa01")
      keyboard.oskOpen = true
      goHome()
      close(1, "aaaa01")
      tryVerify(function() { return Quickshell.executed.length > 0 }, 2000)
      compare(asked(), "false")
      open(1, "bbbb02")
      compare(asked(), "")
    }

    function test_another_window_closing_changes_nothing() {
      open(3, "cccc03")
      homeFromAnAppWithItsKeyboardUp()
      close(3, "cccc03")
      Hyprland.focusedWorkspace = workspace(1)
      compare(asked(), "true")
    }
  }
}
