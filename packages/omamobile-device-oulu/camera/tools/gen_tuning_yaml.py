#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate an owner-private libcamera simple-IPA tuning YAML for oulu.

Inputs are the owner's own phone data only; the output is calibration data
and must stay outside the repository (default install path
/etc/libcamera/ipa/simple/<model>.yaml, which overrides the uncalibrated
stubs shipped in /usr/share/libcamera/ipa/simple/).

What is derived and from where:
  * black level and gain model: sensor helper constants (from the libcamera
    package: 0058 for imx896 and the companion 0060 patch for s5kjns/s5k3k1),
    no per-unit input needed;
  * LensShading radial k1/k2: optional --flat raw flat-field frame captured
    on the phone.  Supported raw layouts:
      --format unpacked16  CAMSV/V4L2 RG10 unpacked 16-bit little-endian
                            (default stride ALIGN(width*2, 16), the format
                            v4l2-ctl --stream-to writes on mtk-camsv)
      --format packed10    MIPI CSI-2 packed RAW10 (5 bytes per 4 pixels)
    The model is 1 + k1 r^2 + k2 r^4 per RGB channel, r = distance from
    image centre over half the diagonal, matching libcamera's LensShading.
  * Af: the coarse/fine scan steps used by the shipped tuning files (all
    four oulu cameras have a focus lens);
  * optional --ccm CT,r00,...,r22 (repeatable) and --ct-curve
    "CT,rg,bg;CT,rg,bg" for owner colour-chart / grey-card calibration;
    without --ccm the shipped colour matrices for the sensor are kept;
  * optional --eeprom dump.bin validates the Motorola GPL EEPROM block CRCs
    read-only with decode_eeprom.py and records only block PASS/FAIL comments
    (no serial, part number or calibration values are printed or embedded).

