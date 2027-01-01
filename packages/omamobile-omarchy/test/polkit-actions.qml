// SPDX-License-Identifier: MIT
// Patch 0056's OK and Cancel (PolkitActions) under qmltestrunner; test/
// polkit-actions runs this against the patched Omarchy shell. A tap on OK
// accepts as Return does, a tap on Cancel cancels as Escape does; OK takes
// no tap while it is off (also while the PIN field is empty), Cancel none
// while the prompt closes, and only Cancel shows without OK.
import QtQuick
import QtTest
import "plugins/polkit"

Item {
  id: harness
  width: 480
  height: 400

  property int accepts: 0
  property int cancels: 0
  property string typed: ""

  PolkitActions {
    id: actions
    width: 360
    height: implicitHeight
    property bool mirrored: false
    LayoutMirroring.enabled: mirrored
    LayoutMirroring.childrenInherit: true
    onAccepted: harness.accepts++
    onCancelled: harness.cancels++
    onDigit: function(value) { harness.typed += value }
    onBackspace: harness.typed = harness.typed.slice(0, -1)
  }

  TestCase {
    name: "PolkitActions"
    when: windowShown

    function find(name) { return findChild(actions, name) }

    function init() {
      harness.accepts = 0
      harness.cancels = 0
      // past the double-click interval, so a tap is a tap, not a double click
      wait(Qt.styleHints.mouseDoubleClickInterval + 50)
      actions.padShown = false
      actions.okShown = true
      harness.typed = ""
      actions.okEnabled = true
      actions.cancelEnabled = true
      // the Row lays the buttons out again on its next polish
      tryVerify(function() { return find("polkitOkButton").x > find("polkitCancelButton").x })
    }

    function test_buttons_are_large_and_split_the_row() {
      var ok = find("polkitOkButton"), cancel = find("polkitCancelButton")
      verify(ok && cancel, "both buttons")
      verify(ok.height >= 44 && cancel.height >= 44, "thumb-sized: " + ok.height)
      verify(ok.x > cancel.x, "OK on the right")
      compare(ok.width, cancel.width)
    }

    function test_ok_accepts() {
      mouseClick(find("polkitOkButton"))
      compare(harness.accepts, 1)
      compare(harness.cancels, 0)
    }

    function test_cancel_cancels() {
      mouseClick(find("polkitCancelButton"))
      compare(harness.cancels, 1)
      compare(harness.accepts, 0)
    }

    function test_ok_off_takes_no_tap() {
      actions.okEnabled = false
      wait(0)
      mouseClick(find("polkitOkButton"))
      compare(harness.accepts, 0)
      wait(Qt.styleHints.mouseDoubleClickInterval + 50)
      mouseClick(find("polkitCancelButton"))
      compare(harness.cancels, 1)
    }

    // while the prompt closes (300 ms) a second tap must not cancel the next
    // request
    function test_cancel_off_takes_no_tap() {
      actions.cancelEnabled = false
      wait(0)
      mouseClick(find("polkitCancelButton"))
      compare(harness.cancels, 0)
      actions.cancelEnabled = true
      wait(Qt.styleHints.mouseDoubleClickInterval + 50)
      mouseClick(find("polkitCancelButton"))
      compare(harness.cancels, 1)
    }

    function test_the_pad_types() {
      actions.padShown = true
      wait(50)
      var all = "1234567890"
      for (var i = 0; i < all.length; i++) mouseClick(find("polkitKey" + all[i]))
      compare(harness.typed, all)
      mouseClick(find("polkitKeyback"))
      // the same key twice in a row, as fast as it gets
      mouseClick(find("polkitKey7")); mouseClick(find("polkitKey7"))
      compare(harness.typed, "12345678977")
      compare(harness.accepts + harness.cancels, 0)
    }

    function test_two_thumbs_lose_no_digit() {
      actions.padShown = true
      wait(50)
      var one = find("polkitKey1"), three = find("polkitKey3")
      var t = touchEvent(one)
      t.press(0, one).commit()
      t.stationary(0).press(1, three).commit()
      t.release(0, one).stationary(1).commit()
      t.release(1, three).commit()
      compare(harness.typed, "13")
      compare(harness.accepts + harness.cancels, 0)
      // a long press is a press too, and a finger that slides off is none
      t.press(0, one).commit()
      wait(1000)
      t.release(0, one).commit()
      compare(harness.typed, "131")
      t.press(0, one).commit()
      t.move(0, three).commit()
      t.release(0, three).commit()
      compare(harness.typed, "131")
    }

    function test_the_pad_reads_from_the_left_in_every_language() {
      actions.padShown = true
      actions.mirrored = true
      wait(50)
      verify(find("polkitOkButton").x < find("polkitCancelButton").x, "the buttons are mirrored")
      verify(find("polkitKey1").x < find("polkitKey3").x, "the digits are not")
      actions.mirrored = false
    }

    function test_cancel_alone_fills_the_row() {
      actions.okShown = false
      wait(0)
      verify(!find("polkitOkButton").visible, "no OK")
      var cancel = find("polkitCancelButton")
      compare(cancel.width, actions.width)
      mouseClick(cancel)
      compare(harness.cancels, 1)
    }
  }
}
