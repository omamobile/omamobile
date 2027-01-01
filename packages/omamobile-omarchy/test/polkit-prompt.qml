// SPDX-License-Identifier: MIT
// Patch 0056: the whole polkit prompt under qmltestrunner, with a stand-in
// for polkit's side (test/polkit-actions). On a touch-only device a PIN is
// typed on the prompt's own pad, without the on-screen keyboard; OK sends it,
// Cancel dismisses the request, and a computer's prompt is as before.
import QtQuick
import QtTest
import Quickshell
import "plugins/polkit"

Item {
  id: harness
  width: 420
  height: 880

  readonly property string shots: "@SHOTS@"
  readonly property string toggles: "/stub/home/.local/state/omarchy/toggles/"
  property var agent: null

  Rectangle { anchors.fill: parent; color: "#303030" }
  Text { anchors.fill: parent; text: "app text behind the prompt ".repeat(60); wrapMode: Text.Wrap; color: "#a0a0a0" }

  Component {
    id: flowComponent
    QtObject {
      property string message: "Authentication is required to start 'omamobile-app-remove@org.foo\\x2dbar:0123456789abcdef.service'."
      property string actionId: "org.freedesktop.systemd1.manage-units"
      property string inputPrompt: "Password: "
      property string supplementaryMessage: ""
      property bool isResponseRequired: true
      property bool responseVisible: false
      property bool failed: false
      property var submitted: []
      property int cancels: 0
      signal authenticationFailed()
      signal authenticationSucceeded()
      signal authenticationRequestCancelled()
      function submit(text) { submitted = submitted.concat([text]); isResponseRequired = false }
      function cancelAuthenticationRequest() { cancels++ }
    }
  }
  Component { id: agentComponent; PolkitAgent { anchors.fill: parent } }

  TestCase {
    name: "PolkitPrompt"
    when: windowShown

    function find(name) { return findChild(harness.agent, name) }
    function polkit() {
      // PolkitAgent's own stand-in: the object with a flow and isActive
      var list = harness.agent.data
      for (var i = 0; i < list.length; i++) if (list[i] && list[i].path === "/org/omarchy/PolkitAgent") return list[i]
      return null
    }
    function tap(name) {
      var key = find(name)
      verify(key, name)
      mouseClick(key)
    }
    function type(pin) { for (var i = 0; i < pin.length; i++) tap("polkitKey" + pin[i]) }
    function folds() {
      return Quickshell.executed.filter(function(a) { return a[0] === "busctl" && a[a.length - 1] === "false" }).length
    }
    function begin() {
      var p = polkit()
      p.flow = flowComponent.createObject(harness)
      p.isActive = true
      p.authenticationRequestStarted()
      wait(50)
      return p.flow
    }
    function start(touch, password) {
      Quickshell.vars = { HOME: "/stub/home" }
      var files = { "/etc/pam.d/polkit-1": "auth include system-auth\n" }
      files[harness.toggles + "lock-keypad"] = touch ? "1" : ""
      files[harness.toggles + "credential-password"] = password ? "1" : ""
      Quickshell.files = files
      Quickshell.executed = []
      harness.agent = agentComponent.createObject(harness)
      wait(50)
      return begin()
    }
    function shot(name) {
      if (!harness.shots) return
      var done = false
      harness.grabToImage(function(r) { r.saveToFile(harness.shots + "/" + name + ".png"); done = true })
      tryVerify(function() { return done })
    }
    function inside(item) {
      var a = item.mapToItem(harness, 0, 0), b = item.mapToItem(harness, item.width, item.height)
      return a.x >= 0 && a.y >= 0 && b.x <= harness.width && b.y <= harness.height
    }

    function init() { harness.width = 420; harness.height = 880 }
    function cleanup() { if (harness.agent) { harness.agent.destroy(); harness.agent = null } wait(0) }

    function test_pin_on_the_pad_and_ok() {
      var flow = start(true, false)
      verify(harness.agent.padShown, "the pad shows")
      verify(folds() >= 1, "an open on-screen keyboard is folded")
      compare(find("polkitActionLine").text, "Uninstall org.foo-bar")
      type("1204")
      tap("polkitKeyback")
      compare(find("polkitPinDots").text, "•••")
      shot("pad")
      tap("polkitOkButton")
      compare(flow.submitted, ["120"])
      type("5")
      tap("polkitOkButton")
      compare(flow.submitted.length, 1, "nothing is typed or sent while it is checked")
    }

    function test_nothing_is_sent_empty() {
      var flow = start(true, false)
      tap("polkitOkButton")
      keyClick(Qt.Key_Return)
      compare(flow.submitted.length, 0)
    }

    function test_cancel_once() {
      var flow = start(true, false)
      type("12")
      tryVerify(function() { return harness.agent.cancelArmed })
      mouseClick(find("polkitCancelButton"))
      mouseClick(find("polkitCancelButton"))
      keyClick(Qt.Key_Escape)
      compare(flow.cancels, 1)
      compare(flow.submitted.length, 0)
    }

    function test_abc_and_back_keep_what_was_typed() {
      var flow = start(true, false)
      type("12")
      harness.agent.switchedInput = true
      harness.agent.refocus()
      wait(50)
      verify(!harness.agent.padShown && !find("polkitKey1").visible, "the full keyboard's field")
      keyClick("x")
      var before = folds()
      harness.agent.switchedInput = false
      harness.agent.refocus()
      wait(50)
      verify(folds() > before, "the keyboard is folded again")
      compare(find("polkitPinDots").text.length, 3)
      keyClick("4")
      keyClick(Qt.Key_Return)
      compare(flow.submitted, ["12x4"])
    }

    function test_fingerprint_then_the_pad() {
      var flow = start(true, false)
      flow.isResponseRequired = false
      harness.agent.fingerprintConfigured = true
      wait(50)
      verify(harness.agent.fingerprintMode && !find("polkitKey1").visible && !find("polkitOkButton").visible)
      verify(find("polkitCancelButton").visible, "a way out while the reader waits")
      keyClick("1")
      flow.isResponseRequired = true
      wait(50)
      verify(find("polkitKey1").visible, "the pad comes when PAM asks for the PIN")
      type("9")
      tap("polkitOkButton")
      compare(flow.submitted, ["9"])
    }

    function test_a_digit_tap_does_not_cancel_when_the_reader_is_back() {
      var flow = start(true, false)
      harness.agent.fingerprintConfigured = true
      type("9")
      tap("polkitOkButton")
      flow.authenticationFailed()
      tryVerify(function() { return harness.agent.fingerprintMode }, 3000)
      verify(!find("polkitKey1").visible)
      mouseClick(find("polkitCancelButton"))
      compare(flow.cancels, 0, "the tap was for a digit")
      tryVerify(function() { return harness.agent.cancelArmed })
      mouseClick(find("polkitCancelButton"))
      compare(flow.cancels, 1)
    }

    function test_an_ok_tap_does_not_cancel_when_the_reader_is_back() {
      var flow = start(true, true)
      harness.agent.fingerprintConfigured = true
      keyClick("x")
      tryVerify(function() { return harness.agent.cancelArmed })
      mouseClick(find("polkitOkButton"))
      compare(flow.submitted, ["x"])
      flow.authenticationFailed()
      tryVerify(function() { return harness.agent.fingerprintMode }, 3000)
      mouseClick(find("polkitCancelButton"))
      compare(flow.cancels, 0, "the tap was for OK")
      tryVerify(function() { return harness.agent.cancelArmed })
    }

    function test_cancel_waits_when_a_notice_moves_it() {
      var flow = start(true, false)
      tryVerify(function() { return harness.agent.cancelArmed })
      flow.supplementaryMessage = "The account is locked due to 10 failed logins.\nAnother line.\nAnd another."
      tryVerify(function() { return !harness.agent.cancelArmed }, 300)
      tryVerify(function() { return harness.agent.cancelArmed })
    }

    function test_cancel_works_without_the_start_signal() {
      var flow = start(true, false)
      tryVerify(function() { return harness.agent.cancelArmed })
      var p = polkit()
      p.isActive = false
      harness.agent.cancelArmed = false
      p.isActive = true
      tryVerify(function() { return harness.agent.cancelArmed })
      mouseClick(find("polkitCancelButton"))
      compare(flow.cancels, 1)
    }

    function test_nothing_is_sent_after_escape() {
      var flow = start(false, false)
      keyClick("a")
      keyClick(Qt.Key_Escape)
      keyClick(Qt.Key_Return)
      compare(flow.cancels, 1)
      compare(flow.submitted.length, 0)
    }

    function test_a_real_keyboard_types_too() {
      var flow = start(true, false)
      keyClick("4"); keyClick("x"); keyClick("2"); keyClick("7")
      keyClick(Qt.Key_Backspace)
      keyClick(Qt.Key_Return)
      compare(flow.submitted, ["42"])
    }

    function test_a_wrong_pin_can_be_typed_again_at_once() {
      var flow = start(true, false)
      type("11")
      tap("polkitOkButton")
      flow.authenticationFailed()
      flow.isResponseRequired = true
      wait(0)
      verify(harness.agent.errorFlash, "the wrong PIN is shown")
      shot("wrong")
      type("22")
      verify(!harness.agent.errorFlash)
      tap("polkitOkButton")
      compare(flow.submitted, ["11", "22"])
    }

    function test_the_next_request_starts_clean() {
      var flow = start(true, false)
      type("11")
      flow.authenticationFailed()
      wait(0)
      verify(harness.agent.errorFlash)
      var next = begin()
      mouseClick(find("polkitCancelButton"))
      compare(next.cancels, 0, "a second tap on the last Cancel doesn't cancel this one")
      verify(!harness.agent.errorFlash, "no wrong notice from the last request")
      compare(find("polkitPinDots").text, "")
      type("3")
      tap("polkitOkButton")
      compare(next.submitted, ["3"])
      tryVerify(function() { return harness.agent.cancelArmed })
      mouseClick(find("polkitCancelButton"))
      compare(next.cancels, 1)
    }

    function test_password_phone_gets_the_field_with_cancel_and_ok() {
      var flow = start(true, true)
      verify(!harness.agent.padShown)
      compare(folds(), 0)
      keyClick("a"); keyClick("b")
      shot("password")
      tap("polkitOkButton")
      compare(flow.submitted, ["ab"])
    }

    function test_pam_notice_is_shown() {
      var flow = start(true, false)
      flow.supplementaryMessage = "The account is locked due to 10 failed logins."
      wait(0)
      compare(find("polkitRawMessage").text, flow.supplementaryMessage)
      shot("notice")
      flow.supplementaryMessage = ""
      flow.inputPrompt = "One-time code: "
      wait(0)
      compare(find("polkitRawMessage").text, "One-time code: ")
    }

    function test_a_long_line_is_not_cut() {
      var flow = start(true, false)
      flow.message = "Authentication is required to start 'some-long-unit-name-of-another-package@argument.service'."
      var p = polkit(); p.flow = null; p.flow = flow; p.authenticationRequestStarted()
      wait(50)
      var line = find("polkitActionLine")
      compare(line.text, flow.message)
      verify(!line.truncated, "the whole line shows")
      shot("other-unit")
    }

    function test_everything_fits_data() {
      return [
        { tag: "upright", w: 420, h: 880 }, { tag: "sideways", w: 935, h: 360 },
        { tag: "small", w: 320, h: 560 }, { tag: "small-sideways", w: 640, h: 300 },
        { tag: "small-notice", w: 320, h: 560, notice: true }, { tag: "small-sideways-notice", w: 640, h: 300, notice: true },
        { tag: "small-sideways-two-lines", w: 640, h: 300, unit: "omamobile-mirror-firewall.service" },
        { tag: "keyboard-open", w: 420, h: 560, abc: true }, { tag: "keyboard-open-sideways", w: 935, h: 180, abc: true }
      ]
    }
    function test_everything_fits(row) {
      harness.width = row.w; harness.height = row.h
      var flow = start(true, row.abc === true)
      if (row.unit) {
        flow.message = "Authentication is required to start '" + row.unit + "'."
        polkit().authenticationRequestStarted()
      }
      if (row.notice) {
        flow.message = "Authentication is required to start 'some-long-unit-name-of-another-package@argument.service'."
        flow.supplementaryMessage = "The account is locked due to 10 failed logins."
        polkit().authenticationRequestStarted()
      }
      wait(50)
      shot("fits-" + row.tag)
      for (const n of ["polkitSheet", "polkitActionLine", "polkitCancelButton", "polkitOkButton"])
        verify(inside(find(n)), n + " on the screen")
      if (row.abc) return
      for (const n of ["polkitKey1", "polkitKey0", "polkitKeyback"])
        verify(inside(find(n)), n + " on the screen")
      verify(find("polkitKey5").height >= 28, "key height " + find("polkitKey5").height)
      var dots = find("polkitPinDots"), one = find("polkitKey1")
      verify(one.mapToItem(harness, 0, 0).y >= dots.mapToItem(harness, 0, dots.height).y, "the pad is under the field")
    }

    function test_a_computer_has_no_keys() {
      var flow = start(false, false)
      verify(!find("polkitOkButton").visible && !find("polkitKey1").visible && !find("polkitSheet").visible)
      keyClick("a")
      keyClick(Qt.Key_Return)
      compare(flow.submitted, ["a"])
      shot("computer")
    }
  }
}
