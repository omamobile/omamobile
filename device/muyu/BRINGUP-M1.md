<!-- SPDX-License-Identifier: MIT -->
# Xiaomi Pad 7 Pro (muyu): RAM-only first light

Starts the kernel of linux-omamobile from RAM on a 24091RPADC and shows a
console on the panel. **RAM only: never `fastboot flash` this image.** It has no
storage driver, so it cannot reach the partitions. Results: [NOTES.md](NOTES.md).

## Before you start

- The tablet is a `muyu` (`fastboot getvar product`).
- The bootloader is unlocked. **That wipes the tablet.** The owner decides.
- Ask the owner before every restart and boot.
- After the test the tablet restarts into whatever its active slot holds.

## How the image works

The bootloader starts our kernel on stock's device tree, not on ours. So the
image holds two kernels:

1. **Stage 1** runs on stock's device tree. Its config is
   [`chainload/stage1.config`](chainload/stage1.config) on top of `allnoconfig`:
   no driver for the SoC described there, and one CPU. Its
   init copies the bootloader's memory map into our device tree and starts
   stage 2 with `kexec`. The map had 17 regions on one boot of the 8 GB tablet
   and 18 on others. It is copied at every boot, so the image doesn't depend
   on it or on the memory size.
2. **Stage 2** is linux-omamobile's kernel on `sm8635-xiaomi-muyu.dtb`. Its init
   prints the kernel version, the CPUs, the memory and the number of disks,
   then restarts the tablet after five minutes.

## Build

The device tree is in
[omamobile/linux-omamobile#513](https://github.com/omamobile/linux-omamobile/pull/513).
With the kernel's build tools, `bc`, `python3`, `curl` and `mkbootimg`, and
`CROSS_COMPILE` set on a host that is not aarch64. It downloads busybox, `kexec`
and `fdtput` from Alpine Linux:

```sh
KDIR=~/src/linux-omamobile OUT=~/muyu-m1 device/muyu/chainload/build
```

It stops if a storage driver is on, and prints the path and SHA-256 of
`boot.img`.

## Boot

1. Hold Volume Down and Power until `FASTBOOT` appears, then
   `fastboot getvar product`. Stop unless it says `muyu`.
2. `fastboot boot boot.img`. Expect `Booting OKAY`, the logo, and then text.
3. **Pass:** `CPUs online: 8 of 8`, `Disks visible (must be 0): 0` and a
   countdown from 300 s.
4. **Stage 1 fails:** it has no console, so the logo stays. After 20 s the
   tablet restarts.
5. **Panic in stage 2:** the trace stays on the screen for 60 s, then the tablet
   restarts.
6. **Logo or black for more than a minute:** hold Power for about 15 s.
