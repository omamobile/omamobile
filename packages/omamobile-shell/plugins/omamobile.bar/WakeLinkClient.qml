// SPDX-License-Identifier: MIT
import QtQuick
import "WakeLink.js" as WakeLink

// Watches shared resume events in the shell's QML engine. When notified,
// `waking` pulses true then false on the next event-loop turn so any
// `SystemClock { enabled: ... && !waking }` disables and re-enables, reading
// the wall clock immediately after suspend.
Item {
  id: client

  property bool waking: false
  property int wakeCount: 0
  property int wakeToken: 0
  property bool alive: true
  // Set false by Bar.qml, which calls trigger() directly so it never depends
  // on WakeLink.js sharing a single module instance with its own client.
  property bool autoWatch: true

  function trigger() {
    if (!alive) return
    var token = ++wakeToken
    wakeCount += 1
    waking = true
    Qt.callLater(function() {
      if (client.alive && client.wakeToken === token) client.waking = false
    })
  }

  Component.onCompleted: if (autoWatch) WakeLink.watch(client, function() { client.trigger() })
  Component.onDestruction: { alive = false; if (autoWatch) WakeLink.unwatch(client) }
}
