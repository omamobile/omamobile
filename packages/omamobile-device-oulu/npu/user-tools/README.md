<!-- SPDX-License-Identifier: MIT -->
# oulu NPU userspace RE tools

Small, binary-free helpers for [`../USERSPACE-RE.md`](../USERSPACE-RE.md).
Nothing here contains vendor code or blobs. `apu-mdw-abi.h` is
GPL-2.0-or-later because its ABI layouts were written with the GPL-2.0 kernel
sources open; the Python tools are MIT.

- `apu-mdw-abi.h` — clean-room ABI description of the MediaTek APUSys MDW
  `/dev/apusys` and `/dev/apuext` ioctls, the `apu-mdw-rpmsg` v4 wire
  structures, the MDLA microP debug IPI, MDLA v2.0 `mdla_run_cmd_sync` /
  0x1C0 command-entry constants, and the legacy `/dev/mdlactl` structs
  (probed only when the MDLA DT node is enabled; the split board leaves it
  disabled, so `/dev/mdlactl` is absent by default). Size/offset assumptions
  are enforced with `_Static_assert` on LP64;
  `runtime/tests/check-kernel-abi.sh` verifies 71 field offsets/sizes/ioctl
  words byte-for-byte against `mtk_apu.h` in an explicitly supplied
  `KERNEL_SRC` checkout (`oulu-npu` in the split kernel stack;
  `--require-kernel-fixes` fails closed if the header or `mtk-apu-mdw.c` is
  missing). Compile a test that includes the header with
  `gcc -std=c11 -Wall -Wextra -Werror`.
- `elf-inventory.py` — pure-Python ELF64 inventory (size, SHA-256, SONAME,
  DT_NEEDED, rpath/runpath, exported/imported dynamic symbols, Android API
  note, DT_RELR/DT_ANDROID_REL). Usage:
  `./elf-inventory.py [--json] [--exports] [--imports] FILE_OR_DIR ...`.
  Run it on files extracted from the owner's own stock image; never commit
  the extracted vendor binaries.
