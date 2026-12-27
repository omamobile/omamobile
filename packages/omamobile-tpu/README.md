<!-- SPDX-License-Identifier: MIT -->
# omamobile-tpu

The Pixel 7 Pro's Edge TPU (Janeiro) as part of the OS: the kernel powers the
TPU on demand, the stack Google's TPU runtime needs starts at boot, and a few
commands compile any quantized TFLite model, run it and check the TPU. What
runs on the TPU is up to you: the package ships no model, library or service
that uses it. Pixel 7 Pro (`cheetah`) only. The design and its results are in
[TPU-PLAN](../../device/cheetah/TPU-PLAN.md).

Nothing of Google's ships here. Google's TPU runtime, compiler and firmware are
Android (bionic) programs; `tools/tpu-provision` takes them out of your own
factory image on the computer and puts them on the phone, in a chroot. Until
then the stack stays inactive.

## What it needs

- A kernel with the Edge TPU series (`CONFIG_JANEIRO`, the TPU node enabled in
  the Pixel 7 Pro's device tree): `omamobile-tpu-stack status` says
  `on demand (pd_tpu)` on one.
- `omamobile-device-cheetah` 0.1.62 or later (it keeps udev from loading the
  TPU driver before Trusty and GSA are up).
- Google's factory image of a supported build on the computer, about 4 GB,
  and about 100 MB on the phone. The TPU's files come from that build whatever
  build the phone itself runs:

  | Build | |
  |---|---|
  | `CP4A.261105.040.A1` | the default (`device.conf` `TPU_BUILD`) |
  | `CP2A.260705.006` | also supported |

## Setting it up

A new install does it: the guided install's Edge TPU step (`TPU_BUILD`, with
the factory image it already has when that is a supported build). On a phone
that is already installed, with the phone connected over USB:

```sh
sudo pacman -S omamobile-tpu          # on the phone, if it isn't installed
tools/tpu-provision --factory cheetah-cp4a.261105.040.a1-factory-*.zip   # on the computer
omamobile-tpu-selftest                # on the phone, as root
```

`tpu-provision` writes `/var/lib/omamobile-tpu/chroot` (Google's files, 105
of them), the TPU firmware in `/usr/lib/firmware/updates/google/` and the
self-test's public files in `/var/lib/omamobile-tpu/selftest/`. To change
builds, run it again with `--replace`: the new tree takes over at the stack's
next start, keeps your compiled graphs, and the old one stays as
`chroot.prev-DATE`.

## Using the TPU

```sh
omamobile-tpu-compile model.tflite            # prints the compiled graph's path
omamobile-tpu-run model.tflite input.bin -o out/   # out/output0.bin, ...
omamobile-tpu-run model.tflite input.bin --repeat 100 --json
```

- **Models:** a quantized (uint8/int8) TFLite model the TPU can run whole.
  Google's compiler (`libedgetpu_tflite_compiler`, on the CPU) turns it into
  a graph for this TPU; `omamobile-tpu-run` compiles a `.tflite` on first use
  and keeps the graph, keyed by the model's SHA-256, in the chroot's
  `/data/omamobile-tpu/cache`. A model with an op the TPU lacks is refused with
  the compiler's diagnosis, for example SSD's `TFLite_Detection_PostProcess`
  custom op: cut the model before that op and run the rest on the CPU. Models
  compiled by Coral's `edgetpu_compiler` (`*_edgetpu.tflite`) are for a
  different TPU: give the quantized model they came from.
- **Tensors:** the input is the input tensor's raw bytes (`-` reads standard
  input); each output tensor is written as raw bytes. One input tensor.
- **Several at once:** any number of runs, of the same or different models,
  share the TPU; the driver schedules them.
- **Power:** the TPU is off until a request comes and goes off again a second
  after the last one; the first request after an idle gap pays the power-up,
  about 70 ms. The phone suspends with the stack up, but a TPU request in
  flight holds suspend off: the driver refuses it (-EAGAIN) until the request
  ends, so with auto-sleep on, a long run of requests can delay the sleep.
