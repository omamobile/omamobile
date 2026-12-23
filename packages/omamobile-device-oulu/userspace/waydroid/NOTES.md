<!-- SPDX-License-Identifier: MIT -->
# Waydroid on oulu: notes and limitations

Status: **later goal, not part of the root image.** The existing
`packages/omamobile-waydroid` package (kernel checks, container hardening,
Mesa overlay, firewall) was written around the Pixel 7 Pro; review
`lib/omamobile-waydroid-check` (it accepts any `panthor` render node, so a
G615 node satisfies its GPU check) and `lib/omamobile-waydroid-mesa` (the
G710/G715 overlay path) before installing it on oulu. The rootfs list keeps
`omamobile-waydroid` out on purpose (`rootfs/packages.omamobile`).

Requirements on oulu, from `omamobile-waydroid-check`:
- kernel: `ANDROID_BINDER_IPC`, `ANDROID_BINDERFS`, `PSI`, `MEMFD_CREATE`,
  cgroups (freezer/device/BPF), namespaces, bridge/veth/tun, overlayfs,
  FUSE, nftables NAT, legacy iptables/xtables for Android netd, IPv6 rules;
- a `panthor` render node (`/dev/dri/renderD*`) from the Mali-G615 MC2 with
  Mesa's panfrost/PanVK user space (`packages/mesa` 0011 patch);
- `waydroid` and its LXC/nftables/dnsmasq dependencies from Arch Linux ARM.

What Waydroid does **not** provide on oulu:
- no telephony, SMS, camera, fingerprint, NFC or BLE through Android vendor
  HALs: those are proprietary MediaTek/Motorola/NXP/Trustonic Android
  libraries and do not run against the mainline kernel;
- no Android hardware video codecs: the VCP/VDEC/VENC Codec2 HALs are
  closed; until a mainline V4L2 codec driver lands, playback/recording is
  software;
- no Google Play services/certification, and no vendor camera tuning/AI
  models (libaibc/MTK cam);
- no vendor Wi-Fi/BT/GNSS HALs: Android apps use the host's network stack
  via Waydroid's container networking.

So Waydroid is an Android-app compatibility layer on top of a working native
Omarchy desktop, not a way to get the missing factory functions. Never put
vendor blobs from the phone into the Waydroid image or this repository.
