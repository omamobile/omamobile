#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify #1205 SystemClock wake refresh across Bar, QuickSettings, Home, and countdown.

Uses the production WakeLink.js, WakeLinkClient.qml, ClockWidget.qml,
AgendaWidget.qml, widgets/examples/countdown/Widget.qml, and the exact wake /
SystemClock blocks extracted from Bar.qml, QuickSettings.qml, and Home.qml under
qmltestrunner with stubbed Quickshell/SystemClock/Io (no D-Bus or compositor).
Exits 77 without qmltestrunner.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

here = Path(__file__).parent
pkg = here.parent
plugins = pkg / "plugins"


def extract_between(text, start_marker, end_marker):
    start = text.index(start_marker)
    end = text.index(end_marker, start)
    return text[start:end]


bar_src = (plugins / "omamobile.bar/Bar.qml").read_text()
bar_block = extract_between(
    bar_src,
    "  WakeLinkClient { id: wakeClient; autoWatch: false }",
    "  readonly property var networkDevices:",
)

qs_src = (plugins / "omamobile.quicksettings/QuickSettings.qml").read_text()
qs_block = extract_between(
    qs_src,
    "  Loader {\n    id: wakeLink",
    "  readonly property var battery:",
).replace("../omamobile.bar/", "omamobile.bar/")

home_src = (plugins / "omamobile.home/Home.qml").read_text()
home_block = extract_between(
    home_src,
    "  Loader {\n    id: wakeLink",
    "  // The app drawer (omamobile.launcher's root",
).replace("../omamobile.bar/", "omamobile.bar/")
widget_shown_line = '        if ("shown" in item) item.shown = Qt.binding(function() { return '
widget_shown_expr = extract_between(home_src, widget_shown_line, " })").split(widget_shown_line, 1)[1]