No vendor blob, tuning database or stock ISP7SP parameter is read or written.
"""
import argparse
import os
import struct
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import decode_eeprom  # noqa: E402  (same directory, MIT)

DEFAULT_CCM = [1.0, 0.0, 0.0,
               0.0, 1.0, 0.0,
               0.0, 0.0, 1.0]
DEFAULT_CCMS = [(5000, DEFAULT_CCM)]

# Colour matrices shipped for oulu; used when --ccm is not passed so an
# owner flat-field LSC override does not silently replace the tuning's CCM.
SHIPPED_CCMS = {
    "imx896": [
        (2800, [1.593410, -0.552769, -0.040641,
                -0.166429, 1.170414, -0.003985,
                0.004114, -0.855526, 1.851411]),
        (4000, [1.612519, -0.785270, 0.172751,
                -0.110672, 1.189965, -0.079293,
                0.091939, -0.965137, 1.873197]),
        (5750, [1.900000, -0.581250, -0.318750,
                -0.292500, 1.778126, -0.485626,
                0.014573, -0.734843, 1.720270]),
    ],
}

SENSORS = {
    "imx896": {"model": "imx896", "order": "BGGR"},
    "s5kjns": {"model": "s5kjns", "order": "GBRG"},
    "s5kjns_uw": {"model": "s5kjns-uw", "order": "GBRG"},
    "s5k3k1": {"model": "s5k3k1", "order": "GBRG"},
}


def channel_at(order, x, y):
    return order[(y & 1) * 2 + (x & 1)]


def line_bytes(width, fmt):
    """Bytes per image line for the supported raw layouts."""
    if width <= 0:
        raise ValueError("width must be positive")
    if fmt == "unpacked16":
        return width * 2
    if fmt == "packed10":
        # Packed RAW10 stores 5 bytes per (up to) 4-pixel group.
        return ((width + 3) // 4) * 5
    raise ValueError(f"unknown format {fmt}")


def check_geometry(data, width, height, stride, fmt):
    if height <= 0:
        raise ValueError("height must be positive")
    need = line_bytes(width, fmt)
    if stride < need:
        raise ValueError(f"stride {stride} is smaller than one {fmt} line "
                         f"({need} bytes for width {width})")
    if len(data) < stride * height:
        raise ValueError(f"raw is {len(data)} bytes, need {stride * height} "
                         "(stride x height); check width/height/stride/format")
    return need


def read_unpacked16(data, width, height, stride):
    """Rows of 16-bit little-endian values (values are 10-bit in 16-bit words)."""
    check_geometry(data, width, height, stride, "unpacked16")
    rows = []
    for y in range(height):
        off = y * stride
        row = struct.unpack_from("<%dH" % width, data, off)
        rows.append(row)
    return rows


def read_packed10(data, width, height, stride):
    need = check_geometry(data, width, height, stride, "packed10")
    rows = []
    for y in range(height):
        line = data[y * stride:y * stride + need]
        row = [0] * width
        for g in range((width + 3) // 4):
            b = line[g * 5:g * 5 + 5]
            if len(b) < 5:
                break
            low = b[4]
            for i in range(4):
                x = g * 4 + i
                if x < width:
                    row[x] = (b[i] << 2) | ((low >> (i * 2)) & 3)
        rows.append(row)
    return rows


def solve_linear(a, b):
    """Solve a*x=b for small dense matrices (Gaussian elimination)."""
    n = len(b)
    m = [list(a[i]) + [b[i]] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        if abs(m[p][c]) < 1e-12:
            raise ValueError("singular fit matrix (flat frame too uniform?)")
        m[c], m[p] = m[p], m[c]
        for r in range(n):
            if r == c:
                continue
            f = m[r][c] / m[c][c]
            for k in range(c, n + 1):
                m[r][k] -= f * m[c][k]
    return [m[i][n] / m[i][i] for i in range(n)]


def fit_radial(samples):
    """Fit v(r) = a*(1 + k1 r^2 + k2 r^4); return (a, k1, k2)."""
    # First fit v = a + b r2 + d r4 to estimate the centre level a.
    s = [[0.0] * 3 for _ in range(3)]
    t = [0.0] * 3
    for r2, v in samples:
        basis = (1.0, r2, r2 * r2)
        for i in range(3):
            t[i] += basis[i] * v
            for j in range(3):
                s[i][j] += basis[i] * basis[j]
    a, _b, _d = solve_linear(s, t)
    if a <= 0:
        raise ValueError("fitted centre level is not positive; check raw format/order/black")
    # Then fit gain - 1 = k1 r2 + k2 r4.
    s11 = s12 = s22 = t1 = t2 = 0.0
    for r2, v in samples:
        if v <= 0:
            continue
        g = a / v - 1.0
        r4 = r2 * r2
        s11 += r2 * r2
        s12 += r2 * r4
        s22 += r4 * r4
        t1 += r2 * g
        t2 += r4 * g
    det = s11 * s22 - s12 * s12
    if abs(det) < 1e-12:
        raise ValueError("degenerate radial fit (block size too small/large?)")
    k1 = (t1 * s22 - t2 * s12) / det
    k2 = (s11 * t2 - s12 * t1) / det
    return a, k1, k2


def fit_lsc(path, width, height, stride, fmt, order, black, block):
    data = Path(path).read_bytes()
    if fmt == "unpacked16":
        rows = read_unpacked16(data, width, height, stride)
    elif fmt == "packed10":
        rows = read_packed10(data, width, height, stride)
    else:
        raise ValueError(f"unknown format {fmt}")
    half_diag2 = (width * width + height * height) / 4.0
    samples = {"R": [], "G": [], "B": []}
    clipped = 0
    for by in range(0, height - block + 1, block):
        for bx in range(0, width - block + 1, block):
            sums = {"R": [0, 0], "G": [0, 0], "B": [0, 0]}
            for y in range(by, by + block):
                row = rows[y]
                for x in range(bx, bx + block):
                    v = row[x]
                    if v >= 1000:
                        clipped += 1
                    c = channel_at(order, x, y)
                    sums[c][0] += v - black
                    sums[c][1] += 1
            cx = bx + block / 2.0 - width / 2.0
            cy = by + block / 2.0 - height / 2.0
            r2 = (cx * cx + cy * cy) / half_diag2
            for c, (tot, n) in sums.items():
                if n:
                    samples[c].append((r2, tot / n))
    if clipped:
        print(f"warning: {clipped} pixels >= 1000 (clipped? flat field overexposed)",
              file=sys.stderr)
    coeffs = {}
    for c in "RGB":
        a, k1, k2 = fit_radial(samples[c])
        coeffs[c] = (k1, k2)
        print(f"# {c}: centre~{a:.1f}, corner gain~{1 + k1 + k2:.3f}",
              file=sys.stderr)
    return coeffs


def parse_ccms(items, sensor):
    ccms = []
    for item in items or []:
        vals = [x.strip() for x in item.split(",")]
        if len(vals) != 10:
            raise SystemExit("--ccm wants CT,r00,r01,r02,r10,r11,r12,r20,r21,r22")
        ct = int(float(vals[0]))
        mat = [float(x) for x in vals[1:]]
        ccms.append((ct, mat))
    if not ccms:
        ccms = [(ct, list(mat)) for ct, mat in
                SHIPPED_CCMS.get(sensor, DEFAULT_CCMS)]
    return ccms


def parse_ct_curve(spec):
    if not spec:
        return None
    points = []
    for part in spec.split(";"):
        part = part.strip()
        if not part:
            continue
        cols = [float(x) for x in part.split(",")]
        if len(cols) != 3:
            raise SystemExit("--ct-curve wants 'CT,rg,bg;CT,rg,bg'")
        if points and cols[0] <= points[-1][0]:
            raise SystemExit("--ct-curve temperatures must increase")
        if cols[1] <= 0 or cols[2] <= 0:
            raise SystemExit("--ct-curve ratios must be positive")
        points.append(cols)
    if len(points) < 2:
        raise SystemExit("--ct-curve needs at least two points")
    return points


def eeprom_check(sensor, path):
    data = Path(path).read_bytes()
    cfg = decode_eeprom.LAYOUTS[sensor]
    statuses = {}
    for key in ("mnf", "af", "awb", "lsc", "af_sync", "mtk_necessary"):
        block = cfg.get(key)
        if not block:
            continue
        off, length, crc_off = block
        ok = False
        if off + length <= len(data) and crc_off + 2 <= len(data):
            blob = data[off:off + length]
            ref = struct.unpack_from(">H", data, crc_off)[0]
            c1, c2 = decode_eeprom.crc16_variants(blob)
            ok = ref in (c1, c2)
        statuses[key] = ok
    return statuses


def render_yaml(sensor, model, ccms, ct_curve, lsc, eeprom_status):
    lines = []
    lines.append("# Owner-private libcamera simple-IPA tuning for oulu")
    lines.append(f"# sensor={sensor} model={model}; generated by "
                 "camera/tools/gen_tuning_yaml.py")
    lines.append("# DO NOT COMMIT: install as "
                 f"/etc/libcamera/ipa/simple/{model}.yaml (overrides the")
    lines.append("# /usr/share tuning). Single-run overrides:")
    lines.append("#   LIBCAMERA_SIMPLE_TUNING_FILE=/path/to/" + model + ".yaml")
    lines.append("#   LIBCAMERA_IPA_CONFIG_PATH=/path/to/dir (contains")
    lines.append("#     simple/" + model + ".yaml)")
    if eeprom_status:
        ok = all(eeprom_status.values())
        bad = [k for k, v in eeprom_status.items() if not v]
        lines.append("# EEPROM CRC check: " +
                     ("all checked blocks OK" if ok else
                      "FAILED blocks: " + ",".join(bad)))
    lines.append("%YAML 1.1")
    lines.append("---")
    lines.append("version: 1")
    lines.append("algorithms:")
    lines.append("  - BlackLevel:")
    lines.append("  - Awb:")
    if ct_curve:
        vals = []
        for ct, rg, bg in ct_curve:
            vals.extend([f"{ct:.1f}", f"{rg:.4f}", f"{bg:.4f}"])
        # wrap three points per line
        lines.append("      # owner grey-card / colour-temperature calibration")
        lines.append("      ctCurve: [ " + ", ".join(vals[:6]) +
                     ("," if len(vals) > 6 else ""))
        for i in range(6, len(vals), 6):
            end = "," if i + 6 < len(vals) else ""
            lines.append("                 " + ", ".join(vals[i:i + 6]) + end)
        lines.append("               ]")
    lines.append("  - Ccm:")
    lines.append("      ccms:")
    for ct, mat in ccms:
        lines.append(f"        - ct: {ct}")
        lines.append("          ccm: [ " + ", ".join(f"{x:.5f}" for x in mat[0:3]) + ",")
        lines.append("                 " + ", ".join(f"{x:.5f}" for x in mat[3:6]) + ",")
        lines.append("                 " + ", ".join(f"{x:.5f}" for x in mat[6:9]) + " ]")
    lines.append("  - Adjust:")
    lines.append("      contrast: 1.2")
    lines.append("      saturation: 1.1")
    lines.append("  - Detail:")
    lines.append("      sharpen: 0.6")
    lines.append("      denoise: 0.015")
    lines.append("      chromaDenoise: 0.03")
    if lsc:
        lines.append("  - LensShading:")
        k1 = ", ".join(f"{lsc[c][0]:.5f}" for c in "RGB")
        k2 = ", ".join(f"{lsc[c][1]:.5f}" for c in "RGB")
        lines.append(f"      k1: [ {k1} ]")
        lines.append(f"      k2: [ {k2} ]")
    lines.append("  - Agc:")
    lines.append("  - Af:")
    lines.append("      coarseSteps: 8")
    lines.append("      fineSteps: 32")
    lines.append("...")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sensor", required=True, choices=sorted(SENSORS))
    ap.add_argument("--model", help="tuning model name (default from sensor)")
    ap.add_argument("--out", help="write to this path instead of stdout")
    ap.add_argument("--eeprom", help="owner EEPROM dump (read-only CRC check)")
    ap.add_argument("--flat", help="owner flat-field raw frame for LensShading")
    ap.add_argument("--width", type=int, help="flat frame width")
    ap.add_argument("--height", type=int, help="flat frame height")
    ap.add_argument("--stride", type=int,
                    help="row stride in bytes (default ALIGN(width*bpp, 16))")
    ap.add_argument("--format", choices=("unpacked16", "packed10"),
                    default="unpacked16")
    ap.add_argument("--order", choices=("RGGB", "GRBG", "GBRG", "BGGR"),
                    help="CFA order (default from kernel mbus code)")
    ap.add_argument("--black", type=int, default=64,
                    help="10-bit black level (default 64)")
    ap.add_argument("--block", type=int, default=32,
                    help="averaging block in pixels (default 32)")
    ap.add_argument("--ccm", action="append", default=[],
                    metavar="CT,r00..r22",
                    help="owner CCM entry (repeatable; default: shipped matrices)")
    ap.add_argument("--ct-curve", metavar="CT,rg,bg;...",
                    help="owner AWB colour-temperature curve")
    args = ap.parse_args()

    spec = SENSORS[args.sensor]
    model = args.model or spec["model"]
    ccms = parse_ccms(args.ccm, args.sensor)
    ct_curve = parse_ct_curve(args.ct_curve)
    eeprom_status = None
    if args.eeprom:
        eeprom_status = eeprom_check(args.sensor, args.eeprom)
        failed = [k for k, v in eeprom_status.items() if not v]
        if failed:
            print("EEPROM CRC failed/missing for: " + ", ".join(failed),
                  file=sys.stderr)
    lsc = None
    if args.flat:
        if not args.width or not args.height:
            ap.error("--flat needs --width and --height")
        need = line_bytes(args.width, args.format)
        stride = args.stride or ((need + 15) // 16) * 16
        order = args.order or spec["order"]
        lsc = fit_lsc(args.flat, args.width, args.height, stride, args.format,
                      order, args.black, args.block)
    text = render_yaml(args.sensor, model, ccms, ct_curve, lsc, eeprom_status)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {args.out} (owner-private tuning; do not commit)",
              file=sys.stderr)
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
