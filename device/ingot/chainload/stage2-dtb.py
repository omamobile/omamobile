#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Make the stage 2 DTB for the Saga (ingot) kexec chain-loader.

Usage: stage2-dtb.py <built ingot.dtb> <live.dtb> <out.dtb> [ramoops] [rscpd] [usbnoiommu]

ABL fills the `memory` node at boot and kexec does not, so its reg is taken
from a live FDT (/sys/firmware/fdt from a rooted Saga, kept outside git).
The Saga DTS already reserves ABL's splash buffer (0xb8000000, 1080x2400,
stride 4320) and describes the simple-framebuffer over it, so unlike dodge
there is no splash or fb option here.

ramoops     add a ramoops node where the downstream kernel keeps it
            (0xf1400000, 2 MiB console + 2 MiB pmsg), so Android on the
            phone can read stage 2's console from /sys/fs/pstore after a
            reset.
rscpd       drop power-domains from the apps RSC (rsc@17a00000), so RPMh
            does not wait on PSCI's cpuidle genpd after kexec (as on dodge).
usbnoiommu  drop the dwc3 iommus entry, so its DMA is not blocked under
            ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT after kexec (dodge's hs).
"""
import re
import subprocess
import sys


def dts(path):
    return subprocess.run(["dtc", "-q", "-I", "dtb", "-O", "dts", path],
                          capture_output=True, text=True, check=True).stdout


def node_span(s, header):
    i = s.index(header)
    depth = 0
    for k in range(i, len(s)):
        if s[k] == "{":
            depth += 1
        elif s[k] == "}":
            depth -= 1
            if depth == 0:
                return i, k
    raise ValueError(header)


def memory_span(s):
    """ABL / live FDT uses `memory {`; the SoC dtsi uses `memory@…`."""
    try:
        return node_span(s, "\n\tmemory {")
    except ValueError:
        pass
    m = re.search(r"\n\tmemory@[0-9a-fA-F]+ \{", s)
    if not m:
        raise ValueError("no memory node")
    return node_span(s, m.group(0))


def drop_prop(s, header, prop_re, what):
    i, j = node_span(s, header)
    m = re.search(prop_re, s[i:j])
    if not m:
        raise SystemExit(f"expected {what}")
    return s[:i + m.start()] + s[i + m.end():]


built, live, out, *opts = sys.argv[1:]
for o in opts:
    if o not in ("ramoops", "rscpd", "usbnoiommu"):
        raise SystemExit(f"unknown option {o}")
ours, theirs = dts(built), dts(live)

i, j = memory_span(theirs)
live_reg = re.search(r"reg = <[^>]*>;", theirs[i:j]).group(0)
i, j = memory_span(ours)
block = ours[i:j]
ours = ours[:i] + block.replace(re.search(r"reg = <[^>]*>;", block).group(0), live_reg) + ours[j:]

# One top-level memory node only.
extras = list(re.finditer(r"\n\tmemory@[0-9a-fA-F]+ \{", ours))
if len(extras) > 1:
    keep = memory_span(ours)[0]
    for m in reversed(extras):
        if m.start() == keep:
            continue
        a, b = node_span(ours, m.group(0))
        end = b + 1
        if end < len(ours) and ours[end] == "\n":
            end += 1
        ours = ours[:a] + ours[end:]

if "ramoops" in opts:
    _, j = node_span(ours, "reserved-memory {")
    line = ours.rindex("\n", 0, j)
    ours = ours[:line] + """
\t\tramoops@f1400000 {
\t\t\tcompatible = "ramoops";
\t\t\treg = <0x00 0xf1400000 0x00 0x400000>;
\t\t\trecord-size = <0x00>;
\t\t\tconsole-size = <0x200000>;
\t\t\tftrace-size = <0x00>;
\t\t\tpmsg-size = <0x200000>;
\t\t\tecc-size = <0x00>;
\t\t\tno-map;
\t\t};""" + ours[line:]

if "rscpd" in opts:
    # Three tabs: the RSC's own property, not a child's.
    ours = drop_prop(ours, "\n\t\trsc@17a00000 {",
                     r"\n\t\t\tpower-domains = <0x[0-9a-f]+>;", "power-domains on the apps RSC")

if "usbnoiommu" in opts:
    ours = drop_prop(ours, "\n\t\tusb@a600000 {",
                     r"\n\t\t\tiommus = <[^>]*>;", "iommus on usb@a600000")

subprocess.run(["dtc", "-q", "-I", "dts", "-O", "dtb", "-o", out, "-"],
               input=ours, text=True, check=True)
