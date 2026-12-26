// SPDX-License-Identifier: MIT
import QtQuick
import QtTest
import qs.Commons
import "home" as Home

Item {
  id: root
  width: 480; height: 320
  readonly property string shots: "@SHOTS@"

  Rectangle { anchors.fill: widget; color: "#1a1b26" }
  Home.WeatherWidget {
    id: widget
    home: homeStub
    entry: ({ id: "w1", config: root.config })
  }
  property var config: ({})
  // Its cache has a fresh reading for the place of the forecast rows, so
  // nothing is asked for.
  QtObject {
    id: homeStub
    property color foreground: "white"
    property color dimForeground: "#a0a8c0"
    function widgetCache(id) {
      return { key: "10.5,20.5,celsius", at: Date.now() - 120000, data: { temperature: -12, code: 95, high: 14, low: -13 } }
    }
    function setWidgetCache(id, reading) {}
  }
  readonly property var geo: {
    for (var i = 0; i < widget.children.length; i++) if (widget.children[i].failure !== undefined) return widget.children[i]
    return null
  }

  // Every text on show below `item`.
  function texts(item) {
    var out = []
    for (var i = 0; i < item.children.length; i++) {
      var c = item.children[i]
      if (!c.visible) continue
      if (c.text !== undefined && c.paintedWidth !== undefined && c.text !== "") out.push(c)
      out = out.concat(texts(c))
    }
    return out
  }

  TestCase {
    name: "WeatherWidget"
    when: windowShown

    function test_messagesStayInside_data() {
      // Cells of a 480x1040 screen upright (120 x 154) and on its side
      // (173 x 91) and of a 420x935 one (105 x 136, 155 x 76), less the gaps.
      var sizes = [["small phone smallest", 194, 120], ["small phone normal", 404, 120], ["small phone sideways smallest", 295, 60],
        ["smallest", 228, 142], ["normal", 468, 142], ["largest", 468, 296], ["sideways smallest", 334, 79], ["sideways normal", 680, 79]]
      var fonts = [["small text", 12], ["normal text", 14], ["large text", 20], ["largest text", 28]]
      var said = [["location off", "Location is off"], ["no position", "No position found"], ["finding", ""], ["weather off", null], ["forecast", "forecast"]]
      var rows = []
      sizes.forEach(function(s) { fonts.forEach(function(f) { said.forEach(function(m) {
        rows.push({ tag: s[0] + ", " + f[0] + ", " + m[0], w: s[1], h: s[2], px: f[1], failure: m[1] })
      }) }) })
      return rows
    }
    function test_messagesStayInside(row) {
      Style.font.body = row.px
      Style.font.title = Math.round(row.px * 1.167)
      Style.font.displayLarge = Math.round(row.px * 2.333)
      var forecast = row.failure === "forecast"
      root.config = forecast ? { enabled: true, useLocation: false, place: "Example Town", latitude: 10.5, longitude: 20.5, units: "celsius" }
        : { enabled: row.failure !== null, useLocation: true, place: "", latitude: null, longitude: null }
      widget.width = row.w
      widget.height = row.h
      root.geo.failure = row.failure || ""
      wait(30) // the Row and Column place their items on the next frame
      var shown = root.texts(widget)
      verify(shown.length >= 1)
      shown.forEach(function(t) {
        // What is painted, not the item: a line wider than its item runs over it.
        var left = t.horizontalAlignment === Text.AlignHCenter ? (t.width - t.paintedWidth) / 2 : 0
        var p = t.mapToItem(widget, left, 0)
        var where = "\"" + t.text + "\" at " + [p.x, p.y, t.paintedWidth, t.paintedHeight].map(Math.round).join(",") + " in " + row.w + "x" + row.h
        verify(p.x >= 0 && p.x + t.paintedWidth <= row.w, where)
        verify(p.y >= -1 && p.y + t.paintedHeight <= row.h + 1, where)
        if (row.failure && !forecast && row.px === 14 && row.w > 400 && row.h > 100) verify(!t.truncated, "shown whole: " + where)
      })
      if (forecast) {
        compare(shown[1].text, "-12°C")
        // The line with the reading's age is dropped only when there is no room.
        if (row.h > 100 || row.px <= 14) compare(shown.length, 3)
      } else if (row.failure) compare(shown[1].text, row.failure + ". Tap to name a place.")
      if (root.shots) {
        var image = grabImage(widget.parent)
        image.save(root.shots + "/" + row.tag.replace(/[ ,]+/g, "-") + ".png")
      }
    }
  }
}
