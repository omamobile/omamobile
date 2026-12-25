// SPDX-License-Identifier: MIT
import QtQuick

QtObject {
  property string path: ""
  property bool watchChanges: false
  property bool printErrors: true
  property bool blockLoading: false
  property string stubText: ""
  signal loaded()
  signal loadFailed()
  signal fileChanged()
  function text() { return stubText }
  function reload() { loaded() }
}
