// SPDX-License-Identifier: MIT
import QtQuick
import "BackLink.js" as BackLink

// A surface's place in Back's list (BackLink.js says why it exists). Another
// plugin loads this file from here, beside BackLink.js, so every plugin
// shares the one script:
//
//   Loader {
//     source: Qt.resolvedUrl("../omamobile.back/BackLinkClient.qml")
//     onLoaded: {
//       item.name = "my sheet"
//       item.handler = function() { root.close() }
//       item.active = Qt.binding(function() { return root.opened })
//     }
//   }
//
// While `active` is true the handler is on the list; the moment it is false,
// or this item goes, it is off. `handler` does one level of Back and returns
// false only when it found nothing to do. `tier` is "surface", "overlay" for
// one on the Overlay layer, "keyboard" for the on-screen keyboard, or
// "on-keyboard" for what sits on it. A page also sets `takesKeyboard` (it has
// the keyboard focus, on demand) and `homeHandler`, which closes it fully for
// the swipe up from the bottom edge (BackLink.js, register, has the rest).
Item {
  id: client

  property bool active: false
  property var handler: null
  property string tier: "surface"
  property string name: ""
  property var homeHandler: undefined
  property bool takesKeyboard: false
  // The bottom px a page over the whole screen leaves out of its input
  // region, so the swipe reaches the launcher's strip under it.
  readonly property int homeBand: registered && typeof homeHandler === "function" ? band : 0
  // And what it leaves at the sides, for the back gesture's strips.
  readonly property int leftBand: registered ? sides.left : 0
  readonly property int rightBand: registered ? sides.right : 0
  // BackLink.js's, copied: a script's variable doesn't update a binding.
  property int band: BackLink.band
  property var sides: BackLink.sides
  // Whether it is on the list now, for the tests.
  property bool registered: false

  function run() {
    if (typeof client.handler !== "function") return false
    return client.handler() !== false
  }

  function sync() {
    if (client.active && typeof client.handler === "function") {
      client.registered = BackLink.register(client, client.run, client.tier, client.name,
                                            client.homeHandler, client.takesKeyboard)
    } else {
      BackLink.unregister(client)
      client.registered = false
    }
  }

  onActiveChanged: sync()
  onHandlerChanged: sync()
  onTierChanged: sync()
  onNameChanged: sync()
  onHomeHandlerChanged: sync()
  onTakesKeyboardChanged: sync()
  Component.onCompleted: BackLink.watch(client, function() { client.band = BackLink.band; client.sides = BackLink.sides })
  Component.onDestruction: { BackLink.unwatch(client); BackLink.unregister(client) }
}