- **Clock:** `--power max` (the default, 1066 MHz, the TPU's highest clock),
  `medium`, `low` (712 MHz) or `min` (226 MHz). The TPU firmware sets the
  clock from each request's power state, and the thermal policy lowers it when
  the TPU runs hot (a passive trip at 90 C).
- **Root:** these commands run as root, because they enter the TPU's chroot;
  the programs in it run as the package's system user `omamobile-tpu`
  (sysusers.d), in a PID namespace of their own and an empty network
  namespace (no network), never as a person's uid. Root writes only its own
  folders there (`data/omamobile-tpu/cache` and `selftest`), without following
  links, and takes the compiler's output from its user's `work` folder by
  descriptor. A model named through a link in the chroot is refused, and one
  in its user's folders is opened without following links.

### For your own client

`omamobile-tpu-run` is a thin wrapper around a server in the chroot,
`/vendor/bin/tpu-server GRAPH` (`bionic/tpu-server.c`); `omamobile_tpu/tpu.py`
(`GraphServer`) shows how to start it. It reads `TPU_POWER_STATE` (3 min,
5 low, 6 medium, 7 max, the default) and `TPU_IDLE_MS` (how long the TPU
stays powered after a request, default 1000), and talks on fd 3 (requests)
and fd 4 (replies), little-endian:

```
hello    "TPUS" u32 version(1) u32 input_bytes u32 n_outputs u32 output_bytes[n_outputs]
request  "TREQ" u64 seq u32 length, then the input bytes
reply    "TRSP" u64 seq i32 status u32 device_us, then (status 0) every output tensor in order
```

A failed request ends the server after its reply; EOF on fd 3 ends it cleanly.

## Checking the TPU

```sh
omamobile-tpu-selftest            # --repeat N, --json
```

It runs Coral's public MobileNet v2 iNaturalist bird classifier on its test
picture of a scarlet macaw ([google-coral/test_data](https://github.com/google-coral/test_data),
Apache-2.0). The model, labels and picture come from a pinned commit and are
checked against their SHA-256: `tools/tpu-provision` fetches them on the
computer and puts them on the phone, which never fetches them itself; without
them the self-test says where to get them. The
model is compiled on the phone like any other and the picture is resized
with Pillow. Pass: the top-1 class is `Ara macao (Scarlet Macaw)` at 0.7 or
more on every run, and every run gives the same output. On the reference
phone: 0.788 (LiteRT on the CPU: 0.797; the TPU and the CPU kernels round a
few quantization steps apart), about 1 ms per frame on the TPU.

## The stack

| File | What |
|---|---|
| `omamobile-tpu-stack.service`, `omamobile-tpu-stack` | Starts at every boot once `tools/tpu-provision` has enabled it (the package enables nothing: the TPU is the owner's choice; `systemctl disable omamobile-tpu-stack` turns it off): Trusty, GSA and janeiro, each awaited until it is ready, then `omamobile-tpu-chroot`. Hang-safe: a boot that hung during the start leaves the TPU off on the next boot, until `omamobile-tpu-stack start --retry`. It refuses any phone but a Pixel 7 Pro, and a kernel whose TPU node has no power domain. `omamobile-tpu-stack status` is read-only |
| `omamobile-tpu-chroot` | The vendor service manager, the one Android service the TPU runtime needs (it looks up its stats service there, and waits for ever without one): Google's binary, unmodified, with two shims of ours preloaded (SELinux calls, log to stderr). The chroot is a mount, PID and network namespace of its own (its processes see only each other, and no network): a tmpfs `/dev` with only the nodes the runtime opens and a binderfs instance of its own, its own `/proc`, `/sys` read-only. Nothing is mounted on the host, and the host's device nodes are left as they are |
| `omamobile-tpu-exec` | Runs a program of the chroot in those namespaces, as `omamobile-tpu` |
| `70-omamobile-tpu.rules` | `/dev/janeiro` on the host: group `render`, 0660 |
| `omamobile-tpu-compile`, `-run`, `-classify`, `-selftest` | The commands above |
| `bionic/` | Our programs for the chroot: the server, the compiler driver (`tpu-compile`), a readiness check and the two shims |

Google's files are used as they are on disk. One exception happens in
memory: Google's compiler picks its configuration by a runtime version that a
plain TFLite model doesn't carry, and `tpu-compile` changes the two
instructions that load it, only in a library whose SHA-256 is that of a
supported build; any other library is refused before it is loaded
(`bionic/tpu-compile.c`).

## Turning it off and removing it

- **Off:** `systemctl mask --now omamobile-tpu-stack`; `unmask` turns it back on.
- **Removing Google's files:** stop the stack (`systemctl stop
  omamobile-tpu-stack`, which ends the chroot's namespace once no TPU client is
  left; after a reboot is surest), then delete `/var/lib/omamobile-tpu` and
  `/usr/lib/firmware/updates/google/edgetpu-janeiro.fw*`. Each `--replace`
  leaves the old tree as `chroot.prev-DATE` and a changed firmware as
  `edgetpu-janeiro.fw.prev-DATE`: delete those you don't need.
- **The graph cache:** nothing trims it. Every model run or compiled leaves a
  copy of the model and its graph in
  `/var/lib/omamobile-tpu/chroot/data/omamobile-tpu/cache`, a little more
  than twice the model's size. Deleting the folder's files frees the space;
  the next run of a model compiles it again.
- **The package:** `pacman -R omamobile-tpu`.

## Building

The PKGBUILD's `build()` builds the programs in `bionic/` with clang and lld
alone (`bionic/Makefile`): every source is freestanding and links against
stubs of the libraries it names, generated from symbol lists with bionic's
symbol versions. No Android NDK and nothing of Google's is needed.

## Tests

`test/all` (also run by `tests/packages`): syntax, the stack's start and
hang marker, the tree takeover, the launcher's refusals, the bionic build
(where clang and ld.lld are installed) and the staged layout. The Python
suites need `numpy` and are skipped, with a note, where it is missing.
