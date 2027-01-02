// SPDX-License-Identifier: MIT
import QtQuick
import Quickshell
import Quickshell.Services.UPower
import qs.Commons
import qs.Commons as Commons

// Battery level, charging state and time left, from UPower's display device.
Item {
  id: widget
  // The home screen's catalog (Home.qml's tr), English without a home.
  function tr(key, english) { return home ? home.tr(key, english) : english }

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
    return h > 0 ? widget.tr("battery.hoursMinutes", "%1 h %2 min").replace("%1", function() { return h }).replace("%2", function() { return m })
      : widget.tr("battery.minutes", "%1 min").replace("%1", function() { return m })
  }

  readonly property string detail: !present ? widget.tr("battery.none", "No battery")
    : full ? widget.tr("battery.full", "Full")
    : charging ? (duration(seconds) ? widget.tr("battery.fullIn", "Full in %1").replace("%1", function() { return duration(seconds) }) : widget.tr("battery.charging", "Charging"))
    : discharging ? (duration(seconds) ? widget.tr("battery.left", "%1 left").replace("%1", function() { return duration(seconds) }) : widget.tr("battery.onBattery", "On battery"))
    : battery.state === UPowerDeviceState.PendingCharge ? widget.tr("battery.waitingCharge", "Waiting to charge")
    : battery.state === UPowerDeviceState.PendingDischarge ? widget.tr("battery.waitingDischarge", "Waiting to discharge")
    : battery.state === UPowerDeviceState.Empty ? widget.tr("battery.empty", "Empty")
    : widget.tr("battery.unknown", "Charging status unknown")

  readonly property color levelColor: percent >= 0 && percent <= 15 && !charging ? Commons.Color.urgent : Commons.Color.accent
  readonly property bool compact: width < 100

  Row {
    anchors.centerIn: parent
    spacing: Style.spacing.xl
    visible: !widget.compact

    // A battery outline filled to the level.
    Item {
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
      anchors.verticalCenter: parent.verticalCenter
      spacing: Style.spacing.xxs

      Text {
        textFormat: Text.PlainText
        text: (widget.percent >= 0 ? widget.percent + "%" : "–") + (widget.charging && !widget.full ? " 󱐋" : "")
        color: widget.home ? widget.home.foreground : "white"
        font.family: Style.font.family
        font.pixelSize: Style.font.displayLarge
      }
      Text {
        textFormat: Text.PlainText
        text: widget.detail
        color: widget.home ? widget.home.dimForeground : "white"
        font.family: Style.font.family
        font.pixelSize: Style.font.body
      }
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
