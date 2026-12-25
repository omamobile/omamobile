#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Test Fingerprint.qml's bounded startup poll and late-appearing sensor check:
1. Run the real shell probe extracted from stackCheck against synthetic runner,
   root, /dev/trusty-ipc-dev0, and fprintd-list trees.
2. Splice the production startup-poll block into test/fp-poll.qml.in and run
   it under qmltestrunner offscreen (exits 77 if qmltestrunner is missing)."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
plugin = here.parent / "plugins" / "omamobile.fingerprint"


def extract_probe_script(source):
    match = re.search(
        r'id:\s*stackCheck\b.*?command:\s*\[\s*"sh",\s*"-c",\s*(.*?),\s*"sh",',
        source,
        re.S,
    )
    if not match:
        raise RuntimeError("Could not find stackCheck command in Fingerprint.qml")
    literals = re.findall(r'"((?:[^"\\]|\\.)*)"', match.group(1))
    if not literals:
        raise RuntimeError("Could not parse stackCheck shell string")
    return "".join(bytes(lit, "utf-8").decode("unicode_escape") for lit in literals)


def run_probe(script, runner_arg, fake_bin):
    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:/usr/bin:/bin"
    env["USER"] = "tester"
    res = subprocess.run(["sh", "-c", script, "sh", runner_arg], env=env, capture_output=True, text=True, timeout=10)
    return res.returncode


def test_shell_probe(source):
    raw_script = extract_probe_script(source)
    with tempfile.TemporaryDirectory(prefix="fp-probe-") as tmpdir:
        base = Path(tmpdir)
        fp_dir = base / "fp"
        dev_dir = base / "dev"
        fake_bin = base / "bin"
        fp_dir.mkdir()
        dev_dir.mkdir()
        fake_bin.mkdir()

        script = re.sub(
            r"/dev/(?!null\b)",
            f"{dev_dir}/",
            raw_script.replace("/usr/lib/omamobile-fp", str(fp_dir)),
        )

        # Fake fprintd-list controlled by marker file.
        fprintd = fake_bin / "fprintd-list"
        marker = base / "fprintd-ok"
        fprintd.write_text(f"#!/bin/sh\n[ -e '{marker}' ]\n")
        fprintd.chmod(0o755)

        # 1. No runner installed -> exit 1 (never poll).
        assert run_probe(script, "", fake_bin) == 1, "missing runner must exit 1"

        # 2. Runner installed without provisioned vendor root -> exit 1.
        runner = fp_dir / "omamobile-fp-chroot"
        runner.write_text("#!/bin/sh\nexit 0\n")
        runner.chmod(0o755)
        assert run_probe(script, "", fake_bin) == 1, "missing vendor root must exit 1"

        # 3. Runner + vendor root present, no hardware node and no fprintd device -> exit 2 (retryable).
        (fp_dir / "root").mkdir()
        assert run_probe(script, "", fake_bin) == 2, "absent trusty/sensor device must exit 2"

        # 4. /dev/trusty-ipc-dev0 appears late (symlink to /dev/null satisfies -c without root) -> exit 0.
        trusty = dev_dir / "trusty-ipc-dev0"
        trusty.symlink_to("/dev/null")
        assert run_probe(script, "", fake_bin) == 0, "late-appearing /dev/trusty-ipc-dev0 must exit 0"
        trusty.unlink()
        assert run_probe(script, "", fake_bin) == 2, "removing device returns to exit 2"

        # 5. fprintd-list reports a reader -> exit 0.
        marker.touch()
        assert run_probe(script, "", fake_bin) == 0, "working fprintd-list must exit 0"
        marker.unlink()

        # 6. Explicit OMAMOBILE_FP_RUNNER override.
        custom = base / "custom-runner"
        assert run_probe(script, str(custom), fake_bin) == 1, "missing custom runner must exit 1"
        custom.write_text("#!/bin/sh\nexit 0\n")
        custom.chmod(0o755)
        assert run_probe(script, str(custom), fake_bin) == 0, "executable custom runner must exit 0"


def main():
    source = (Path(sys.argv[1]) if len(sys.argv) > 1 else plugin / "Fingerprint.qml").read_text()
    test_shell_probe(source)

    start = source.index("  // ---------------------------------------------------------------- startup poll")
    end = source.index("  // ---------------------------------------------------------------- geometry", start)
    template = (here / "fp-poll.qml.in").read_text()
    if template.count("\n    @STARTUP_POLL@\n") != 1:
        raise RuntimeError("Unexpected template")
    runner = (shutil.which("qmltestrunner6") or shutil.which("/usr/lib/qt6/bin/qmltestrunner")
              or shutil.which("/usr/lib64/qt6/bin/qmltestrunner") or shutil.which("qmltestrunner"))
    if not runner:
        print("fp-poll: shell probe ok; no qmltestrunner")
        return 77
    with tempfile.TemporaryDirectory(prefix="fp-poll-") as directory:
        root = Path(directory)
        runtime = root / "runtime"
        runtime.mkdir(mode=0o700)
        test = root / "tst_fp_poll.qml"
        test.write_text(template.replace("\n    @STARTUP_POLL@\n", "\n" + source[start:end] + "\n"))
        env = os.environ.copy()
        env.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QT_QPA_PLATFORMTHEME="generic",
                   XDG_RUNTIME_DIR=str(runtime), QML_DISABLE_DISK_CACHE="1")
        env.pop("QT_PLUGIN_PATH", None)
        env.pop("QT_QPA_GENERIC_PLUGINS", None)
        result = subprocess.run([runner, "-import", str(here / "qml-stubs"), "-input", str(test)], env=env, capture_output=True, text=True, timeout=30)
        print(result.stdout + result.stderr, end="")
        return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
