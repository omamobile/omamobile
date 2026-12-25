// SPDX-License-Identifier: MIT
import QtQuick
import "BackLink.js" as BackLink

// The home swipe's view of the open pages (BackLink.js). omamobile.launcher
// loads this file from here, beside BackLink.js, so it shares the one list.
Item {
  id: client

  // How many open pages a swipe up from the bottom edge closes. Read a turn
  // later: a page going back to quick settings closes before the sheet opens,
  // and the strip that follows this must not unmap and map again in between.
  property int pages: 0
  // And whether any is open at all, one that has to stay too.
  property bool pageUp: false
  // The page strip's height.
  readonly property int band: BackLink.HOME_BAND
  // Set by the launcher: how far up its home strip's pill reaches while that
  // strip is up, 0 while it isn't.
  property int homeStripReach: 0
  onHomeStripReachChanged: BackLink.setBand(homeStripReach)

  // "closed", "held" or "" (BackLink.home).
  function home() { return BackLink.home() }
  function read() { client.pages = BackLink.pages(); client.pageUp = BackLink.openPages() > 0 }

  Component.onCompleted: {
    BackLink.watch(client, function() { Qt.callLater(client.read) })
    read()
  }
  Component.onDestruction: BackLink.unwatch(client)
}
