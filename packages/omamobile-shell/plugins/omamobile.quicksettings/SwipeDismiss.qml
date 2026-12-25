// SPDX-License-Identifier: MIT
import QtQuick
import qs.Commons

// A downward swipe on a card closes it, as the keyboard's language sheet
// does (LanguageSheet.qml): put it under the card's content, filling the
// card, in place of the MouseArea that swallows taps for the scrim. It
// still swallows taps. Lists and sliders above it keep their own drags
// (a list at its top keeps its pull-to-rescan), so the swipe comes from
// the header and the card's empty space. `offset` is the finger's travel
// (in the scene, so a card that moves with it doesn't halve it), for the
// card to follow. A pull past `threshold`, or a quick flick down past
// `flickMin`, closes; anything else springs back. `allowed: false` keeps
// the swipe off (taps are still swallowed).
MouseArea {
  id: swipe

  signal dismissed()

  property bool allowed: true
  property real threshold: Style.space(60)
  property real flickMin: Style.space(20)
  property real flickSpeed: 0.8  // scene px per ms, downward
  property real offset: 0
  property real startY: 0
  property real lastY: 0
  property real lastT: 0
  property real speed: 0
  // A short swipe springs back over 150 ms rather than jumping. A swipe
  // that closes keeps its offset, so the card slides on down as it fades
  // instead of snapping back to the top first; it resets once the card
  // is hidden.
  property bool springing: true
  property bool dragging: false
  // reset() under a finger ends that drag: the rest of it moves and closes
  // nothing, so a swipe begun on one sheet can't dismiss the next.
  property bool stale: false
  Behavior on offset {
    enabled: swipe.springing && !swipe.dragging
    NumberAnimation { duration: 150; easing.type: Easing.OutCubic }
  }
  // `slideOut` > 0: a closing swipe first slides the card that far down
  // (150 ms) and only then emits dismissed(), for a sheet that would
  // otherwise vanish on the spot.
  property real slideOut: 0
  NumberAnimation {
    id: outAnim
    target: swipe; property: "offset"
    duration: 150; easing.type: Easing.InCubic
    onFinished: swipe.dismissed()
  }
  function reset() { outAnim.stop(); stale = true; springing = false; offset = 0; springing = true }
  onVisibleChanged: if (!visible) reset()

  // Whole pixels: a touch's fractional scene y would draw the card blurred.
  function travel(y) { return Math.max(0, Math.round(y - startY)) }
  function sceneY(mouse) { return swipe.mapToItem(null, mouse.x, mouse.y).y }

  onPressed: function(mouse) {
    startY = sceneY(mouse); lastY = startY; lastT = Date.now(); speed = 0
    reset(); stale = false; dragging = true
  }
  onPositionChanged: function(mouse) {
    if (!allowed || stale) return
    var y = sceneY(mouse), t = Date.now()
    if (t > lastT) speed = (y - lastY) / (t - lastT)
    lastY = y; lastT = t
    offset = travel(y)
  }
  onReleased: {
    dragging = false
    // A finger that stopped before lifting is no flick.
    if (Date.now() - lastT > 100) speed = 0
    var close = allowed && !stale && (offset > threshold || (offset > flickMin && speed > flickSpeed))
    if (close && slideOut > offset) { outAnim.to = slideOut; outAnim.restart() }
    else if (close) swipe.dismissed()
    else offset = 0
  }
  onCanceled: { dragging = false; offset = 0 }
}
