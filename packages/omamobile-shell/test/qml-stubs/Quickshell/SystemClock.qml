// SPDX-License-Identifier: MIT
import QtQuick

// Stand-in for Quickshell's SystemClock: reads Quickshell.clockMs on creation
// when enabled and whenever re-enabled, modelling the pre-suspend stale `date`
// across suspend until `enabled` cycles false -> true.
QtObject {
  id: clock
  enum Precision { Hours, Minutes, Seconds }
  property int precision: SystemClock.Seconds
  property bool enabled: true
  property date date: new Date(Quickshell.clockMs)
  property int refreshCount: 0

  Component.onCompleted: {
    if (enabled) {
      date = new Date(Quickshell.clockMs)
      refreshCount += 1
    }
  }
  onEnabledChanged: {
    if (enabled) {
      date = new Date(Quickshell.clockMs)
      refreshCount += 1
    }
  }
}
