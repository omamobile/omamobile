# SPDX-License-Identifier: MIT
"""The classify check's verdicts, with a fake native server (no phone)."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from omamobile_tpu import classify, selftest


class FakeServer:
    outputs = []

    def __init__(self, *args, **kwargs):
        self.calls = 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def run(self, data):
        scores = FakeServer.outputs[min(self.calls, len(FakeServer.outputs) - 1)]
        self.calls += 1
        return [np.array(scores, np.uint8)], 2800


class ClassifyTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = Path(self.dir.name)
        (d / "in.rgb").write_bytes(bytes(12))
        (d / "labels.txt").write_text("background\nsparrow\nmacaw\n")
        np.array([0, 50, 200], np.uint8).tofile(d / "ref.bin")
        self.d = d

    def tearDown(self):
        self.dir.cleanup()

    def run_main(self, outputs, *extra):
        FakeServer.outputs = outputs
        args = [ "/g.dgc0", str(self.d / "in.rgb"), "--labels", str(self.d / "labels.txt"),
                 "--expect", "macaw", "--min-score", "0.7", "--repeat", "3", *extra]
        with mock.patch.object(classify, "GraphServer", FakeServer), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return classify.main(args)

    def test_pass(self):
        self.assertEqual(self.run_main([[0, 50, 200]]), 0)

    def test_wrong_label(self):
        self.assertEqual(self.run_main([[0, 200, 50]]), 1)

    def test_low_score(self):
        self.assertEqual(self.run_main([[0, 50, 150]]), 1)

    def test_unstable_runs_fail(self):
        self.assertEqual(self.run_main([[0, 50, 200], [0, 51, 200]]), 1)

    def test_reference_tolerance(self):
        ref = ["--reference", str(self.d / "ref.bin")]
        self.assertEqual(self.run_main([[0, 53, 197]], *ref, "--tolerance", "4"), 0)
        self.assertEqual(self.run_main([[0, 53, 197]], *ref), 1)
        self.assertEqual(self.run_main([[0, 60, 197]], *ref, "--tolerance", "4"), 1)


class SelftestPinTest(unittest.TestCase):
    def test_pinned(self):
        self.assertRegex(selftest.COMMIT, r"^[0-9a-f]{40}$")
        self.assertIn(selftest.COMMIT, selftest.BASE)
        for digest in selftest.FILES.values():
            self.assertRegex(digest, r"^[0-9a-f]{64}$")
        self.assertEqual(set(selftest.FILES), {selftest.MODEL, selftest.LABELS, selftest.PICTURE})


if __name__ == "__main__":
    unittest.main()
