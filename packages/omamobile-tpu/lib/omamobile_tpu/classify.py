# SPDX-License-Identifier: MIT
"""Classify one raw RGB frame with a compiled graph on the Edge TPU.

The public check anyone can repeat: Coral's MobileNet v2 iNaturalist bird
classifier and its parrot.jpg (github.com/google-coral/test_data,
Apache-2.0), compiled on the phone like any other model. The native server
(bionic/tpu-server.c, in the TPU's chroot) runs the graph; the output is compared with the label the model's
authors give for the picture and, when a CPU reference is at hand, byte for
byte with LiteRT's output on the CPU.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import time

import numpy as np

from .tpu import ROOT as DEFAULT_ROOT, GraphServer, GraphServerError


def load_labels(path):
    with open(path, encoding="utf-8") as handle:
        return [line.strip() for line in handle]


def classify(scores, labels, top):
    order = np.argsort(scores.astype(np.int32), kind="stable")[::-1][:top]
    return [
        {"index": int(i), "label": labels[i] if i < len(labels) else str(int(i)),
         "score": int(scores[i])}
        for i in order
    ]


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="omamobile-tpu-classify",
        description="Classify a raw RGB frame on the Edge TPU with a compiled graph.")
    parser.add_argument("graph", help="compiled graph, as a path inside the chroot")
    parser.add_argument("input", help="raw input tensor (for example 224x224x3 uint8 RGB)")
    parser.add_argument("--labels", help="labels file, one per line, line n is class n")
    parser.add_argument("--top", type=int, default=5)
    parser.add_argument("--repeat", type=int, default=1, help="run the frame N times")
    parser.add_argument("--expect", help="the top-1 label the run must give")
    parser.add_argument("--min-score", type=float, default=0.0,
                        help="the top-1 score it must reach (0-1, as a fraction of 255)")
    parser.add_argument("--reference", help="CPU (LiteRT) output of the same model and frame")
    parser.add_argument("--tolerance", type=int, default=0,
                        help="largest difference from the reference, in quantization steps")
    parser.add_argument("--interval", type=float, default=0.0,
                        help="seconds between runs (lets the TPU go idle and power down)")
    parser.add_argument("--root", default=DEFAULT_ROOT)
    parser.add_argument("--log", default=os.devnull, help="the native server's log")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    data = Path(args.input).read_bytes()
    labels = load_labels(args.labels) if args.labels else []
    reference = np.fromfile(args.reference, np.uint8) if args.reference else None
    report = {"graph": args.graph, "runs": 0, "mismatched_runs": 0, "max_diff": 0,
              "unstable_runs": 0}
    failures = []
    try:
        with GraphServer(args.graph, root=args.root, log=args.log) as server:
            times = []
            first = None
            for run in range(max(1, args.repeat)):
                if run and args.interval > 0:
                    time.sleep(args.interval)
                outputs, us = server.run(data)
                times.append(us)
                scores = outputs[0].copy()
                report["runs"] += 1
                if first is None:
                    first = scores
                elif not np.array_equal(first, scores):
                    report["unstable_runs"] += 1
                if reference is not None:
                    if reference.size != scores.size:
                        failures.append(f"the reference has {reference.size} values, the graph {scores.size}")
                        break
                    diff = int(np.max(np.abs(reference.astype(np.int16) - scores.astype(np.int16))))
                    report["max_diff"] = max(report["max_diff"], diff)
                    if diff > args.tolerance:
                        report["mismatched_runs"] += 1
            report["top"] = classify(scores, labels, args.top)
            report["device_us_median"] = int(np.median(times))
    except GraphServerError as error:
        failures.append(str(error))
    if "top" in report:
        best = report["top"][0]
        if args.expect is not None and best["label"] != args.expect:
            failures.append(f"top-1 is {best['label']!r}, expected {args.expect!r}")
        if best["score"] / 255.0 < args.min_score:
            failures.append(f"top-1 score {best['score'] / 255.0:.3f} is under {args.min_score}")
    if report["mismatched_runs"]:
        failures.append(f"{report['mismatched_runs']} of {report['runs']} runs differ from the CPU reference by more than {args.tolerance} (max {report['max_diff']})")
    if report["unstable_runs"]:
        failures.append(f"{report['unstable_runs']} of {report['runs']} runs differ from the first run")
    report["ok"] = not failures
    report["failures"] = failures
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for item in report.get("top", []):
            print(f"{item['score'] / 255.0:6.3f}  {item['label']}")
        if "device_us_median" in report:
            print(f"{report['runs']} run(s), median {report['device_us_median']} us on the TPU")
        if reference is not None:
            print(f"CPU reference: {report['runs'] - report['mismatched_runs']} of {report['runs']} within {args.tolerance} (max difference {report['max_diff']})")
        for failure in failures:
            print(f"FAIL: {failure}", file=sys.stderr)
        print("ok" if report["ok"] else "failed")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
