// SPDX-License-Identifier: MIT
import QtQuick

QtObject {
  property bool waitForEnd: true
  property string text: ""
  signal streamFinished()
  function feed(chunk) { text += String(chunk) }
  function finish() { streamFinished() }
}
