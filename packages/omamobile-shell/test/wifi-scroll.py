#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise WifiPanel's production syncRows() scroll preservation in Qt."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def block_end(text, start):
    depth = 0
    for idx in range(start, len(text)):
        if text[idx] == "{":
            depth += 1
        elif text[idx] == "}":
            depth -= 1
            if depth == 0:
                return idx + 1
    raise AssertionError("unterminated block")


def main():
    here = Path(__file__).parent
    plugin = here.parent / "plugins" / "omamobile.quicksettings"
    source = (plugin / "WifiPanel.qml").read_text()
    start = source.index("  function syncRows(force) {")
    sync_fn = source[start:block_end(source, source.index("{", start))]
    assert "onMovingChanged: if (!moving && root.opened) root.syncRows(false)" in source
    assert "readonly property var rowHeights:" in source

    runner = (
        shutil.which("qmltestrunner6")
        or shutil.which("/usr/lib/qt6/bin/qmltestrunner")
        or shutil.which("/usr/lib64/qt6/bin/qmltestrunner")
        or shutil.which("qmltestrunner")
    )
    if not runner:
        print("wifi-scroll: no qmltestrunner")
        return 77

    template = (here / "wifi-scroll.qml.in").read_text()
    if template.count("SYNC_ROWS") != 1:
        raise RuntimeError("Unexpected wifi-scroll template")

    with tempfile.TemporaryDirectory(prefix="wifi-scroll-") as directory:
        root = Path(directory)
        runtime = root / "runtime"
        runtime.mkdir(mode=0o700)
        shutil.copy2(plugin / "WifiModel.js", root / "WifiModel.js")
        (root / "WifiSecurityType.qml").write_text(
            "import QtQuick\nQtObject {\n"
            "  enum Security { Open = 10, Owe = 9, Wpa2 = 3 }\n"
            "}\n"
        )
        (root / "qmldir").write_text("WifiSecurityType 1.0 WifiSecurityType.qml\n")
        test = root / "tst_wifi_scroll.qml"
        test.write_text(template.replace("SYNC_ROWS", sync_fn))
        env = os.environ.copy()
        env.update(
            QT_QPA_PLATFORM="offscreen",
            QT_QUICK_BACKEND="software",
            QT_QPA_PLATFORMTHEME="generic",
            QML_DISABLE_DISK_CACHE="1",
            XDG_RUNTIME_DIR=str(runtime),
        )
        env.pop("QT_PLUGIN_PATH", None)
        env.pop("QT_QPA_GENERIC_PLUGINS", None)
        result = subprocess.run([runner, "-input", str(test)], env=env, capture_output=True, text=True, timeout=15)
        print(result.stdout + result.stderr, end="")
        return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
