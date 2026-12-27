# SPDX-License-Identifier: MIT
"""omamobile-tpu-compile and omamobile-tpu-run: the TPU as a command.

  omamobile-tpu-compile MODEL.tflite [-o GRAPH]
  omamobile-tpu-run MODEL.tflite|GRAPH INPUT [-o DIR] [--repeat N] [--power P] [--json]

A model is a quantized (uint8/int8) TFLite model that Google's compiler can
put on the TPU whole; anything else is refused with the compiler's message.
INPUT is the input tensor's raw bytes; the outputs are written as raw bytes,
one file per output tensor (DIR/output0.bin, ...). Both run as root: Google's
runtime lives in the TPU's chroot. Several runs can share the TPU at once.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import time

from . import tpu


def _log(message):
    print(f"omamobile-tpu: {message}", file=sys.stderr)


def compile_main(argv=None):
    parser = argparse.ArgumentParser(
        prog="omamobile-tpu-compile",
        description="Compile a quantized TFLite model for the Edge TPU (Google's compiler, CPU only).")
    parser.add_argument("model")
    parser.add_argument("-o", "--output", help="copy the graph here (default: print its path)")
    args = parser.parse_args(argv)
    try:
        tpu.check_ready()
        graph = tpu.compile_model(args.model, log=_log)
    except (tpu.TpuError, OSError) as error:
        _log(str(error))
        return 1
    if args.output:
        shutil.copyfile(graph, args.output)
        graph = args.output
    print(graph)
    return 0


def run_main(argv=None):
    parser = argparse.ArgumentParser(
        prog="omamobile-tpu-run",
        description="Run a model (.tflite, compiled on first use) or a compiled graph on the Edge TPU.")
    parser.add_argument("model", help="a .tflite model or a graph from omamobile-tpu-compile")
    parser.add_argument("input", help="the input tensor's raw bytes ('-': standard input)")
    parser.add_argument("-o", "--output-dir", help="write output<N>.bin here")
    parser.add_argument("--repeat", type=int, default=1, help="run the input N times")
    parser.add_argument("--power", choices=tuple(tpu.POWER_STATES), default=tpu.DEFAULT_POWER,
                        help="TPU clock: min 226 MHz, low 712 MHz, medium, max 1066 MHz "
                             "(default: %(default)s; the thermal policy caps it)")
    parser.add_argument("--log", default=os.devnull, help="the native server's log")
    parser.add_argument("--json", action="store_true", help="a JSON summary on standard output")
    args = parser.parse_args(argv)
    report = {"runs": 0, "device_us": [], "wall_ms": []}
    try:
        tpu.check_ready()
        data = sys.stdin.buffer.read() if args.input == "-" else Path(args.input).read_bytes()
        graph = args.model
        if graph.endswith(".tflite"):
            graph = tpu.compile_model(graph, log=_log)
        with tpu.GraphServer(tpu.in_chroot(graph, suffix=".dgc0"), log=args.log,
                             power=args.power) as server:
            report["input_bytes"] = server.input_bytes
            report["output_bytes"] = list(server.output_bytes)
            for _ in range(max(1, args.repeat)):
                start = time.monotonic()
                outputs, us = server.run(data)
                report["wall_ms"].append(round((time.monotonic() - start) * 1000, 3))
                report["device_us"].append(us)
                report["runs"] += 1
    except (tpu.TpuError, OSError) as error:
        _log(str(error))
        return 1
    if args.output_dir:
        out = Path(args.output_dir)
        out.mkdir(parents=True, exist_ok=True)
        for index, tensor in enumerate(outputs):
            (out / f"output{index}.bin").write_bytes(tensor.tobytes())
    if args.json:
        print(json.dumps(report))
    else:
        walls = sorted(report["wall_ms"])
        print(f"input {report['input_bytes']} bytes, outputs {report['output_bytes']} bytes; "
              f"{report['runs']} run(s), median {walls[len(walls) // 2]} ms")
    return 0
