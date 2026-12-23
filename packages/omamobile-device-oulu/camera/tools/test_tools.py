#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline unit tests for oulu camera owner-side tools (no blobs/phone).

Run:
  PYTHONDONTWRITEBYTECODE=1 python3 device/oulu/camera/tools/test_tools.py
"""
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
