// SPDX-License-Identifier: MIT
import QtQuick
import "HomeModel.js" as HomeModel

// The home screen's pages, swiped sideways. The drag is the ListView's own,
// so the pages follow the finger 1:1, under a mouse as under a finger; the
// settle is this file's. With StrictlyEnforceRange the ListView settled
// through its highlight animation, which starts from rest whatever the
// finger was doing (the page stopped, then sped up), and a short flick
// needed a long way to turn the page. Here a release settles on
// HomeModel.pageAfterSwipe's page (a flick of 300 px/s turns it, slower the
// nearer page wins) with one Easing.OutCubic slide of 120-250 ms that
// starts at the finger's speed (HomeModel.settleMs): no stop, no
// overshoot, nothing laid out again, only contentX moves.
//
// `page` is the page on screen, or the one a slide is going to; goTo(i,
// animate) is the way to change it.
ListView {
  id: pager

  orientation: ListView.Horizontal
  boundsBehavior: Flickable.StopAtBounds
  snapMode: ListView.NoSnap
  highlightRangeMode: ListView.NoHighlightRange
  // The neighbours are built and kept, so a swipe never waits for one.
  cacheBuffer: width * 2

  property int page: 0
  // A finger moves the pages, or they slide to a page.
  readonly property bool swiping: moving || settle.running
  readonly property bool settling: settle.running

  // The finger's recent positions, for its speed at release, from the
  // moment it touches: the ListView starts to follow only past the drag
  // threshold, and a quick flick is over by the move after that. An icon or
  // a widget that takes the press keeps it from `finger`: then they are the
  // pages' scroll positions, from the ListView's first move.
  property var samples: []
  // The time (ms) the speed is measured by; the tests set their own.
  property var clock: function() { return Date.now() }

  function pageX(i) { return originX + i * width }

  function clampPage(i) { return Math.max(0, Math.min(count - 1, Math.round(Number(i) || 0))) }

  function goTo(index, animate) {
    var i = clampPage(index)
    if (animate === false || width <= 0) {
      settle.stop()
      page = i
      contentX = pageX(i)
      currentIndex = i
      return
    }
    slideTo(i, 0)
  }

  function slideTo(index, speed) {
    settle.stop()
    page = clampPage(index)
    var to = pageX(page)
    var ms = HomeModel.settleMs(to - contentX, width, speed)
    if (ms <= 0) {
      contentX = to
      currentIndex = page
      return
    }
    settle.from = contentX
    settle.to = to
    settle.duration = ms
    settle.start()
  }

  NumberAnimation {
    id: settle
    target: pager
    property: "contentX"
    easing.type: Easing.OutCubic
    // The page settled on is the current item too, so a model change (a
    // page added or removed) keeps the view where it is.
    onFinished: pager.currentIndex = pager.page
  }

  onDraggingChanged: {
    if (!dragging) return
    finger.followed = true
    settle.stop()
    if (!finger.active) samples = HomeModel.addSample([], pager.clock(), contentX)
  }
  onContentXChanged: if (dragging && !finger.active) HomeModel.addSampleInPlace(samples, pager.clock(), contentX)
  onDragEnded: letGo(finger.active)
  // `tracked`: the samples are the finger's, not the pages'.
  function letGo(tracked) {
    var speed = HomeModel.speedOf(samples, pager.clock())
    // A flick counts from where the finger is: in its first moves the pages
    // still lag it by the drag threshold, or haven't moved yet.
    var flick = tracked && Math.abs(speed) >= HomeModel.PAGE_FLING && samples.length > 0
    var x = flick ? finger.fromX + samples[samples.length - 1].pos - finger.pressPos : contentX
    slideTo(HomeModel.pageAfterSwipe(x - originX, width, count, speed), speed)
  }
  PointHandler {
    id: finger
    property bool followed: false
    // Where the pages and the finger were as it touched.
    property real fromX: 0
    property real pressPos: 0
    onActiveChanged: {
      if (active) {
        followed = false
        fromX = pager.contentX
        pressPos = -point.scenePosition.x
        pager.samples = HomeModel.addSample([], pager.clock(), -point.scenePosition.x)
        return
      }
      // Over in one move: the ListView never followed it.
      var dx = Math.abs(point.scenePosition.x - point.scenePressPosition.x)
      var dy = Math.abs(point.scenePosition.y - point.scenePressPosition.y)
      if (!followed && pager.interactive && dx > dragThreshold && dx > dy) pager.letGo(true)
    }
    onPointChanged: {
      if (!active) return
      var x = -point.scenePosition.x, last = pager.samples[pager.samples.length - 1]
      if (!last || last.pos !== x) HomeModel.addSampleInPlace(pager.samples, pager.clock(), x)
    }
  }
  // The ListView's own flick would carry on past the page: the slide above
  // has already taken over.
  onFlickStarted: cancelFlick()

  // A new width (the phone turned) or a page more or fewer: back onto the
  // page, after the ListView has laid itself out again.
  function realign() {
    if (settle.running || dragging) return
    if (page > count - 1) page = Math.max(0, count - 1)
    contentX = pageX(page)
    currentIndex = page
  }
  onWidthChanged: Qt.callLater(realign)
  // Held off a touch, perhaps one it had begun to follow: back onto the
  // page, and the rest of that touch is not the pager's, wherever it goes.
  onInteractiveChanged: {
    if (interactive) return
    finger.followed = true
    Qt.callLater(realign)
  }
  onCountChanged: Qt.callLater(realign)
}
