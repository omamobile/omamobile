# SPDX-License-Identifier: MIT
"""The compile and run tools, with the chroot and the native programs faked (no phone)."""
import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from omamobile_tpu import run, selftest, tpu


class InChrootTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name) / "chroot"
        self.root.mkdir()
        # The stack makes the compiler's work folder (the TPU user's)
        (self.root / tpu.WORK.lstrip("/")).mkdir(parents=True)
        self.outputs = []

    def tearDown(self):
        self.dir.cleanup()

    def test_inside_roots_folder_is_not_copied(self):
        f = self.root / tpu.CACHE.lstrip("/") / "g.dgc0"
        f.parent.mkdir(parents=True)
        f.write_bytes(b"x")
        self.assertEqual(tpu.in_chroot(str(f), str(self.root)), tpu.CACHE + "/g.dgc0")

    def test_vendor_users_file_is_copied(self):
        # Anywhere else in the chroot is the TPU user's: root copies it
        f = self.root / "data" / "local" / "tmp" / "m.tflite"
        f.parent.mkdir(parents=True)
        f.write_bytes(b"model")
        self.assertTrue(tpu.in_chroot(str(f), str(self.root)).startswith(tpu.CACHE + "/"))

    def test_link_at_cache_refused(self):
        # A link planted where root's cache goes must not carry root's writes
        target = Path(self.dir.name) / "elsewhere"
        target.mkdir()
        (self.root / tpu.CACHE.lstrip("/")).symlink_to(target)
        f = Path(self.dir.name) / "m.tflite"
        f.write_bytes(b"model")
        with self.assertRaisesRegex(tpu.TpuError, "refusing"):
            tpu.in_chroot(str(f), str(self.root))
        with self.assertRaisesRegex(tpu.TpuError, "refusing"):
            tpu.compile_model(str(f), str(self.root))
        self.assertEqual(list(target.iterdir()), [])

    def test_others_folder_refused(self):
        cache = self.root / tpu.CACHE.lstrip("/")
        cache.mkdir(mode=0o777)
        cache.chmod(0o777)
        f = Path(self.dir.name) / "m.tflite"
        f.write_bytes(b"model")
        with self.assertRaisesRegex(tpu.TpuError, "not root's alone"):
            tpu.in_chroot(str(f), str(self.root))

    def test_link_at_compiler_output_refused(self):
        # The compiler's output is taken by descriptor, never through a link
        secret = Path(self.dir.name) / "secret"
        secret.write_bytes(b"secret")

        def fake_run(command, **kwargs):
            (self.root / command[-1].lstrip("/")).symlink_to(secret)
            return mock.Mock(returncode=0, stdout="")
        f = Path(self.dir.name) / "m.tflite"
        f.write_bytes(b"model")
        with mock.patch.object(tpu.subprocess, "run", side_effect=fake_run):
            with self.assertRaises(tpu.TpuError):
                tpu.compile_model(str(f), str(self.root))
        self.assertEqual(list(self.root.rglob("*.dgc0")), [])

    def test_outside_is_copied_by_hash(self):
        f = Path(self.dir.name) / "m.tflite"
        f.write_bytes(b"model")
        inside = tpu.in_chroot(str(f), str(self.root))
        self.assertTrue(inside.startswith(tpu.CACHE + "/"))
        self.assertEqual((self.root / inside.lstrip("/")).read_bytes(), b"model")
        self.assertEqual(tpu.in_chroot(str(f), str(self.root)), inside)

    def secret(self):
        secret = Path(self.dir.name) / "secret"
        secret.write_bytes(b"secret")
        return secret

    def assert_nothing_cached(self):
        cache = self.root / tpu.CACHE.lstrip("/")
        self.assertEqual(list(cache.iterdir()) if cache.exists() else [], [])

    def test_link_in_vendor_folder_refused(self):
        # The TPU user's link to a host file must not be copied where it can read it
        f = self.root / "data" / "local" / "tmp" / "m.tflite"
        f.parent.mkdir(parents=True)
        f.symlink_to(self.secret())
        with self.assertRaisesRegex(tpu.TpuError, "link in the TPU's chroot"):
            tpu.in_chroot(str(f), str(self.root))
        self.assert_nothing_cached()

    def test_link_folder_in_chroot_refused(self):
        # A folder of the TPU user's that is a link out of the chroot
        outside = Path(self.dir.name) / "outside"
        outside.mkdir()
        (outside / "m.tflite").write_bytes(b"secret")
        tmp = self.root / "data" / "local"
        tmp.mkdir(parents=True)
        (tmp / "tmp").symlink_to(outside)
        with self.assertRaisesRegex(tpu.TpuError, "link in the TPU's chroot"):
            tpu.in_chroot(str(tmp / "tmp" / "m.tflite"), str(self.root))
        self.assert_nothing_cached()

    def test_host_link_through_chroot_link_refused(self):
        # A link of the owner's into the chroot, then the TPU user's link out
        f = self.root / "data" / "local" / "tmp" / "m.tflite"
        f.parent.mkdir(parents=True)
        f.symlink_to(self.secret())
        mine = Path(self.dir.name) / "mine.tflite"
        mine.symlink_to(f)
        with self.assertRaisesRegex(tpu.TpuError, "link in the TPU's chroot"):
            tpu.in_chroot(str(mine), str(self.root))
        self.assert_nothing_cached()

    def test_folder_swapped_after_resolve_refused(self):
        # The TPU user swaps a folder for a link between the check and the open
        tmp = self.root / "data" / "local" / "tmp"
        tmp.mkdir(parents=True)
        (tmp / "m.tflite").write_bytes(b"model")
        outside = Path(self.dir.name) / "outside"
        outside.mkdir()
        (outside / "m.tflite").write_bytes(b"secret")
        resolve = tpu.resolve

        def swap(path, base):
            real = resolve(path, base)
            (tmp / "m.tflite").unlink()
            tmp.rmdir()
            tmp.symlink_to(outside)
            return real
        with mock.patch.object(tpu, "resolve", side_effect=swap):
            with self.assertRaisesRegex(tpu.TpuError, "refusing"):
                tpu.in_chroot(str(tmp / "m.tflite"), str(self.root))
        self.assert_nothing_cached()

    def test_owners_links_outside_followed(self):
        # Outside the chroot links are the owner's, followed as before
        real = Path(self.dir.name) / "real.tflite"
        real.write_bytes(b"model")
        link = Path(self.dir.name) / "link.tflite"
        link.symlink_to("real.tflite")
        inside = tpu.in_chroot(str(link), str(self.root))
        self.assertEqual((self.root / inside.lstrip("/")).read_bytes(), b"model")

    def test_resolve_matches_realpath(self):
        d = Path(self.dir.name)
        (d / "a" / "b").mkdir(parents=True)
        (d / "l").symlink_to("a/b")
        (d / "abs").symlink_to(d / "a")
        base = os.path.realpath(self.root)
        for p in ["l/../b", "abs/b/./x", "a/b/../../l", "missing/x", "l"]:
            self.assertEqual(tpu.resolve(str(d / p), base), os.path.realpath(d / p), p)

    def fake_compiler(self, ok):
        def fake_run(command, **kwargs):
            out = self.root / command[-1].lstrip("/")
            self.outputs.append(command[-1])
            out.parent.mkdir(parents=True, exist_ok=True)
            if ok:
                out.write_bytes(b"graph")
            return mock.Mock(returncode=0 if ok else 1, stdout="error: compiler says no")
        return fake_run

    def test_compile_caches(self):
        f = Path(self.dir.name) / "m.tflite"
        f.write_bytes(b"model")
        with mock.patch.object(tpu.subprocess, "run", side_effect=self.fake_compiler(True)) as r:
            g1 = tpu.compile_model(str(f), str(self.root))
            g2 = tpu.compile_model(str(f), str(self.root))
        self.assertEqual(g1, g2)
        self.assertEqual(Path(g1).read_bytes(), b"graph")
        self.assertEqual(r.call_count, 1)

    def test_compiler_writes_to_its_work_folder(self):
        # The compiler (the TPU user) writes only its work folder; root copies
        # the graph into its own cache
        f = self.root / "data" / "omamobile-tpu" / "selftest" / "m.tflite"
        f.parent.mkdir(parents=True)
        f.write_bytes(b"model")
        with mock.patch.object(tpu.subprocess, "run", side_effect=self.fake_compiler(True)):
            graph = tpu.compile_model(str(f), str(self.root))
        self.assertTrue(self.outputs[0].startswith(tpu.WORK + "/"), self.outputs)
        self.assertEqual(Path(graph).parent, self.root / tpu.CACHE.lstrip("/"))
        self.assertEqual(Path(graph).read_bytes(), b"graph")
        self.assertEqual(list((self.root / tpu.WORK.lstrip("/")).iterdir()), [])

    def test_compile_refusal_is_reported(self):
        f = Path(self.dir.name) / "m.tflite"
        f.write_bytes(b"float model")
        with mock.patch.object(tpu.subprocess, "run", side_effect=self.fake_compiler(False)):
            with self.assertRaisesRegex(tpu.TpuError, "compiler says no"):
                tpu.compile_model(str(f), str(self.root))
        self.assertEqual(list(self.root.rglob("*.dgc0")), [])


