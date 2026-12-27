// SPDX-License-Identifier: MIT
import QtQuick

// Tells the OnePlus 7T Pro's bridge which ui-state frame its window has put
// on screen: after FRAME changes, the window's next presented frame
// (frameSwapped) reports it through presented(). The bridge tells the
// sensor the disc is lit only then, as stock's display driver did at the
// frame that showed the pressed disc (Fingerprint.qml, notePresented()).
Item {
  id: note

  property int frame: 0
  property bool active: false
  signal presented(int frame)

  property int armed: 0
  onFrameChanged: armed = frame

  Connections {
    target: note.Window.window
    enabled: note.active && note.armed > 0
    function onFrameSwapped() {
      if (note.armed <= 0) return
      note.presented(note.armed)
      note.armed = 0
    }
  }
}
