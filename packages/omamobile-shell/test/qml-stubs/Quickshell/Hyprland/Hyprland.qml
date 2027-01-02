// SPDX-License-Identifier: MIT
pragma Singleton
import QtQuick

// Hyprland's windows: { wayland, address, workspace, title, lastIpcObject },
// its workspaces: { id, toplevels: { values } }, and its events: { name, data }.
QtObject {
  property QtObject toplevels: QtObject { property var values: [] }
  property QtObject workspaces: QtObject { property var values: [] }
  property var focusedWorkspace: null
  signal rawEvent(var event)
  function refreshToplevels() {}
}
