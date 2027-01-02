#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A wrapped info row (update sheet, mobile network) stays inside its own
height, so it can't cover the row above it. Run by test/all."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TEST = """// SPDX-License-Identifier: MIT
import QtQuick
import QtTest

Item {
    id: root
    width: 400
    height: 800
    QtObject {
        id: style
        property QtObject spacing: QtObject { property int lg: 8; property int md: 8; property int sm: 4 }
        property QtObject font: QtObject { property string family: "monospace"; property int iconLarge: 22; property int body: 14; property int caption: 12 }
    }
    QtObject { id: color; property color urgent: "red"; property QtObject popups: QtObject { property color text: "white" } }
    ROW
    Column {
        width: 400
        spacing: 12
        InfoRow { id: above; width: parent.width; glyph: "A"; text: "one line" }
        InfoRow { id: wrapped; width: parent.width; glyph: "B"; urgent: true }
        InfoRow { id: below; width: parent.width; glyph: "C"; text: "one line" }
    }
    TestCase {
        name: "InfoRow"
        when: windowShown
        function label(row) { return row.children[1] }
        function glyph(row) { return row.children[0] }
        function test_oneLineIsLevelWithItsGlyph() {
            compare(label(above).lineCount, 1);
            fuzzyCompare(label(above).y + label(above).height / 2, glyph(above).height / 2, 1);
        }
        function test_wrappedTextStaysInItsRow_data() {
            return [{ tag: "two lines", words: 20, lines: 2 }, { tag: "many lines", words: 120, lines: 5 }];
        }
        function test_wrappedTextStaysInItsRow(data) {
            wrapped.text = Array(data.words + 1).join("word ");
            tryVerify(function() { return label(wrapped).lineCount >= data.lines }, 1000, label(wrapped).lineCount + " lines");
            wait(50);
            verify(label(wrapped).y >= 0, "starts at " + label(wrapped).y);
            verify(label(wrapped).y + label(wrapped).height <= wrapped.height + 1, "ends in the row");
            verify(above.y + above.height <= wrapped.y && wrapped.y + wrapped.height <= below.y, "rows apart");
        }
    }
}
"""


def component(path):
    source = Path(path).read_text()
    start = source.index("  component InfoRow: Row {\n")
    end = source.index("\n  }\n", start) + 5
    return source[start:end].replace("Commons.Color.", "color.").replace("Style.", "style.")


def main():
    runner = next(filter(None, map(shutil.which, (
        "qmltestrunner6", "/usr/lib/qt6/bin/qmltestrunner",
        "/usr/lib64/qt6/bin/qmltestrunner", "qmltestrunner"))), None)
    if not runner:
        print("info-row: no qmltestrunner")
        return 77
    status = 0
    for path in sys.argv[1:]:
        with tempfile.TemporaryDirectory(prefix="info-row-") as directory:
            root = Path(directory)
            runtime = root / "runtime"
            runtime.mkdir(mode=0o700)
            (root / "tst_info_row.qml").write_text(TEST.replace("ROW", component(path), 1))
            env = os.environ.copy()
            env.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software",
                       QT_QPA_PLATFORMTHEME="generic", XDG_RUNTIME_DIR=str(runtime))
            env.pop("QT_PLUGIN_PATH", None)
            env.pop("QT_QPA_GENERIC_PLUGINS", None)
            result = subprocess.run([runner, "-input", str(root)], env=env,
                                    capture_output=True, text=True, timeout=30)
            print(path + "\n" + result.stdout + result.stderr, end="")
            status = status or result.returncode
    return status


if __name__ == "__main__":
    raise SystemExit(main())
