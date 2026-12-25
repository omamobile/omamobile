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

  function trigger() {
    if (!alive) return
    var token = ++wakeToken
    wakeCount += 1
    waking = true
    Qt.callLater(function() {
      if (client.alive && client.wakeToken === token) client.waking = false
    })
  }

  Component.onCompleted: WakeLink.watch(client, function() { client.trigger() })
  Component.onDestruction: { alive = false; WakeLink.unwatch(client) }
}