# Verify omamobile-widget check accepts the updated countdown example cleanly.
omamobile_widget = pkg / "bin/omamobile-widget"
with tempfile.TemporaryDirectory(prefix="countdown-check-") as cdir:
    cpath = Path(cdir)
    example_copy = cpath / "countdown"
    shutil.copytree(pkg / "widgets/examples/countdown", example_copy)
    env = os.environ.copy()
    env.update(
        HOME=str(cpath),
        OMARCHY_PATH=str(cpath / "no-omarchy"),
        OMAMOBILE_SHELL_SHARE=str(cpath / "no-share"),
        XDG_CACHE_HOME=str(cpath / "cache"),
    )
    chk = subprocess.run(
        [sys.executable, "-B", str(omamobile_widget), "check", str(example_copy)],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if chk.returncode != 0:
        sys.stderr.write(chk.stdout + chk.stderr)
        raise SystemExit("countdown example failed omamobile-widget check")

runner = (
    shutil.which("qmltestrunner6")
    or shutil.which("/usr/lib/qt6/bin/qmltestrunner")
    or shutil.which("/usr/lib64/qt6/bin/qmltestrunner")
)
if not runner:
    raise SystemExit(77)

BAR_HARNESS = (
    'import QtQuick\n'
    'import Quickshell\n'
    'import Quickshell.Io\n'
    'import "omamobile.bar"\n'
    'import "omamobile.bar/WakeLink.js" as WakeLink\n\n'
    'Item {\n'
    '  id: root\n'
    '  property alias clock: clock\n'
    '  property alias sleepWatch: sleepWatch\n'
    '  property alias wakeClient: wakeClient\n'
    + bar_block
    + '\n}\n'
)

QS_HARNESS = (
    'import QtQuick\n'
    'import Quickshell\n\n'
    'Item {\n'
    '  id: root\n'
    '  property bool opened: false\n'
    '  property alias clock: clock\n'
    '  property alias wakeLink: wakeLink\n'
    + qs_block
    + '\n}\n'
)

HOME_HARNESS = (
    'import QtQuick\n'
    'import Quickshell\n'
    'import "omamobile.home/HomeModel.js" as HomeModel\n\n'
    'Item {\n'
    '  id: root\n'
    '  property bool owlPanelOff: false\n'
    '  property bool appOnScreen: false\n'
    '  property var coveringLayers: ({})\n'
    '  property real drawerProgress: 0\n'
    '  property int blReloadCount: 0\n'
    '  QtObject {\n'
    '    id: blPower\n'
    '    function reload() { root.blReloadCount += 1 }\n'
    '  }\n'
    '  QtObject {\n'
    '    id: cell\n'
    '    readonly property bool shown: root.homeShown\n'
    '  }\n'
    + home_block
    + f'  readonly property bool widgetShown: {widget_shown_expr}\n'
    + '\n}\n'
)

TEST_QML = r'''import QtQuick
import QtTest
import Quickshell
import "omamobile.bar/WakeLink.js" as WakeLink
import "omamobile.home" as HomeWidgets
import "countdown" as Countdown

TestCase {
  id: test
  name: "SystemClockWake"

  Component { id: barComp; BarHarness {} }
  Component { id: qsComp; QsHarness {} }
  Component { id: homeComp; HomeHarness {} }
  Component { id: clockWidgetComp; HomeWidgets.ClockWidget {} }
  Component { id: agendaWidgetComp; HomeWidgets.AgendaWidget {} }
  Component { id: countdownComp; Countdown.Widget {} }

  function init() {
    WakeLink.clear()
    // 22:13 local time, so that the 25 h below cross one midnight in every time zone
    Quickshell.clockMs = new Date(2023, 10, 14, 22, 13, 20).getTime()
  }

  function make(c, props) {
    var o = createTemporaryObject(c, test, props || {})
    verify(o)
    return o
  }

  function test_prepareForSleepParsing() {
    var b = make(barComp)
    compare(b.parsePrepareForSleep('{"type":"b","data":[false]}'), true, "PrepareForSleep(false) wakes")
    compare(b.parsePrepareForSleep('{"type":"b","data":[true]}'), false, "PrepareForSleep(true) is ignored")
    compare(b.parsePrepareForSleep(""), false, "empty line ignored")
    compare(b.parsePrepareForSleep("not json"), false, "invalid json ignored")
    compare(b.sleepWatch.command.join(" "),
            "busctl --system --json=short wait org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager PrepareForSleep")
  }

  function test_barAndQuickSettingsRefreshOnPrepareForSleepFalse() {
    var b = make(barComp)
    var q = make(qsComp)
    var t0 = Quickshell.clockMs

    compare(b.clock.enabled, true, "bar clock starts enabled")
    compare(b.clock.date.getTime(), t0, "bar clock reads pre-suspend time")
    compare(q.clock.enabled, false, "quicksettings clock stays off while closed")

    // Simulate 27 minutes of deep/s2idle sleep while CLOCK_MONOTONIC paused.
    var t1 = t0 + 27 * 60 * 1000
    Quickshell.clockMs = t1
    compare(b.clock.date.getTime(), t0, "before wake signal, bar clock holds stale pre-suspend date")

    // Pre-sleep PrepareForSleep(true) must not pulse or refresh.
    b.sleepWatch.emitStdout('{"type":"b","data":[true]}')
    wait(10)
    compare(b.wakeClient.wakeCount, 0)
    compare(b.clock.date.getTime(), t0)

    // Resume PrepareForSleep(false) pulses WakeLink and re-arms sleepWatch on exit 0.
    b.sleepWatch.emitStdout('{"type":"b","data":[false]}')
    b.sleepWatch.finish(0)
    tryCompare(b.clock, "enabled", true, 500)
    compare(b.wakeClient.wakeCount, 1)
    compare(b.clock.date.getTime(), t1, "bar clock updates immediately on PrepareForSleep(false)")
    compare(b.sleepWatchFailures, 0)
    tryCompare(b.sleepWatch, "running", true, 500)

    // Opening QuickSettings enables its clock and picks up the current wall clock.
    q.opened = true
    compare(q.clock.enabled, true)
    compare(q.clock.date.getTime(), t1, "quicksettings clock updates immediately when opened")

    // Suspend while QuickSettings remained open: another PrepareForSleep(false) refreshes both.
    var t2 = t1 + 19 * 60 * 1000
    Quickshell.clockMs = t2
    compare(q.clock.date.getTime(), t1)
    b.sleepWatch.emitStdout('{"type":"b","data":[false]}')
    tryCompare(q.clock, "enabled", true, 500)
    compare(q.clock.date.getTime(), t2, "open quicksettings clock refreshes on PrepareForSleep(false)")
    compare(b.clock.date.getTime(), t2, "bar clock refreshes on second resume too")
  }

  function test_sleepWatchBacksOffWhenLogindUnavailable() {
    var b = make(barComp)
    for (var i = 0; i < 5; i++) b.sleepWatch.finish(1)
    compare(b.sleepWatchFailures, 5)
    compare(b.sleepWatch.running, false, "stops retrying after 5 failures without logind")
  }

  function test_homeWidgetsRefreshOnWakeEvenWhenBlPowerMissedSuspend() {
    var b = make(barComp)
    var h = make(homeComp)
    var cw = make(clockWidgetComp, { shown: Qt.binding(function() { return h.widgetShown }) })
    var aw = make(agendaWidgetComp, { shown: Qt.binding(function() { return h.widgetShown }) })
    var cd = make(countdownComp, {
      shown: Qt.binding(function() { return h.widgetShown }),
      settings: { date: "2027-01-01", title: "Target" }
    })

    var t0 = Quickshell.clockMs
    var clockCW = findChild(cw, "homeClockWidgetClock")
    var clockAW = findChild(aw, "agendaWidgetClock")
    var clockCD = findChild(cd, "countdownClock")
    verify(clockCW && clockAW && clockCD)

    compare(h.homeShown, true)
    compare(clockCW.date.getTime(), t0)
    compare(clockAW.date.getTime(), t0)
    compare(clockCD.date.getTime(), t0)
    var initialCountdownDays = cd.days

    // Simulate > 25 h suspend occurring inside the 2 s bl_power poll window
    // so owlPanelOff stayed false and shown never flipped during sleep.
    var t1 = t0 + 25 * 3600 * 1000
    Quickshell.clockMs = t1
    compare(h.homeShown, true)
    compare(clockCW.date.getTime(), t0, "ClockWidget stays stale before wake event")
    compare(clockAW.date.getTime(), t0, "AgendaWidget stays stale before wake event")
    compare(clockCD.date.getTime(), t0, "countdown stays stale before wake event")

    // PrepareForSleep(false) triggers WakeLink -> Home reloads bl_power and pulses widgetShown
    // without dropping homeShown or pausing Owl.
    b.sleepWatch.emitStdout('{"type":"b","data":[false]}')
    tryCompare(h, "wakeWaking", true, 200)
    compare(h.homeShown, true, "homeShown stays true during waking pulse")
    compare(h.owlPaused, false, "owlPaused stays false during waking pulse")
    compare(h.widgetShown, false, "widgetShown drops while waking pulse is active")
    tryCompare(h, "widgetShown", true, 500)

    compare(h.blReloadCount, 1, "Home reloads bl_power immediately on wake")
    compare(clockCW.date.getTime(), t1, "ClockWidget refreshes immediately on wake")
    compare(clockAW.date.getTime(), t1, "AgendaWidget refreshes immediately on wake")
    compare(clockCD.date.getTime(), t1, "countdown widget refreshes immediately on wake")
    compare(cd.days, initialCountdownDays - 1, "countdown day count updates after crossing midnight")
  }

  function test_barRefreshesWhenWakeLinkIsSplit() {
    var b = make(barComp)
    var t0 = Quickshell.clockMs
    compare(b.clock.date.getTime(), t0)

    // Simulate Bar.qml's WakeLinkClient registering in a separate WakeLink.js
    // instance (as observed on Pixel 7 Pro): clearing Bar.qml's WakeLink must
    // not stop Bar's own clock from refreshing on PrepareForSleep(false).
    WakeLink.clear()
    var t1 = t0 + 13 * 60 * 1000
    Quickshell.clockMs = t1
    b.sleepWatch.emitStdout('{"type":"b","data":[false]}')
    tryCompare(b.clock, "enabled", true, 500)
    compare(b.wakeClient.wakeCount, 1)
    compare(b.clock.date.getTime(), t1, "bar clock refreshes even when WakeLink.js is not shared")
  }

  function test_darkScreenUnblankAndDestroyedClient() {
    var h = make(homeComp, { owlPanelOff: true })
    var cw = make(clockWidgetComp, { shown: Qt.binding(function() { return h.widgetShown }) })
    var clockCW = findChild(cw, "homeClockWidgetClock")
    verify(clockCW)
    compare(h.homeShown, false)
    compare(h.widgetShown, false)
    compare(clockCW.enabled, false)

    // Sleep + dark wake: panel still off -> widgetShown stays false.
    var t1 = Quickshell.clockMs + 35 * 60 * 1000
    Quickshell.clockMs = t1
    WakeLink.notify()
    wait(10)
    compare(h.homeShown, false)
    compare(h.widgetShown, false)
    compare(clockCW.enabled, false)

    // Power button lights screen -> owlPanelOff becomes false -> clock refreshes immediately.
    h.owlPanelOff = false
    compare(h.homeShown, true)
    compare(h.widgetShown, true)
    compare(clockCW.enabled, true)
    compare(clockCW.date.getTime(), t1, "ClockWidget updates when screen turns back on")

    // Destroyed WakeLinkClient unregisters cleanly and notify() remains safe.
    var tempQs = qsComp.createObject(test)
    verify(tempQs)
    tempQs.destroy()
    wait(20)
    WakeLink.notify()
  }
}
'''

with tempfile.TemporaryDirectory(prefix="clock-wake-") as temporary:
    work = Path(temporary)
    (work / "runtime").mkdir(mode=0o700)
    shutil.copytree(plugins / "omamobile.bar", work / "omamobile.bar")
    shutil.copytree(plugins / "omamobile.home", work / "omamobile.home")
    shutil.copytree(pkg / "widgets/examples/countdown", work / "countdown")
    (work / "BarHarness.qml").write_text(BAR_HARNESS)
    (work / "QsHarness.qml").write_text(QS_HARNESS)
    (work / "HomeHarness.qml").write_text(HOME_HARNESS)
    (work / "tst_clock_wake.qml").write_text(TEST_QML)

    env = os.environ.copy()
    env.update(
        QT_QPA_PLATFORM="offscreen",
        QT_QUICK_BACKEND="software",
        QT_QPA_PLATFORMTHEME="generic",
        QML_DISABLE_DISK_CACHE="1",
        XDG_RUNTIME_DIR=str(work / "runtime"),
    )
    env.pop("QT_PLUGIN_PATH", None)
    env.pop("QT_QPA_GENERIC_PLUGINS", None)
    result = subprocess.run(
        [runner, "-import", str(here / "qml-stubs"), "-input", str(work / "tst_clock_wake.qml")],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if result.returncode != 0:
        sys.stdout.write(result.stdout)
        sys.stderr.write(result.stderr)
        raise SystemExit(1)
    passed = [line for line in result.stdout.splitlines() if line.startswith("PASS")]
    print("ok - system clock wake: %d Qt checks (Bar, QuickSettings, Home ClockWidget, AgendaWidget, countdown)" % len(passed))
