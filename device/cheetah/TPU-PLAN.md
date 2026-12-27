<!-- SPDX-License-Identifier: MIT -->
# Edge TPU plan (cheetah / gs201): Janeiro, Google's runtime in a chroot

Status (2026-12-04): **works.** The Pixel 7 Pro's Edge TPU is part of the OS:
the kernel powers it on demand, `omamobile-tpu`'s stack starts at boot, and any
quantized TFLite model the TPU can run compiles on the phone with Google's
compiler and runs from any number of processes at once. Results are in
section 4. What runs on the TPU is up to the owner: no library, daemon or CPU
fallback ships.

Kernel: the Edge TPU series, 21 commits on `kernel-2026.11.24`, branch
`omamobile-tpu` ([derekross/linux-omamobile#349](https://github.com/derekross/linux-omamobile/pull/349)),
worktree `~/omamobile-kernel/wt-tpu-series`, output
`~/omamobile-kernel/out-tpu-series`. Userspace: `packages/omamobile-tpu`,
`tools/tpu-provision`, the guided install's Edge TPU step, and
`omamobile-device-cheetah` 0.1.62's blacklist of `janeiro`.

---

## 1. Shape

```
omamobile-tpu-run / -compile / -selftest (root, on the host)
   | omamobile-tpu-exec: join the stack's mount, network and PID namespaces, chroot,
   | the system user omamobile-tpu
   v
/var/lib/omamobile-tpu/chroot (Google's files from the owner's factory image)
   tpu-server ---- libedgetpu_util (Google's runtime) ---- /dev/janeiro
   tpu-compile --- libedgetpu_tflite_compiler (CPU)
   servicemanager on /dev/vndbinder (the runtime looks up its stats service)
   |
janeiro (kernel): pd_tpu genpd, SysMMU v8, GSA over Trusty, ACPM DVFS
```

## 2. Design

- **Kernel.** Google's Janeiro driver and SysMMU v8 driver (imported, then
  ported), `pd_tpu` as a genpd with the BLK_TPU and S2MPU state kept across
  power cycles, the TPU's power states and thermal cap through ACPM (a DVFS
  POLICY_REQ), GSA's TPU commands over Trusty, and a SysMMU VID with no
  domain attached faulting instead of passing the TPU's accesses through
  untranslated. Binder is left as it is: servicemanager's preloaded shim makes
  `BINDER_SET_CONTEXT_MGR_EXT` fail, so libbinder takes the plain context
  manager, as the fingerprint stack does. The TPU is enabled in `gs201-cheetah.dts`; its power
  domain is off until a client opens `/dev/janeiro` and goes off again when the
  last one lets go.
