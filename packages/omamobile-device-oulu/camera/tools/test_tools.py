#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline unit tests for oulu camera owner-side tools (no blobs/phone).

Run:
  PYTHONDONTWRITEBYTECODE=1 python3 packages/omamobile-device-oulu/camera/tools/test_tools.py
"""
import errno
import importlib.machinery
import importlib.util
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import decode_eeprom  # noqa: E402
import gen_tuning_yaml  # noqa: E402

HERE = Path(__file__).resolve().parent


def make_flat(path, width=128, height=128, order="BGGR", black=64):
    """Synthetic flat field with a known radial falloff (correction k~0.2)."""
    k1 = {"R": -0.25, "G": -0.18, "B": -0.35}
    k2 = {"R": 0.05, "G": 0.03, "B": 0.07}
    half = (width * width + height * height) / 4.0
    vals = bytearray()
    for y in range(height):
        for x in range(width):
            c = order[(y & 1) * 2 + (x & 1)]
            r2 = ((x + 0.5 - width / 2.0) ** 2 +
                  (y + 0.5 - height / 2.0) ** 2) / half
            v = 500 * (1 + k1[c] * r2 + k2[c] * r2 * r2) + black
            vals += struct.pack("<H", max(0, min(1023, int(round(v)))))
    Path(path).write_bytes(vals)


def make_eeprom(sensor):
    cfg = decode_eeprom.LAYOUTS[sensor]
    buf = bytearray(cfg["preload"])
    for key in ("mnf", "af", "awb", "lsc", "af_sync", "mtk_necessary"):
        block = cfg.get(key)
        if not block:
            continue
        off, length, crc_off = block
        blob = bytes((i * 7 + 3) & 0xFF for i in range(length))
        buf[off:off + length] = blob
        c1, _c2 = decode_eeprom.crc16_variants(blob)
        struct.pack_into(">H", buf, crc_off, c1)
    return bytes(buf)


class TestTools(unittest.TestCase):
    def test_flat_fit_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            raw = Path(d) / "flat.raw"
            make_flat(raw)
            coeffs = gen_tuning_yaml.fit_lsc(
                raw, 128, 128, 128 * 2, "unpacked16", "BGGR", 64, 8)
            # A radial falloff of -0.25 r^2 becomes a +0.25 r^2 gain.
            self.assertAlmostEqual(coeffs["R"][0], 0.25, delta=0.04)
            self.assertAlmostEqual(coeffs["G"][0], 0.18, delta=0.04)
            self.assertAlmostEqual(coeffs["B"][0], 0.35, delta=0.05)

    def test_eeprom_check(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "eeprom.bin"
            p.write_bytes(make_eeprom("s5kjns"))
            status = gen_tuning_yaml.eeprom_check("s5kjns", p)
            self.assertTrue(all(status.values()), status)
            self.assertIn("lsc", status)

    def test_tuning_yaml_cli(self):
        with tempfile.TemporaryDirectory() as d:
            raw = Path(d) / "flat.raw"
            eep = Path(d) / "eeprom.bin"
            out = Path(d) / "tuning.yaml"
            make_flat(raw)
            eep.write_bytes(make_eeprom("imx896"))
            subprocess.run([
                sys.executable, str(HERE / "gen_tuning_yaml.py"),
                "--sensor", "imx896", "--flat", str(raw), "--width", "128",
                "--height", "128", "--order", "BGGR", "--block", "8",
                "--eeprom", str(eep), "--out", str(out)], check=True,
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            text = out.read_text()
            self.assertIn("all checked blocks OK", text)
            self.assertIn("LensShading:", text)
            self.assertIn("Af:", text)
            self.assertIn("coarseSteps: 8", text)
            self.assertIn("fineSteps: 32", text)
            self.assertIn("LIBCAMERA_SIMPLE_TUNING_FILE", text)
            self.assertIn("LIBCAMERA_IPA_CONFIG_PATH", text)
            try:
                import yaml
            except ImportError:
                yaml = None
            if yaml:
                data = yaml.safe_load(text)
                self.assertEqual(data["version"], 1)
                names = [list(a)[0] for a in data["algorithms"]]
                self.assertIn("LensShading", names)
                self.assertIn("Ccm", names)
                self.assertIn("Af", names)
                ccm_alg = next(a["Ccm"] for a in data["algorithms"]
                               if "Ccm" in a)
                cts = [entry["ct"] for entry in ccm_alg["ccms"]]
                self.assertEqual(cts, [2800, 4000, 5750])

    def test_default_tuning_has_af_and_shipped_ccm(self):
        expect_cts = {
            "imx896": [2800, 4000, 5750],
            "s5kjns": [5000],
            "s5kjns_uw": [5000],
            "s5k3k1": [5000],
        }
        for sensor, spec in gen_tuning_yaml.SENSORS.items():
            ccms = gen_tuning_yaml.parse_ccms([], sensor)
            self.assertEqual([ct for ct, _ in ccms], expect_cts[sensor])
            if sensor == "imx896":
                self.assertNotEqual(ccms[0][1], gen_tuning_yaml.DEFAULT_CCM)
            text = gen_tuning_yaml.render_yaml(
                sensor, spec["model"], ccms, None, None, None)
            self.assertIn("  - Af:\n      coarseSteps: 8\n"
                          "      fineSteps: 32\n", text)
            try:
                import yaml
            except ImportError:
                yaml = None
            if yaml:
                data = yaml.safe_load(text)
                names = [list(a)[0] for a in data["algorithms"]]
                self.assertIn("Af", names)
                self.assertIn("Ccm", names)

    def test_packed10_width_not_multiple_of_4(self):
        # 130 pixels = 32 full 4-pixel groups + 2 pixels in group 32:
        # ceil(130/4) * 5 = 33 * 5 = 165 bytes (not 163).
        width, height, stride = 130, 2, 176
        self.assertEqual(gen_tuning_yaml.line_bytes(width, "packed10"), 165)
        rows_in = []
        for y in range(height):
            vals = [(x * 7 + y * 31) % 1024 for x in range(width)]
            rows_in.append(vals)
        data = bytearray()
        for vals in rows_in:
            line = bytearray(stride)
            for g in range((width + 3) // 4):
                group = [vals[g * 4 + i] if g * 4 + i < width else 0
                         for i in range(4)]
                b = [(v >> 2) & 0xFF for v in group]
                low = ((group[0] & 3) | ((group[1] & 3) << 2) |
                       ((group[2] & 3) << 4) | ((group[3] & 3) << 6))
                line[g * 5:g * 5 + 5] = bytes(b + [low])
            data += line
        self.assertEqual(gen_tuning_yaml.read_packed10(
            bytes(data), width, height, stride), rows_in)
        # A packed10 line shorter than ceil(width/4)*5 must be rejected.
        with self.assertRaises(ValueError):
            gen_tuning_yaml.read_packed10(bytes(data), width, height, 160)
        with self.assertRaises(ValueError):
            gen_tuning_yaml.read_unpacked16(b"\0" * 200, 10, 1, 19)

    def test_dw9784_parser_synthetic(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "fw.prog"
            words = [0] * 10496
            words[10493] = 0xA901
            words[10495] = 0xC8F7
            p.write_bytes(struct.pack(">%dH" % len(words), *words))
            out = subprocess.check_output(
                [sys.executable, str(HERE / "parse_dw9784_prog.py"),
                 str(p), "--json"], text=True)
            info = json.loads(out)
            self.assertEqual(info["bytes"], 20992)
            self.assertEqual(info["version"], "0xa901")
            self.assertEqual(info["checksum"], "0xc8f7")
            text = subprocess.check_output(
                [sys.executable, str(HERE / "parse_dw9784_prog.py"), str(p)],
                text=True)
            self.assertIn("version:", text)
            self.assertIn("0xa901", text)

    def test_dw9784_parser_rejects_bad_size(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.prog"
            for size in (0, 20990, 20994):
                p.write_bytes(b"\0" * size)
                res = subprocess.run(
                    [sys.executable, str(HERE / "parse_dw9784_prog.py"),
                     str(p)], capture_output=True, text=True)
                self.assertNotEqual(res.returncode, 0)
                self.assertIn("10496 words", res.stderr)


class TestI2cProbeAck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = HERE.parent / "userspace" / "bin" / "omamobile-oulu-camera-i2c-probe"
        loader = importlib.machinery.SourceFileLoader("oulu_i2c_probe", str(path))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        cls.probe = mod

    def test_ack_probe_uses_target_address_rdwr_read(self):
        calls = []

        def fake_ioctl(fd, request, args):
            calls.append((fd, request, args))
            return 0

        with mock.patch.object(self.probe.fcntl, "ioctl", side_effect=fake_ioctl):
            ack, detail = self.probe.ack_probe(7, 0x50)
        self.assertTrue(ack)
        self.assertEqual(detail, "read ACK")
        self.assertEqual(len(calls), 1)
        fd, request, args = calls[0]
        self.assertEqual(fd, 7)
        self.assertEqual(request, self.probe.I2C_RDWR)
        self.assertEqual(args.nmsgs, 1)
        msg = args.msgs[0]
        self.assertEqual(msg.addr, 0x50)
        self.assertEqual(msg.flags, self.probe.I2C_M_RD)
        self.assertEqual(msg.len, 1)

    def test_ack_probe_nak_timeout_and_error(self):
        cases = [
            (errno.EREMOTEIO, False, "NAK (EREMOTEIO)"),
            (errno.ENXIO, False, "NAK (ENXIO)"),
            (errno.EIO, False, "NAK (EIO)"),
            (errno.ETIMEDOUT, False, "timeout"),
            (errno.EACCES, False, "error EACCES"),
        ]
        for err, want_ack, want_detail in cases:
            def fail_ioctl(fd, request, args, err=err):
                if request != self.probe.I2C_RDWR:
                    raise AssertionError(f"unexpected ioctl {request:#x}")
                raise OSError(err, os.strerror(err))

            with self.subTest(errno=errno.errorcode[err],
                              msg=want_detail), \
                    mock.patch.object(self.probe.fcntl, "ioctl",
                                      side_effect=fail_ioctl):
                ack, detail = self.probe.ack_probe(3, 0x0c)
            self.assertEqual(ack, want_ack)
            self.assertEqual(detail, want_detail)


if __name__ == "__main__":
    unittest.main()
