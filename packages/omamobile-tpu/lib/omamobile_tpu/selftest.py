# SPDX-License-Identifier: MIT
"""omamobile-tpu-selftest: a public check of the Edge TPU anyone can repeat.

Coral's MobileNet v2 classifier for iNaturalist birds and its test picture of
a scarlet macaw (github.com/google-coral/test_data, Apache-2.0), at a pinned
commit, which tools/tpu-provision fetches on the computer and puts in
/var/lib/omamobile-tpu/selftest; they are checked against their SHA-256. The
phone never fetches them itself. The model is compiled
on the phone by Google's compiler in the TPU's chroot (CPU only), like any
model, and the picture is run through the TPU. Pass: the top-1 class is the
macaw with a score of at least 0.7 on every run, and every run gives the same
output. (On the reference phone the TPU gives 0.788 and LiteRT on the CPU
0.797; the TPU and the CPU kernels round a few quantization steps apart.)
"""
import argparse
import hashlib
import os
from pathlib import Path
import sys

from . import classify, tpu

COMMIT = "104342d2d3480b3e66203073dac24f4e2dbb4c41"
BASE = f"https://raw.githubusercontent.com/google-coral/test_data/{COMMIT}/"
MODEL = "mobilenet_v2_1.0_224_inat_bird_quant.tflite"
LABELS = "inat_bird_labels.txt"
PICTURE = "parrot.jpg"
FILES = {
    MODEL: "350fcd8cf1df1560060d464595dfed8b174b05792788052896004848d9ad04f9",
    LABELS: "a16108dfe3f8daff015b87a97ab6a17e717b9b1bccd719f6d8f747746d7b9277",
    PICTURE: "a8fba9e7e29439fa414c13129aad661f2289ff891231920a7c33641b076f1833",
}
EXPECT = "Ara macao (Scarlet Macaw)"
MIN_SCORE = 0.7
SIZE = 224

ROOT = tpu.ROOT
CHROOT_DIR = "/data/omamobile-tpu/selftest"
# Where tools/tpu-provision leaves the files (fetched on the computer)
STAGED = os.environ.get("OMAMOBILE_TPU_SELFTEST_FILES", "/var/lib/omamobile-tpu/selftest")


class SelftestError(RuntimeError):
    pass


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def missing(name):
    return SelftestError(
        f"{name} is not in {STAGED} (or does not match its pinned SHA-256). The phone "
        "does not fetch it: run tools/tpu-provision on the computer, which puts the "
        "self-test's files there, or copy them in yourself from " + BASE)


def fetch(dir_fd, name, log):
    """Put the staged copy of NAME into root's self-test folder in the chroot."""
    try:
        if sha256(f"/proc/self/fd/{dir_fd}/{name}") == FILES[name]:
            return
    except OSError:
        pass
    staged = Path(STAGED) / name
    try:
        data = staged.read_bytes()
    except OSError:
        raise missing(name) from None
    if hashlib.sha256(data).hexdigest() != FILES[name]:
        raise missing(name)
    tpu.write_file(dir_fd, name, data)


def prepare_input(dir_fd, directory):
    """224x224 RGB, uint8, resized as Coral's examples do (Lanczos)."""
    path = directory / "parrot-224.rgb"
    stamp = directory / "parrot-224.rgb.source"
    if path.exists() and stamp.exists() and stamp.read_text() == FILES[PICTURE]:
        return path
    try:
        from PIL import Image
    except ImportError:
        raise SelftestError("python-pillow is needed to read the test picture")
    with Image.open(directory / PICTURE) as image:
        data = image.convert("RGB").resize((SIZE, SIZE), Image.LANCZOS).tobytes()
    tpu.write_file(dir_fd, path.name, data)
    tpu.write_file(dir_fd, stamp.name, FILES[PICTURE].encode())
    return path


def compile_graph(directory, log):
    try:
        graph = tpu.compile_model(str(directory / MODEL), ROOT, log)
    except tpu.TpuError as error:
        raise SelftestError(str(error))
    return tpu.in_chroot(graph, ROOT)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="omamobile-tpu-selftest", description=__doc__.split("\n")[0])
    parser.add_argument("--repeat", type=int, default=20)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    def log(message):
        print(f"selftest: {message}", file=sys.stderr)

    try:
        tpu.check_ready(ROOT)
    except tpu.TpuError as error:
        log(str(error))
        return 2
    directory = Path(f"{ROOT}{CHROOT_DIR}")
    try:
        # root's folder in the chroot, written only through its descriptor
        dir_fd = tpu.own_dir(ROOT, CHROOT_DIR)
        try:
            for name in FILES:
                fetch(dir_fd, name, log)
            frame = prepare_input(dir_fd, directory)
        finally:
            os.close(dir_fd)
        graph = compile_graph(directory, log)
    except (SelftestError, tpu.TpuError, OSError) as error:
        log(str(error))
        return 2
    command = [graph, str(frame), "--labels", str(directory / LABELS),
               "--expect", EXPECT, "--min-score", str(MIN_SCORE),
               "--repeat", str(args.repeat),
               "--log", f"{tpu.RUN}/selftest.log"]
    if args.json:
        command.append("--json")
    return classify.main(command)


if __name__ == "__main__":
    sys.exit(main())
