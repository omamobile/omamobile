// SPDX-License-Identifier: MIT
import QtQuick
import "ShadeLink.js" as ShadeLink

// A handle on quick settings (ShadeLink.js says why it exists) for
// omamobile.bar and omamobile.home, which load this file from here; `shade`
// is the sheet's root while it is loaded, else null.
Item {
  id: client
  property var shade: null
  Component.onCompleted: ShadeLink.watch(client, function(s) { client.shade = s })
  Component.onDestruction: ShadeLink.unwatch(client)
}