class SelftestLinkTest(unittest.TestCase):
    def test_link_at_selftest_refused(self):
        # A link planted at the self-test's folder must not carry root's writes
        with tempfile.TemporaryDirectory() as d:
            root, target = Path(d) / "chroot", Path(d) / "elsewhere"
            target.mkdir()
            folder = root / selftest.CHROOT_DIR.lstrip("/")
            folder.parent.mkdir(parents=True)
            folder.symlink_to(target)
            err = io.StringIO()
            with mock.patch.object(tpu, "check_ready"), mock.patch.object(selftest, "ROOT", str(root)), \
                    contextlib.redirect_stderr(err):
                self.assertEqual(selftest.main([]), 2)
            self.assertIn("refusing", err.getvalue())
            self.assertEqual(list(target.iterdir()), [])

    def test_missing_files_say_where_to_get_them(self):
        with tempfile.TemporaryDirectory() as d:
            err = io.StringIO()
            with mock.patch.object(tpu, "check_ready"), mock.patch.object(selftest, "ROOT", d + "/chroot"), \
                    mock.patch.object(selftest, "STAGED", d + "/none"), contextlib.redirect_stderr(err):
                os.mkdir(d + "/chroot")
                self.assertEqual(selftest.main([]), 2)
            self.assertIn("tools/tpu-provision", err.getvalue())
            self.assertIn(selftest.BASE, err.getvalue())


