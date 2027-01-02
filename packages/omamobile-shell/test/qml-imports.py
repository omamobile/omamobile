#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Every plugin QML file imports the Quickshell types it uses.

The other tests run pieces cut out of the plugins, never a whole file, so a
FileView without `import Quickshell.Io` passed them all and the plugin didn't
load on the phone. This reads the files as text and needs no Quickshell: the
types are listed below, from the qmltypes and qmldir files of Quickshell
0.3.2 (its private modules, `_Ipc` and the like, under the public one that
imports them). A type newer than the list isn't checked until it is added.
"""
from pathlib import Path
import re

TYPES = """
Quickshell BoundComponent ColorQuantizer DesktopAction DesktopEntries DesktopEntry EasingCurve
  Edges ElapsedTimer ExclusionMode FloatingWindow Intersection LazyLoader ObjectComparison
  ObjectModel PanelWindow PersistentProperties PopupAdjustment PopupAnchor PopupWindow
  QsMenuAnchor QsMenuButtonType QsMenuEntry QsMenuHandle QsMenuOpener QsWindow Quickshell
  QuickshellSettings Region RegionShape Reloadable Retainable RetainableLock Scope ScriptModel
  ShellRoot ShellScreen Singleton SystemClock TransformWatcher Variants
Quickshell.Bluetooth Bluetooth BluetoothAdapter BluetoothAdapterState BluetoothDevice
  BluetoothDeviceState
Quickshell.DBusMenu DBusMenuHandle DBusMenuItem
Quickshell.Hyprland GlobalShortcut Hyprland HyprlandEvent HyprlandFocusGrab HyprlandMonitor
  HyprlandToplevel HyprlandWindow HyprlandWorkspace
Quickshell.Io DataStream DataStreamParser FileView FileViewAdapter FileViewError
  FileViewInternal IpcHandler JsonAdapter JsonObject Process Socket SocketServer SplitParser
  StdioCollector
Quickshell.Networking ConnectionFailReason ConnectionState DeviceType Network
  NetworkBackendType NetworkConnectivity NetworkDevice Networking WifiDevice WifiDeviceMode
  WifiNetwork WifiSecurityType WiredDevice
Quickshell.Services.Greetd Greetd GreetdState
Quickshell.Services.Mpris Mpris MprisLoopState MprisPlaybackState MprisPlayer
Quickshell.Services.Notifications Notification NotificationAction NotificationCloseReason
  NotificationServer NotificationUrgency
Quickshell.Services.Pam PamContext PamError PamResult
Quickshell.Services.Pipewire Pipewire PwAudioChannel PwLink PwLinkGroup PwLinkState PwNode
  PwNodeAudio PwNodeLinkTracker PwNodePeakMonitor PwNodeType PwObjectTracker
Quickshell.Services.Polkit AuthFlow PolkitAgent
Quickshell.Services.SystemTray Category Status SystemTray SystemTrayItem
Quickshell.Services.UPower PerformanceDegradationReason PowerProfile PowerProfiles UPower
  UPowerDevice UPowerDeviceState UPowerDeviceType
Quickshell.Wayland BackgroundEffect IdleInhibitor IdleMonitor ScreencopyView ShortcutInhibitor
  Toplevel ToplevelManager WlSessionLock WlSessionLockSurface WlrKeyboardFocus WlrLayer
  WlrLayershell
Quickshell.Widgets ClippingRectangle ClippingWrapperRectangle ClippingWrapperRectangleInternal
  IconImage MarginWrapperManager WrapperItem WrapperManager WrapperMouseArea WrapperRectangle
"""

MODULES = {}
for entry in re.sub(r"\n  ", " ", TYPES.strip()).splitlines():
    module, *names = entry.split()
    for name in names:
        MODULES[name] = module

# Comments and strings, so a type named in one isn't a use of it.
QUIET = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|`(?:\\.|[^`\\])*`', re.S)
# `Type {`, `Type.member` (an enum, a singleton, an attached property) and
# `property Type name`.
USE = re.compile(r"(?<![\w.])([A-Z]\w*)(?=\s*\{|\.\w)|\bproperty\s+([A-Z]\w*)\s+\w")


def missing(text, siblings=()):
    """The (type, module) pairs a file uses without the import."""
    code = QUIET.sub(" ", text)
    imported = set(re.findall(r"^import ([\w.]+)(?: [\d.]+)?[ \t]*;?[ \t]*$", code, re.M))
    # The file's own names: a QML file beside it, an inline component, an alias.
    own = set(siblings) | set(re.findall(r"\bcomponent\s+(\w+)\s*:", code)) | set(re.findall(r"^import .* as (\w+)", code, re.M))
    used = {a or b for a, b in USE.findall(re.sub(r"(?m)^import .*$", "", code))} - own
    return sorted((name, MODULES[name]) for name in used if name in MODULES and MODULES[name] not in imported)


# The check itself: each way to use a type, and what isn't a use.
HEAD = "import QtQuick\nimport Quickshell\n"
assert missing(HEAD + "Item { FileView { path: root.path } }") == [("FileView", "Quickshell.Io")]
assert missing(HEAD + "import Quickshell.Io\nItem { FileView { } }") == []
assert missing("import Quickshell.Io\nProcess { }") == [], "an import line is no use of Quickshell"
assert missing(HEAD + "import Quickshell.Io as Io\nItem { FileView { } }") == [("FileView", "Quickshell.Io")]
assert missing(HEAD + "Item { WlrLayershell.layer: WlrLayer.Top }") == [("WlrLayer", "Quickshell.Wayland"), ("WlrLayershell", "Quickshell.Wayland")]
assert missing("import QtQuick\nItem { property ShellScreen s }") == [("ShellScreen", "Quickshell")]
assert missing(HEAD + '// FileView { }\nItem { property string a: "Process { }"; /* Hyprland.x */ }') == []
assert missing(HEAD + "Item { component Process: Item { } Process { } }") == []
assert missing(HEAD + "Item { Network { } }", ["Network"]) == []

plugins = Path(__file__).parent.parent / "plugins"
files = sorted(plugins.rglob("*.qml"))
assert files, "no plugin files"
bad = []
for path in files:
    text = path.read_text()
    siblings = [p.stem for p in path.parent.glob("*.qml")]
    bad += ["%s uses %s without `import %s`" % (path.relative_to(plugins), n, m) for n, m in missing(text, siblings)]
    # And on the real file: a FileView with its import taken out is found.
    if re.search(r"^\s*FileView \{", text, re.M):
        cut = re.sub(r"^import Quickshell\.Io\n", "", text, flags=re.M)
        assert ("FileView", "Quickshell.Io") in missing(cut, siblings), "%s: a missing Quickshell.Io goes unseen" % path.name
if bad:
    raise SystemExit("\n".join(bad))
print("ok - %d plugin files import the Quickshell types they use" % len(files))
