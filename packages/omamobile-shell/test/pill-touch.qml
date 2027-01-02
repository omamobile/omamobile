// SPDX-License-Identifier: MIT
// Touches on the home pill and its keyboard strip (test/pill-touch runs
// this). A finger, not a mouse: TapHandler and DragHandler share a touch
// differently from a mouse press.
import QtQuick
import QtTest
import Quickshell
import qs.Commons
import "launcher"
import "omamobile.back"
import "omamobile.back/BackLink.js" as BackLink

Item {
  id: top
  width: 412
  height: 300

  PillHarness { id: harness }

  // A page over the whole screen (quick settings, recent apps) above the
  // strip: it takes every touch but the band it leaves out.
  BackLinkClient { id: cover; name: "cover"; tier: "overlay"; takesKeyboard: true }
  Component {
    id: coverArea
    MouseArea { anchors.fill: parent; anchors.bottomMargin: cover.homeBand; z: 10 }
  }

  TestCase {
    id: test
    name: "PillTouch"
    when: windowShown

    function find(item, name) {
      if (item.objectName === name) return item
      for (var i = 0; i < item.children.length; i++) {
        var hit = find(item.children[i], name)
        if (hit) return hit
      }
      return null
    }

    // A page open on Back's list: counts its closes; hold keeps it open.
    function openPage(name, hold) {
      var p = { name: name, closed: 0, hold: hold === true }
      BackLink.register(p, function() {}, "surface", name, function() {
        if (p.hold) return false
        p.closed++
        BackLink.unregister(p)
      }, true)
      tryCompare(harness, "pagesOpen", 1)
      return p
    }

    function cleanup() {
      cover.active = false
      BackLink.clear()
      tryCompare(harness, "pagesOpen", 0)
      // Most cases are over an app.
      zones({ app: true })
    }

    function init() {
      // Longer than the double-tap interval, so no test's taps count
      // towards the next one's.
      wait(600)
      Quickshell.executed = []
    }

    function calls(fragment) {
      return Quickshell.executed.filter(function(argv) { return argv.join(" ").indexOf(fragment) >= 0 }).length
    }

    function keyboardCalls(method) {
      return Quickshell.executed.filter(function(argv) {
        return argv.indexOf("omamobile.keyboard") >= 0 && argv.indexOf(method) >= 0
      }).length
    }

    function tap(item, x, y) {
      var t = touchEvent(item)
      t.press(0, item, x, y).commit()
      t.release(0, item, x, y).commit()
      wait(30)
    }

    function swipeUp(item, x, y, far, still) {
      far = far || 72
      var t = touchEvent(item)
      t.press(0, item, x, y).commit()
      for (var dy = 6; dy <= far; dy += 6) {
        t.move(0, item, x, y - dy).commit()
        wait(5)
      }
      if (still) wait(still)
      t.release(0, item, x, y - far).commit()
      wait(30)
    }

    // Each case's bottom windows: what each reserves, in all what the app
    // above them loses (squeekboard reserves its own height on top), and
    // how many reserve at once.
    function zones(state) {
      harness.appOnScreen = !!state.app
      harness.opened = !!state.drawer
      harness.oskOpen = !!state.osk
      harness.fullscreenOnScreen = !!state.fullscreen
      harness.sessionLocked = !!state.locked
      return { dock: harness.dockZone, strip: harness.stripZone,
               total: harness.dockZone + harness.stripZone + harness.pageZone,
               reserving: (harness.dockZone > 0 ? 1 : 0) + (harness.stripZone > 0 ? 1 : 0) + (harness.pageZone > 0 ? 1 : 0) }
    }

    function voiceCalls(method) {
      return Quickshell.executed.filter(function(argv) {
        return argv.indexOf("omamobile.voice") >= 0 && argv.join(" ").indexOf(method) >= 0
      }).length
    }

    // A finger that stays still for ms, then lets go.
    function hold(item, x, y, ms) {
      var t = touchEvent(item)
      t.press(0, item, x, y).commit()
      wait(ms)
      t.release(0, item, x, y).commit()
      wait(30)
    }

    // The pill, as on Android: a tap does nothing, a double tap toggles the
    // keyboard, a hold opens the voice bar (with a tick), a swipe goes home.
    function ticks() {
      return Quickshell.executed.filter(function(argv) { return argv.join(" ").indexOf("fbcli -E button-pressed") >= 0 }).length
    }

    function test_holding_the_pill_opens_the_voice_bar_with_a_tick() {
      var strips = ["pillStrip", "keyboardStrip"]
      for (var i = 0; i < strips.length; i++) {
        Quickshell.executed = []
        var strip = find(harness, strips[i])
        var t = touchEvent(strip)
        t.press(0, strip, strip.width / 2, strip.height / 2).commit()
        wait(300)
        compare(voiceCalls("start"), 0, strips[i] + ": not before the hold takes")
        wait(400)
        compare(voiceCalls("start"), 1, strips[i] + ": " + JSON.stringify(Quickshell.executed))
        compare(ticks(), 1, strips[i] + ": a tick as it takes")
        t.release(0, strip, strip.width / 2, strip.height / 2).commit()
        wait(30)
        compare(keyboardCalls("Keyboard"), 0, strips[i] + ": a hold is no tap")
        compare(calls("hl.dsp.focus"), 0, strips[i] + ": nor a swipe")
        wait(600)
      }
    }

    function test_the_voice_call_goes_through_the_plugins_ipc() {
      var strip = find(harness, "pillStrip")
      hold(strip, strip.width / 2, strip.height / 2, 700)
      var call = Quickshell.executed.filter(function(argv) { return argv.indexOf("omamobile.voice") >= 0 })[0]
      compare(JSON.stringify(call), JSON.stringify(["qs", "ipc", "-p", "/stub/shell", "call", "shell", "call", "omamobile.voice", "start", ""]))
    }

    function test_a_swipe_after_the_hold_is_still_a_swipe() {
      var strip = find(harness, "pillStrip")
      var x = strip.width / 2, y = strip.height / 2
      var t = touchEvent(strip)
      t.press(0, strip, x, y).commit()
      wait(700)
      for (var dy = 6; dy <= 72; dy += 6) {
        t.move(0, strip, x, y - dy).commit()
        wait(5)
      }
      t.release(0, strip, x, y - 72).commit()
      wait(30)
      compare(voiceCalls("start"), 1, "the hold took: " + JSON.stringify(Quickshell.executed))
      compare(calls("hl.dsp.focus"), 1, "and the swipe still goes home")
    }

    function test_a_swipe_cancels_the_hold() {
      var strip = find(harness, "pillStrip")
      var x = strip.width / 2, y = strip.height / 2
      var t = touchEvent(strip)
      t.press(0, strip, x, y).commit()
      wait(100)
      for (var dy = 6; dy <= 72; dy += 6) {
        t.move(0, strip, x, y - dy).commit()
        wait(5)
      }
      wait(600)
      t.release(0, strip, x, y - 72).commit()
      wait(30)
      compare(voiceCalls("start"), 0, "moved past the threshold first: no voice, " + JSON.stringify(Quickshell.executed))
      compare(ticks(), 0)
    }

    function test_a_tap_and_a_double_tap_never_open_voice() {
      var strip = find(harness, "pillStrip")
      tap(strip, strip.width / 2, strip.height / 2)
      tap(strip, strip.width / 2, strip.height / 2)
      wait(700)
      compare(voiceCalls("start"), 0, JSON.stringify(Quickshell.executed))
      compare(keyboardCalls("toggleKeyboard"), 1, "the double tap is the keyboard's")
    }

    function test_the_strip_is_just_the_pill() {
      var strips = ["pillStrip", "keyboardStrip"]
      for (var i = 0; i < strips.length; i++) {
        var strip = find(harness, strips[i])
        verify(!find(strip, "voiceKey") && !find(strip, "keyboardKey") && !find(strip, "hideKeyboard"), strips[i] + ": no buttons")
      }
    }

    // The dock's search pill on the home screen: a tap opens the drawer
    // (with the keyboard), a hold opens the voice bar, a swipe recent apps.
    function test_a_tap_on_the_search_pill_opens_the_drawer() {
      var dock = find(harness, "dock")
      tap(dock, dock.width / 2, dock.height / 2)
      wait(600)
      compare(calls("expand"), 1, JSON.stringify(Quickshell.executed))
      compare(voiceCalls("start"), 0, "a tap is no voice")
    }

    function test_holding_the_search_pill_opens_the_voice_bar() {
      var dock = find(harness, "dock")
      hold(dock, dock.width / 2, dock.height / 2, 700)
      compare(voiceCalls("start"), 1, JSON.stringify(Quickshell.executed))
      compare(ticks(), 1)
      compare(calls("expand"), 0, "a hold doesn't open the drawer")
    }

    function test_a_swipe_on_the_dock_opens_recent_apps() {
      var dock = find(harness, "dock")
      swipeUp(dock, dock.width / 2, dock.height / 2)
      compare(calls("omamobile.switcher"), 1, JSON.stringify(Quickshell.executed))
      compare(calls("expand"), 0, "a swipe is no tap")
      compare(voiceCalls("start"), 0)
    }

    function test_over_an_app_the_strip_reserves_its_height() {
      var z = zones({ app: true })
      compare(z.strip, harness.touch, JSON.stringify(z))
      verify(z.strip >= 44, "a whole touch target")
      compare(z.total, z.strip, "nothing else reserves: " + JSON.stringify(z))
    }

    function test_the_keyboard_never_changes_what_the_strip_reserves() {
      var before = zones({ app: true })
      var typing = zones({ app: true, osk: true })
      var after = zones({ app: true })
      compare(typing.total, before.total, "keyboard up: " + JSON.stringify(typing))
      compare(after.total, before.total, "keyboard down: " + JSON.stringify(after))
      verify(harness.keyboardStripShown === false)
      zones({ app: true, osk: true })
      verify(harness.keyboardStripShown, "the strip is the keyboard's while it is up")
    }

    function test_never_two_reserving_bottom_windows_at_once() {
      var keys = ["app", "drawer", "osk", "fullscreen", "locked"]
      for (var bits = 0; bits < 32; bits++) {
        var state = {}
        for (var k = 0; k < keys.length; k++) state[keys[k]] = (bits >> k) & 1
        var z = zones(state)
        verify(z.reserving <= 1, JSON.stringify(state) + " " + JSON.stringify(z))
      }
    }

    function test_home_reserves_nothing() {
      // The dock shows on home but reserves nothing (the home screen keeps
      // its height free), so the drawer opening over it resizes no window.
      var z = zones({})
      compare(z.total, 0, JSON.stringify(z))
      compare(zones({ drawer: true }).total, 0, "nor with the drawer open")
    }

    function test_the_keyboard_on_home_brings_the_strip() {
      // The keyboard covers the dock (and its swipe) on the home screen and
      // over the drawer's search, so the strip comes back above it there.
      compare(zones({ osk: true }).strip, harness.touch, "the keyboard on home")
      compare(zones({ drawer: true, osk: true }).strip, harness.touch, "the keyboard over the drawer")
      compare(zones({ osk: true }).reserving, 1, "the strip alone")
    }

    function test_a_fullscreen_window_keeps_the_whole_screen() {
      compare(zones({ app: true, fullscreen: true }).total, 0)
      compare(zones({ app: true, fullscreen: true, osk: true }).total, 0)
    }

    function test_nothing_reserves_under_the_drawer_or_the_locks_keyboard() {
      compare(zones({ app: true, drawer: true }).total, 0, "the drawer")
      compare(zones({ drawer: true }).total, 0)
      compare(zones({ app: true, osk: true, locked: true }).total, 0, "the lock's keyboard")
    }

    function test_two_taps_at_the_strips_end_are_a_double_tap() {
      var strip = find(harness, "keyboardStrip")
      tap(strip, 20, strip.height / 2)
      tap(strip, 20, strip.height / 2)
      compare(keyboardCalls("toggleKeyboard"), 1, JSON.stringify(Quickshell.executed))
      compare(voiceCalls("o"), 0)
    }

    function test_single_tap_on_the_pill_does_nothing() {
      var strip = find(harness, "pillStrip")
      tap(strip, strip.width / 2, strip.height / 2)
      wait(500)
      compare(Quickshell.executed.length, 0, JSON.stringify(Quickshell.executed))
    }

    function test_double_tap_on_the_pill_toggles_the_keyboard() {
      var strip = find(harness, "pillStrip")
      tap(strip, strip.width / 2, strip.height / 2)
      tap(strip, strip.width / 2, strip.height / 2)
      compare(keyboardCalls("toggleKeyboard"), 1, JSON.stringify(Quickshell.executed))
      compare(calls("hl.dsp.focus"), 0, "a double tap doesn't go home")
      compare(calls("omamobile.switcher"), 0, "nor to recent apps")
    }

    function test_the_keyboard_call_goes_through_the_plugins_ipc() {
      var strip = find(harness, "pillStrip")
      tap(strip, strip.width / 2, strip.height / 2)
      tap(strip, strip.width / 2, strip.height / 2)
      compare(JSON.stringify(Quickshell.executed[0]),
              JSON.stringify(["qs", "ipc", "-p", "/stub/shell", "call", "shell", "call", "omamobile.keyboard", "toggleKeyboard", ""]))
    }

    function test_swipe_on_the_pill_still_goes_home() {
      var strip = find(harness, "pillStrip")
      swipeUp(strip, strip.width / 2, strip.height / 2)
      compare(calls("hl.dsp.focus"), 1, JSON.stringify(Quickshell.executed))
      compare(keyboardCalls("Keyboard"), 0, "a swipe is no tap")
    }

    function test_double_tap_in_the_keyboard_strip_toggles_the_keyboard() {
      var strip = find(harness, "keyboardStrip")
      tap(strip, strip.width / 2, strip.height / 2)
      tap(strip, strip.width / 2, strip.height / 2)
      compare(keyboardCalls("toggleKeyboard"), 1, JSON.stringify(Quickshell.executed))
      compare(calls("hl.dsp.focus"), 0)
    }

    function test_swipe_in_the_keyboard_strip_on_home_opens_the_drawer() {
      zones({ osk: true })
      var strip = find(harness, "keyboardStrip")
      swipeUp(strip, 60, strip.height / 2)
      compare(calls("expand"), 1, JSON.stringify(Quickshell.executed))
      compare(keyboardCalls("hideKeyboard"), 1, "the keyboard goes")
      compare(calls("hl.dsp.focus"), 0, "not home: already there")
      zones({ app: true, osk: true })
    }

    function test_swipe_in_the_keyboard_strip_over_the_drawer_closes_it() {
      zones({ drawer: true, osk: true })
      var strip = find(harness, "keyboardStrip")
      swipeUp(strip, 60, strip.height / 2)
      compare(calls("dismiss"), 1, JSON.stringify(Quickshell.executed))
      compare(keyboardCalls("hideKeyboard"), 1, "the keyboard goes")
      compare(calls("omamobile.switcher"), 0, "no recent apps over the drawer")
      zones({ app: true, osk: true })
    }

    function test_a_page_over_the_home_screen_closes_on_a_swipe() {
      zones({})
      verify(!harness.pageStripShown, "no page, no strip")
      var page = openPage("quick settings page")
      verify(harness.pageStripShown, "the page covers the dock: its own strip")
      compare(zones({}).total, 0, "which reserves nothing, so nothing resizes")
      var strip = find(harness, "pageStrip")
      verify(strip.height > 0)
      swipeUp(strip, strip.width / 2, strip.height / 2)
      compare(page.closed, 1)
      compare(JSON.stringify(Quickshell.executed), "[]", "already home: no workspace, no drawer, no recent apps")
      tryCompare(harness, "pageStripShown", false)
    }

    function test_a_page_over_an_app_closes_and_goes_home() {
      zones({ app: true })
      var page = openPage("update")
      verify(harness.stripShown && !harness.pageStripShown, "the home strip is there already")
      var strip = find(harness, "pillStrip")
      swipeUp(strip, strip.width / 2, strip.height / 2)
      compare(page.closed, 1)
      compare(calls("hl.dsp.focus"), 1, JSON.stringify(Quickshell.executed))
      compare(calls("goHome"), 1)
    }

    // The y of the pill's top edge in a strip: the pill is centred in it.
    function pillTop(strip) { return (strip.height - (harness.pillHeight + 6)) / 2 }

    function test_a_swipe_from_the_pill_under_a_full_screen_page_goes_home() {
      var states = [{ state: { app: true }, strip: "pillStrip" }, { state: { osk: true, app: true }, strip: "keyboardStrip" },
                    { state: {}, strip: "pageStrip" }]
      for (var i = 0; i < states.length; i++) {
        zones(states[i].state)
        Quickshell.executed = []
        var closed = 0
        cover.handler = function() {}
        cover.homeHandler = function() { closed++; cover.active = false }
        cover.active = true
        tryCompare(harness, "pagesOpen", 1)
        var strip = find(harness, states[i].strip)
        // The page strip is over the page, so nothing covers it.
        var area = states[i].strip === "pageStrip" ? null : createTemporaryObject(coverArea, strip)
        verify(harness.pageStripShown === !area, states[i].strip)
        compare(cover.homeBand, area ? harness.homeStripReach : BackLink.HOME_BAND)
        // The pill's top edge, its middle and the very bottom.
        var ys = [pillTop(strip) + 1, strip.height / 2, strip.height - 2]
        for (var k = 0; k < ys.length; k++) {
          cover.active = true
          tryCompare(harness, "pagesOpen", 1)
          swipeUp(strip, strip.width / 2, ys[k])
          compare(closed, k + 1, states[i].strip + " from y " + ys[k])
          tryCompare(harness, "pagesOpen", 0)
        }
        if (area) area.visible = false
      }
    }

    function test_the_band_covers_the_pill_and_no_button_of_recent_apps() {
      zones({ app: true })
      var strip = find(harness, "pillStrip")
      verify(harness.homeStripReach >= strip.height - pillTop(strip), "the whole pill")
      verify(harness.homeStripReach <= harness.recentsButtons, harness.homeStripReach + " under " + harness.recentsButtons)
      zones({})
      compare(harness.homeStripReach, 0, "no home strip on the home screen")
    }

    function test_a_long_or_held_swipe_with_a_page_open_goes_home_too() {
      zones({ app: true })
      var strip = find(harness, "pillStrip")
      var page = openPage("recent apps")
      swipeUp(strip, strip.width / 2, strip.height / 2, 180)
      compare(page.closed, 1)
      page = openPage("recent apps")
      swipeUp(strip, strip.width / 2, strip.height / 2, 72, 500)
      compare(page.closed, 1)
      compare(calls("omamobile.switcher"), 0, JSON.stringify(Quickshell.executed))
      compare(calls("hl.dsp.focus"), 2)
      // Without a page, recent apps as before.
      tryCompare(harness, "pagesOpen", 0)
      swipeUp(strip, strip.width / 2, strip.height / 2, 180)
      compare(calls("omamobile.switcher"), 1)
      compare(calls("hl.dsp.focus"), 2)
    }

    function test_no_recent_apps_over_a_page_that_waits_on_a_prompt() {
      zones({ app: true })
      var strip = find(harness, "pillStrip")
      var page = openPage("quick settings")
      BackLink.layerEvent("openlayer", "omarchy-polkit")
      tryCompare(harness, "pagesOpen", 0)
      verify(harness.pageUp)
      swipeUp(strip, strip.width / 2, strip.height / 2, 180)
      swipeUp(strip, strip.width / 2, strip.height / 2, 72, 500)
      compare(page.closed, 0, "the page stays for the prompt")
      compare(Quickshell.executed.length, 0, JSON.stringify(Quickshell.executed))
      BackLink.layerEvent("closelayer", "omarchy-polkit")
      tryCompare(harness, "pagesOpen", 1)
      swipeUp(strip, strip.width / 2, strip.height / 2, 180)
      compare(page.closed, 1)
    }

    function test_a_page_with_the_keyboard_up_on_home_opens_no_drawer() {
      zones({ osk: true })
      var page = openPage("quick settings page")
      verify(!harness.pageStripShown, "the keyboard's strip is there")
      var strip = find(harness, "keyboardStrip")
      swipeUp(strip, 60, strip.height / 2)
      compare(page.closed, 1)
      compare(keyboardCalls("hideKeyboard"), 1, JSON.stringify(Quickshell.executed))
      compare(calls("expand"), 0)
      compare(calls("hl.dsp.focus"), 0)
    }

    function test_a_page_over_the_drawer_closes_both() {
      zones({ drawer: true })
      var page = openPage("quick settings")
      verify(harness.pageStripShown)
      var strip = find(harness, "pageStrip")
      swipeUp(strip, strip.width / 2, strip.height / 2)
      compare(page.closed, 1)
      compare(calls("dismiss"), 1, JSON.stringify(Quickshell.executed))
    }

    function test_a_page_that_must_stay_keeps_the_app_under_it_too() {
      zones({ app: true, osk: true })
      var page = openPage("update", true)
      var strip = find(harness, "keyboardStrip")
      swipeUp(strip, 60, strip.height / 2)
      compare(page.closed, 0)
      compare(keyboardCalls("hideKeyboard"), 1, "only the keyboard goes")
      compare(Quickshell.executed.length, 1, JSON.stringify(Quickshell.executed))
    }

    function test_a_tap_on_the_page_strip_closes_nothing() {
      var page = openPage("update")
      var strip = find(harness, "pageStrip")
      tap(strip, strip.width / 2, strip.height / 2)
      compare(page.closed, 0)
      compare(Quickshell.executed.length, 0)
    }

    function test_the_page_strip_has_no_hold_or_double_tap() {
      var page = openPage("update")
      var strip = find(harness, "pageStrip")
      tap(strip, strip.width / 2, strip.height / 2)
      wait(60)
      tap(strip, strip.width / 2, strip.height / 2)
      wait(60)
      compare(keyboardCalls("toggleKeyboard"), 0, "no keyboard: " + JSON.stringify(Quickshell.executed))
      wait(600)
      hold(strip, strip.width / 2, strip.height / 2, 700)
      compare(voiceCalls("start"), 0, "no voice bar: " + JSON.stringify(Quickshell.executed))
      compare(page.closed, 0)
    }

    function test_a_fullscreen_app_gets_the_strip_only_for_a_page() {
      zones({ app: true, fullscreen: true })
      verify(!harness.pageStripShown)
      openPage("quick settings")
      verify(harness.pageStripShown)
      compare(harness.pageZone, 0)
      zones({ app: true, fullscreen: true, osk: true })
      verify(!harness.pageStripShown, "not over the keyboard's bottom keys")
    }

    function test_swipe_in_the_keyboard_strip_goes_home() {
      var strip = find(harness, "keyboardStrip")
      swipeUp(strip, 60, strip.height / 2)
      compare(calls("hl.dsp.focus"), 1, JSON.stringify(Quickshell.executed))
    }
  }
}