class CompilerErrorsTest(unittest.TestCase):
    def test_diagnosis(self):
        text = ("noise\nloc(x): error: 'tfl.custom' op is not supported on DarwiNN. See\n"
                "loc(\"main\"): error: dwc-check-illegal-ops failed: found unsupported ops in func main:\n"
                "\ttfl.custom\nerror: error: UNKNOWN: MLIR TFL -> DWC Conversion failed\n")
        got = tpu.compiler_errors(text)
        self.assertIn("'tfl.custom' op is not supported", got)
        self.assertIn("found unsupported ops in func main: tfl.custom", got)
        self.assertNotIn("noise", got)
        self.assertEqual(got.count("tfl.custom"), 2)


class FakeServer:
    def __init__(self, graph, **kwargs):
        self.graph = graph
        self.input_bytes = 4
        self.output_bytes = (2, 3)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def run(self, data):
        return [np.frombuffer(b"ab", np.uint8), np.frombuffer(b"cde", np.uint8)], 1000


class RunTest(unittest.TestCase):
    def test_outputs_written(self):
        with tempfile.TemporaryDirectory() as d:
            inp = Path(d) / "in.bin"
            inp.write_bytes(b"1234")
            out = Path(d) / "out"
            with mock.patch.object(tpu, "check_ready"), \
                    mock.patch.object(tpu, "in_chroot", return_value="/g.dgc0"), \
                    mock.patch.object(tpu, "GraphServer", FakeServer), \
                    contextlib.redirect_stdout(io.StringIO()):
                rc = run.run_main(["/x/g.dgc0", str(inp), "-o", str(out), "--repeat", "2"])
            self.assertEqual(rc, 0)
            self.assertEqual((out / "output0.bin").read_bytes(), b"ab")
            self.assertEqual((out / "output1.bin").read_bytes(), b"cde")

    def test_power_passed(self):
        seen = {}

        class Server(FakeServer):
            def __init__(self, graph, **kwargs):
                super().__init__(graph)
                seen.update(kwargs)

        with tempfile.TemporaryDirectory() as d:
            inp = Path(d) / "in.bin"
            inp.write_bytes(b"1234")
            with mock.patch.object(tpu, "check_ready"), \
                    mock.patch.object(tpu, "in_chroot", return_value="/g.dgc0"), \
                    mock.patch.object(tpu, "GraphServer", Server), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(run.run_main(["/x/g.dgc0", str(inp)]), 0)
                self.assertEqual(seen["power"], "max")
                self.assertEqual(run.run_main(["/x/g.dgc0", str(inp), "--power", "low"]), 0)
                self.assertEqual(seen["power"], "low")


class PowerStateTest(unittest.TestCase):
    def test_server_env(self):
        self.assertEqual(tpu.GraphServer("/g")._env()["TPU_POWER_STATE"], "7")
        self.assertEqual(tpu.GraphServer("/g", power="min")._env()["TPU_POWER_STATE"], "3")

    def test_unknown_refused(self):
        with self.assertRaises(tpu.TpuError):
            tpu.GraphServer("/g", power="turbo")


if __name__ == "__main__":
    unittest.main()
