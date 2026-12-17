// SPDX-License-Identifier: MIT
import QtQuick
import "SwitcherLink.js" as SwitcherLink

// The launcher's in-process handle on recent apps (omamobile.switcher).
Item {
  id: client
  property var switcher: null
  Component.onCompleted: SwitcherLink.watch(client, function(s) { client.switcher = s })
  Component.onDestruction: SwitcherLink.unwatch(client)
}
