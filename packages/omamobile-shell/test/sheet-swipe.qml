// SPDX-License-Identifier: MIT
// SwipeDismiss.qml under a finger (test/sheet-swipe runs this): a card
// with the swipe under a header and a list, as in the Bluetooth panel.
import QtQuick
import QtTest
import "qs"

Item {
  id: view
  width: 412
  height: 892

  property int closed: 0
  property bool opened: true
  property string sheet: ""
  property int tapped: 0

  // The card follows the finger, as the real panels' y binds to offset.
  Item {
    id: card
    width: parent.width
    height: parent.height
    y: swipe.offset
    // As the panels: a reopen drops a closing swipe's offset.
    SwipeDismiss {
      id: swipe; anchors.fill: parent; onDismissed: view.closed++
      property bool shown: view.opened
      onShownChanged: if (shown) reset()
      // As the sheets: a new sheet starts in place.
      property string which: view.sheet
      onWhichChanged: reset()
    }
    // As the panels' scrim (WifiPanel.qml): lightens with the swipe.
    Rectangle {
      id: scrim
      opacity: 1 - Math.min(1, swipe.offset / Math.max(1, card.height))
    }
    ListView {
      id: list
      y: 300
      width: parent.width
      height: 592
      model: 40
      boundsBehavior: Flickable.DragOverBounds
      delegate: Rectangle { width: list.width; height: 60 }
    }
  }

  // The dimmed area beside a sheet, over everything while a test shows it.
  ScrimTap { id: beside; anchors.fill: parent; visible: false; onTapped: view.tapped++ }

  // The Bluetooth page's swipe, over everything while a test shows it.
  BluetoothSwipe { id: bluetooth; anchors.fill: parent; visible: false }

  TestCase {
    name: "SheetSwipe"
    when: windowShown

    function init() { view.tapped = 0; beside.visible = false; bluetooth.visible = false; swipe.flickSpeed = 0.8; view.closed = 0; swipe.allowed = true; swipe.slideOut = 0; view.opened = true; view.sheet = ""; swipe.visible = false; swipe.visible = true; list.positionViewAtBeginning() }

    // Slow moves (16 ms apart), so only the distance counts.
    function slow(x, y, dy) {
      mousePress(view, x, y)
      for (var i = 1; i <= 10; i++) mouseMove(view, x, y + dy * i / 10, 16)
    }

    function drag(x, y, dy) {
      mousePress(view, x, y)
      for (var i = 1; i <= 10; i++) mouseMove(view, x, y + dy * i / 10)
      mouseRelease(view, x, y + dy)
      wait(50)
    }

    function test_swipeDownOnHeaderCloses() {
      drag(200, 100, 150)
      compare(view.closed, 1)
      // The closing card keeps its travel (slides on as it fades), and
      // drops it once hidden.
      verify(swipe.offset >= 140)
      swipe.visible = false
      compare(swipe.offset, 0)
      swipe.visible = true
    }
    function test_offsetFollowsFinger() {
      slow(200, 100, 50)
      compare(swipe.offset, 50)
      mouseRelease(view, 200, 150)
      compare(view.closed, 0)
      verify(swipe.offset > 0)  // springs back, not a jump
      tryCompare(swipe, "offset", 0)
    }
    function test_slow100Closes() {
      slow(200, 100, 100)
      mouseRelease(view, 200, 200)
      compare(view.closed, 1)
    }
    // Beside a sheet a tap closes it, a swipe that lifts there doesn't.
    function test_onlyATapBesideASheetCloses() {
      beside.visible = true
      drag(200, 100, 150)
      drag(200, 400, -150)
      compare(view.tapped, 0)
      // Back where it started: still a swipe.
      mousePress(view, 200, 100); mouseMove(view, 200, 200); mouseMove(view, 200, 100); mouseRelease(view, 200, 100)
      compare(view.tapped, 0)
      mouseClick(view, 200, 100)
      compare(view.tapped, 1)
      // A finger is never quite still.
      drag(200, 100, 5)
      compare(view.tapped, 2)
    }
    function test_quickFlickCloses() {
      swipe.flickSpeed = 0.1  // a busy machine stretches the moves
      mousePress(view, 200, 100)
      mouseMove(view, 200, 115, 10)
      mouseMove(view, 200, 140, 10)
      mouseRelease(view, 200, 140)
      compare(view.closed, 1)
    }
    // A new sheet arriving under the finger ends the drag.
    function test_resetMidDragClosesNothing() {
      mousePress(view, 200, 100)
      mouseMove(view, 200, 180, 16)
      verify(swipe.offset > 0)
      swipe.reset()
      compare(swipe.offset, 0)
      mouseMove(view, 200, 300, 16)
      compare(swipe.offset, 0)
      mouseRelease(view, 200, 300)
      compare(view.closed, 0)
      drag(200, 100, 150)
      compare(view.closed, 1)
    }
    // Fast, but held still before the finger lifts: not a flick.
    function test_quickThenHeldSpringsBack() {
      mousePress(view, 200, 100)
      mouseMove(view, 200, 115, 10)
      mouseMove(view, 200, 140, 10)
      wait(160)
      mouseRelease(view, 200, 140)
      compare(view.closed, 0)
      tryCompare(swipe, "offset", 0)
    }
    function test_slowShortSpringsBack() {
      slow(200, 100, 40)
      mouseRelease(view, 200, 140, Qt.LeftButton, Qt.NoModifier, 300)
      compare(view.closed, 0)
      tryCompare(swipe, "offset", 0)
    }
    function test_notAllowedKeepsCard() {
      swipe.allowed = false
      slow(200, 100, 150)
      compare(swipe.offset, 0)
      mouseRelease(view, 200, 250)
      compare(view.closed, 0)
    }
    // Closing the Bluetooth page would end a pairing in progress.
    function test_pairingKeepsBluetoothPage() {
      bluetooth.visible = true
      bluetooth.actionKind = "pair"
      drag(200, 100, 150)
      compare(bluetooth.closed, 0)
      compare(bluetooth.offset, 0)
      bluetooth.actionKind = ""
      drag(200, 100, 150)
      compare(bluetooth.closed, 1)
    }
    // 15 px stays under flickMin (20), so a fast move can never make it a flick.
    function test_shortSwipeSpringsBack() {
      drag(200, 100, 15)
      compare(view.closed, 0)
      tryCompare(swipe, "offset", 0)
    }
    function test_upwardSwipeDoesNotClose() {
      drag(200, 250, -200)
      compare(view.closed, 0)
    }
    function test_tapDoesNotClose() {
      mouseClick(view, 200, 100)
      compare(view.closed, 0)
    }
    function test_listKeepsItsDrag() {
      drag(200, 700, -300)
      compare(view.closed, 0)
      verify(list.contentY > 0)
    }
    function test_reopenDropsOffset() {
      drag(200, 100, 150)
      compare(view.closed, 1)
      view.opened = false
      verify(swipe.offset > 0)
      view.opened = true
      compare(swipe.offset, 0)
    }
    function test_reopenMidSpringBackDoesNotJump() {
      drag(200, 100, 15)
      verify(swipe.offset > 0)
      view.opened = false; view.opened = true
      compare(swipe.offset, 0)
      wait(200)
      compare(swipe.offset, 0)
    }
    function test_slideOutThenDismissed() {
      swipe.slideOut = 600
      drag(200, 100, 150)
      compare(view.closed, 0)  // still sliding
      tryCompare(view, "closed", 1)
      compare(swipe.offset, 600)
      view.opened = false; view.opened = true
      compare(swipe.offset, 0)
    }
    // QtTest only sends whole-pixel mouse positions, so the rounding is
    // checked on travel() directly with a touch's fractional ones.
    function test_offsetWholePixels() {
      swipe.startY = 100.4
      compare(swipe.travel(112.6), 12)
      compare(swipe.travel(137.3), 37)
      compare(swipe.travel(90), 0)
      swipe.startY = 0
    }
    function test_resetDuringSlideOut() {
      swipe.slideOut = 600
      drag(200, 100, 150)
      verify(swipe.offset < 600)  // mid-slide
      view.opened = false; view.opened = true
      compare(swipe.offset, 0)
      wait(250)
      compare(swipe.offset, 0)
      compare(view.closed, 0)
    }
    function test_scrimFollowsOffset() {
      slow(200, 100, 200)
      fuzzyCompare(scrim.opacity, 1 - 200 / card.height, 0.01)
      mouseRelease(view, 200, 300)
    }
    // While the finger is down the spring is off, so the card sits at
    // the finger's travel at once instead of easing after it.
    function test_noSpringWhileDragging() {
      mousePress(view, 200, 100)
      verify(swipe.dragging)
      mouseMove(view, 200, 130)
      compare(swipe.offset, 30)
      mouseMove(view, 200, 145)
      compare(swipe.offset, 45)
      verify(swipe.offset === Math.round(swipe.offset))
      mouseRelease(view, 200, 145)
      verify(!swipe.dragging)
    }
    function test_sheetChangeResets() {
      drag(200, 100, 150)
      verify(swipe.offset > 0)
      view.sheet = "actions"
      compare(swipe.offset, 0)
    }
  }
}