- **Boot.** Setting the TPU up is the owner's choice (a typed yes in the guided
  install, or `tools/tpu-provision` by hand), which enables the stack; the
  package enables nothing. `omamobile-tpu-stack.service` loads Trusty, GSA and janeiro in that
  order, each awaited until it is ready (janeiro's probe asks GSA's Trusty
  hwmgr for the TPU; `omamobile-device-cheetah` blacklists janeiro so udev
  can't load it first, and a second load oopses). It is hang-safe as the AoC
  start is: a marker spans the module loads, and a boot that hung there leaves
  the TPU off on the next boot until `omamobile-tpu-stack start --retry`.
- **The chroot.** Google's TPU runtime, compiler and firmware are bionic
  programs and files from the owner's factory image (`tools/extract-vendor-chroot
  -p edgetpu`, used as they are), put on the phone by `tools/tpu-provision`.
  The vendor service manager, the one Android service the runtime needs, runs
  in mount, PID and network namespaces of its own (`omamobile-tpu-chroot`, after
  `omamobile-fp-chroot`; the network one empty): a tmpfs `/dev` with only the nodes the runtime
  opens, a binderfs instance of its own, its own `/proc` and `/sys` read-only.
  Clients join that namespace. Nothing is mounted on the host and the host's
  device nodes keep their owners and modes.
- **Our programs** (`packages/omamobile-tpu/bionic/`): the server
  (`tpu-server`, one compiled graph, requests on fd 3 and 4), the compiler
  driver (`tpu-compile`), a readiness check and two shims (SELinux calls, log
  to stderr), built with clang and lld alone against stubs (no Android NDK).
- **Builds.** `CP4A.261105.040.A1` is the default (`device.conf` `TPU_BUILD`);
  `CP2A.260705.006` is supported too (`TPU_BUILDS`). The TPU's files come from
  that build whatever build the phone runs. Google's compiler picks its
  configuration by a runtime version that a plain TFLite model doesn't carry:
  `tpu-compile` changes the two instructions that load it, in memory, with
  one row of offsets per supported build, found by where the compiler's entry
  point lies; any other build is refused.

## 3. What isn't done

- **The bus floor.** The TPU firmware asks for an INT (bus) frequency floor
  through a reverse KCI that reaches `exynos_pm_qos_update_request`, an empty
  stub here. Holding INT at 400 MHz by hand gained 0-15 % (MobileNet v1
  1.50 -> 1.27 ms, DeepLab v3 8.78 -> 8.25 ms). INT is shared with the cameras.
- **Cameras on CP4A.** Not the TPU's: `tools/extract-camera-data` doesn't know
  CP4A's camera HAL yet, which is why `factory-builds.json` doesn't mark CP4A
  tested for a whole install.

## 4. Results

Each on the final code of its time, on the reference phone.

| Gate | Result |
| --- | --- |
| Power on demand | pass: any number of power-ups per boot, off between clients |
| Boot | pass: the stack is up about 5.5 s after the kernel starts, the TPU off until a client; reboots land in the system |
| OS capability | pass: five public Coral models compile on the phone and give their expected answers; 5 processes x 300 runs, every output the same; models the TPU can't run whole are refused with the compiler's diagnosis |
| Google's files unmodified | pass: used as they are on disk; in memory only the compiler's two version instructions; two documented shims |
| Suspend | pass: 27 s2idle sleeps with the stack up, the TPU correct after every wake; a request in flight makes the driver refuse suspend (-EAGAIN) |
| Performance | pass: each request runs at 1066 MHz (DeepLab v3: 27.3 ms at the 226 MHz minimum, 8.0 ms at 1066 MHz); the thermal policy throttles at the 90 C passive trip and releases below it |
| Reliability | pass: 1000/1000 power-down/up cycles, a 30-minute five-model soak (1,063,774 inferences, none wrong, max 84 C), reboots each followed by the self-test and bit-exact outputs, no kernel fault |

On `CP4A.261105.040.A1`'s files (2026-12-03): the self-test 0.788, the five
models' outputs bit-identical to `CP2A.260705.006`'s, 100/100 power cycles, a
2-minute soak of 72,805 inferences with none wrong (max 69 C), and a whole
guided install (userdata erased) whose Edge TPU step and check passed from the
install's own factory image.

## 5. Runbook: the TPU on an installed phone

Read-only steps first. The phone is on USB; every step after R0 needs the
owner's go.

| Step | Command | Expect / Pass | Stop condition | Rollback | Risk |
| --- | --- | --- | --- | --- | --- |
| R0 | `tools/phone-ssh 'omamobile-tpu-stack status'` | `power on demand (pd_tpu)` | `no power domain`, or no janeiro device: the kernel lacks the series; stop | none (read-only) | none |
| R1 | on the phone: `pacman -S omamobile-tpu` (and `omamobile-device-cheetah` 0.1.62 or later) | installed; the stack stays inactive (no chroot yet) | a failed transaction | `pacman -R omamobile-tpu` | low |
| R2 | `tools/tpu-provision --factory <the zip of a supported build>` | `Google's build ... (validated)`, the copy verified, `the TPU stack is up` | any `error:` | `systemctl stop omamobile-tpu-stack`; delete `/var/lib/omamobile-tpu` and the firmware it wrote | low: it writes only `/var/lib/omamobile-tpu` and `/usr/lib/firmware/updates/google/` |
| R3 | `tools/phone-ssh omamobile-tpu-selftest` | `ok`, the macaw at 0.7 or more on every run | a lower score, differing runs, or a kernel fault in `journalctl -k -b` | as R2 | low |
| R4 | `systemctl reboot` (announce it: the phone restarts), then R0 and R3 | the stack up at boot, the self-test ok | the boot hangs: the next boot leaves the TPU off (`omamobile-tpu-stack status` says `held`); read the previous boot's journal before `start --retry` | `systemctl mask omamobile-tpu-stack` | low |

## 6. Notes

- Google's driver logs four info lines per power cycle: after many cycles read
  `journalctl -k -b`, not `dmesg`, which has rotated.
- While the phone charges, the driver's forced-shutdown path ("LPM shutdown
  failure, attempt to recover") shows about once in 1,000 power-downs; outputs
  stay correct. It never showed on battery.
- Never unload and reload `janeiro` in one boot (a second load oopses in
  `edgetpu_mmu_attach`): reboot instead.
