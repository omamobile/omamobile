// SPDX-License-Identifier: MIT
import QtQuick
import Quickshell
import Quickshell.Services.UPower
import qs.Commons
import qs.Commons as Commons

// Battery level, charging state and time left, from UPower's display device.
Item {
  id: widget

  property var home: null
  property var entry: null
  property bool editing: false

  readonly property var battery: UPower.displayDevice
  readonly property bool present: !!battery && battery.isPresent === true
  readonly property int percent: present ? Math.round(battery.percentage * 100) : -1
  readonly property bool charging: present && battery.state === UPowerDeviceState.Charging
  readonly property bool discharging: present && battery.state === UPowerDeviceState.Discharging
  readonly property bool full: present && battery.state === UPowerDeviceState.FullyCharged
  readonly property real seconds: charging ? battery.timeToFull : discharging ? battery.timeToEmpty : 0

  // "" when there is no time to show. That includes 100 hours and more: on a
  // cable that covers nearly all of the phone's use, UPower divides the energy
  // left by almost nothing ("823 h 59 min left").
  function duration(s) {
    if (!s || s <= 0) return ""
    var minutes = Math.round(s / 60), h = Math.floor(minutes / 60), m = minutes % 60
    if (h >= 100) return ""
    // No-break spaces: a wrapped line keeps each number with its unit.
    return h > 0 ? h + "\u00a0h " + m + "\u00a0min" : m + "\u00a0min"
  }

  readonly property string detail: !present ? "No battery"
    : full ? "Full"
    : charging ? (duration(seconds) ? "Full in " + duration(seconds) : "Charging")
    : discharging ? (duration(seconds) ? duration(seconds) + " left" : "On battery")
    : battery.state === UPowerDeviceState.PendingCharge ? "Waiting to charge"
    : battery.state === UPowerDeviceState.PendingDischarge ? "Waiting to discharge"
    : battery.state === UPowerDeviceState.Empty ? "Empty"
    : "Charging status unknown"

  readonly property color levelColor: percent >= 0 && percent <= 15 && !charging ? Commons.Color.urgent : Commons.Color.accent
  readonly property string level: (percent >= 0 ? percent + "%" : "–") + (charging && !full ? " 󱐋" : "")
  readonly property real pad: Style.spacing.lg
  // Three layouts, by the card's size alone, so it doesn't change with the
  // charge: the outline beside the text; stacked where that would touch the
  // edges (on its side the home screen gives the widget one cell of about
  // 120 px); and in a small cell the number over a bar.
  readonly property bool compact: width < 100 || height < numberMetrics.height + detailMetrics.height + Style.spacing.xl * 2
  readonly property bool stacked: !compact && width < outline.width + fullRow.spacing + numberMetrics.advanceWidth + pad * 2

  TextMetrics {
    id: numberMetrics
    text: "100% 󱐋"
    font.family: Style.font.family
    font.pixelSize: Style.font.displayLarge
  }
  TextMetrics {
    id: detailMetrics
    text: widget.detail
    font.family: Style.font.family
    font.pixelSize: Style.font.body
  }

  Row {
    id: fullRow
    anchors.centerIn: parent
    spacing: Style.spacing.xl
    visible: !widget.compact && !widget.stacked

    // A battery outline filled to the level.
    Item {
      id: outline
      width: 22
      height: 40
      anchors.verticalCenter: parent.verticalCenter

      Rectangle {
        anchors.horizontalCenter: parent.horizontalCenter
        width: 10; height: 4; y: 0
        radius: Math.min(Style.cornerRadius, 1)
        color: widget.home ? widget.home.dimForeground : "white"
      }
      Rectangle {
        id: shell
        y: 4; width: parent.width; height: parent.height - 4
        radius: Math.min(Style.cornerRadius, 4)
        color: "transparent"
        border.width: 2
        border.color: widget.home ? widget.home.dimForeground : "white"

        Rectangle {
          anchors.bottom: parent.bottom
          anchors.horizontalCenter: parent.horizontalCenter
          anchors.bottomMargin: 4
          width: parent.width - 8
          height: Math.max(0, (parent.height - 8) * Math.max(0, widget.percent) / 100)
          radius: Math.min(Style.cornerRadius, 2)
          color: widget.levelColor
        }
      }
    }

    Column {
      readonly property real room: widget.width - widget.pad * 2 - outline.width - fullRow.spacing
      anchors.verticalCenter: parent.verticalCenter
      spacing: Style.spacing.xxs

      Text {
        textFormat: Text.PlainText
        text: widget.level
        color: widget.home ? widget.home.foreground : "white"
        font.family: Style.font.family
        font.pixelSize: Style.font.displayLarge
      }
      Text {
        // A long line gets the smaller size first, then wraps.
        readonly property bool tight: detailMetrics.advanceWidth > parent.room
        width: tight ? parent.room : Math.ceil(detailMetrics.advanceWidth)
        textFormat: Text.PlainText
        text: widget.detail
        color: widget.home ? widget.home.dimForeground : "white"
        font.family: Style.font.family
        font.pixelSize: tight ? Style.font.bodySmall : Style.font.body
        wrapMode: Text.WordWrap
        maximumLineCount: 2
        elide: Text.ElideRight
      }
    }
  }

  // Stacked: no outline and no bolt, the bar and the words say as much.
  Column {
    anchors.centerIn: parent
    width: widget.width - widget.pad * 2
    visible: widget.stacked
    spacing: Style.spacing.xxs

    Text {
      width: parent.width
      horizontalAlignment: Text.AlignHCenter
      textFormat: Text.PlainText
      text: widget.percent >= 0 ? widget.percent + "%" : "–"
      color: widget.home ? widget.home.foreground : "white"
      font.family: Style.font.family
      font.pixelSize: Style.font.displayLarge
    }
    Text {
      width: parent.width
      horizontalAlignment: Text.AlignHCenter
      textFormat: Text.PlainText
      text: widget.detail
      color: widget.home ? widget.home.dimForeground : "white"
      font.family: Style.font.family
      font.pixelSize: Style.font.bodySmall
      wrapMode: Text.WordWrap
      maximumLineCount: widget.height < 90 ? 1 : 2
      elide: Text.ElideRight
    }
    Item { width: 1; height: Style.spacing.sm }
    Rectangle {
      anchors.horizontalCenter: parent.horizontalCenter
      width: widget.width * 0.6; height: 4; radius: Math.min(Style.cornerRadius, 2)
      color: Qt.rgba(1, 1, 1, 0.2)
      Rectangle { width: parent.width * Math.max(0, widget.percent) / 100; height: parent.height; radius: Math.min(Style.cornerRadius, 2); color: widget.levelColor }
    }
  }

  // One cell: just the number over a level bar.
  Column {
    anchors.centerIn: parent
    visible: widget.compact
    spacing: Style.spacing.sm

    Text {
      anchors.horizontalCenter: parent.horizontalCenter
      textFormat: Text.PlainText
      text: widget.percent >= 0 ? widget.percent + "%" : "–"
      color: widget.home ? widget.home.foreground : "white"
      font.family: Style.font.family
      font.pixelSize: Style.font.heading
    }
    Rectangle {
      width: widget.width * 0.6; height: 4; radius: Math.min(Style.cornerRadius, 2)
      color: Qt.rgba(1, 1, 1, 0.2)
      Rectangle { width: parent.width * Math.max(0, widget.percent) / 100; height: parent.height; radius: Math.min(Style.cornerRadius, 2); color: widget.levelColor }
    }
  }
}
