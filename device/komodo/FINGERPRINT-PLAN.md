<!-- SPDX-License-Identifier: MIT -->
# Fingerprint plan (komodo / zumapro): Qualcomm ultrasonic sensor

Status (2026-12-21): **works on the owner's kernel.** `fprintd-enroll`
enrolls a finger, `fprintd-verify` matches it and refuses another finger,
also after the service restarts and after a reboot; `omamobile-fp` starts at
boot and reaches "stage bridge running". The lock screen starts an
authentication over the sensor, and the owner unlocks it by touch, quickly;
fingers that are not enrolled don't unlock it. The package enables the
unit; its first run writes Trusty's secure storage (section 4), and owner
consent before it comes with #1273.

The Pixel 9 Pro XL is **not** a Goodix phone. The Pixel 9a (`tegu`) stack
works end to end on the same SoC ([tegu FINGERPRINT-PLAN](../tegu/FINGERPRINT-PLAN.md)),
so Trusty, storageproxyd/RPMB, KeyMint, the chroot, the bridge and fprintd
carry over. What is new is the sensor side: Qualcomm's AP driver, TA and
vendor service. `[V]` is verified from a source named in the row, `[I]` is an
inference.

## 1. Facts

### 1.1 The sensor

| What | Value | Source |
|---|---|---|
| Sensor | Qualcomm 3D Sonic (gen 2) ultrasonic UDFPS, on Pixel 9, 9 Pro, 9 Pro XL [V] | press; `device/google/caimito/fingerprint/ultrasonic_udfps.mk` |
| Bus | SPI owned by the secure world: the node sits under `/odm`, not under an SPI controller; `spi-max-frequency = 40 MHz` is for the TA [V] | GPL `zuma/zuma-board-ultrasonic-udfps.dtsi` (included by `zuma-caimito-common.dtsi`) |
| AP lines | `qcom,ipc-gpio = <&gpa7 6 active-high>`, pin `gpa7-6` EINT, pull-up; no finger-detect line in the shared dtsi [V]. Same pin as tegu's Goodix IRQ | same dtsi |
| Supply | S2MPG15 **LDO22S**, 1.85 V, `regulator-always-on` [V]. Must be on before the TA probes, as LDO15S on tegu [I] | same dtsi |
| AP driver | `qbt_handler.ko`, GPL-2.0, `google-modules/fingerprint/qcom/qfs4008` [V] | `kernel/devices/google/caimito` `BUILD.bazel` |
| TA | `qfs.app` in Trusty, TIPC port `com.android.trusty.qfs` [V] | `omamobile-tipc-probe qfs` on the phone |
| Vendor service | `qfp-daemon` + `libqfp*` from `vendor/qcom/fingerprint/qfp-service`, built with `biometric_suez_support` [V] | `ultrasonic_udfps.mk` |
| Light | none needed: ultrasonic, no LHBM (no panel work, unlike tegu) [V] | |

### 1.2 The vendor driver's interface (what qfp-daemon expects)

From Google's `qbt_handler.{c,h}` (android-gs-akita-android16):

- Two char devices of class `qbt`: `/dev/qbt_fd` (minor 0) and `/dev/qbt_ipc` (minor 1).
- `qbt_ipc` read: one `int` (`FW_EVENT_FINGER_DOWN 1`, `_UP 2`, `_IPC 3`); IPC on the IPC line's falling edge.
- `qbt_fd` read: `struct { u32 num_events; struct { timespec64 ts; int x, y, id, state; bool touch_valid; } ev[128]; }`.
- ioctls are plain numbers 100-112 (`IS_WUHB_CONNECTED`, `SEND_KEY_EVENT`, `ENABLE/DISABLE_IPC`, `ENABLE/DISABLE_FD`, `CONFIGURE_TOUCH_FD` (refused), wakelock, `GET_TOUCH_FD_VERSION` (3), `CONFIGURE_TOUCH_FD_V2`, `INTR2_TEST`, `CONFIGURE_TOUCH_FD_V3`) and 1000 (`LPTW_TOUCH`).
- Touch: a generic `input_handler` on any `EV_ABS` device whose `uniq` starts with `google_touchscreen` (not GTI; GTI only feeds the lock-screen tap path). X and Y are both scaled by `(left + right) / (ABS_MT_POSITION_X max + 1)`; down needs the area, up is leaving the area grown by a quarter on each side.

- Finger-detect line (absent here) events go to `qbt_fd` with `touch_valid = false`; each node opens once (`-EBUSY`); a close drops the wakelock; a successful read returns **0**, not the byte count; the V2/V3 configure size follows the config's `version` field.

Our driver (`drivers/misc/qcom-qbt.c`, binding `qcom,qbt-handler`) implements this, checked line
by line against the GPL source, with these differences: a
`touchscreen` phandle (or the first direct MT device) instead of the `uniq`
match (our touchscreen's `uniq` is empty), no workqueue (touches handled
in the input callback), the large area for V2 configs too, and
`ipc-gpios`/`finger-detect-gpios`/`intr2-gpios`/`vdd-supply` bindings.

### 1.3 Stock vendor files (F1, `CP4A.261105.040.A1`, vendor ext4)

- `bin/hw/qfp-daemon`: AIDL `IFingerprint/default`, `vendor.qti.hardware.fingerprint.IQfpExtendedFingerprint/default`, `com.google...IFingerprintDebug/default`; `user system`, groups `system drmrpc input wakelock`, `BLOCK_SUSPEND WAKE_ALARM`.
- Libraries: `libqfp-service.so`, `libqfpsuez.so`, `libqfputils.so`, `libqfstrusty_intf.so`, `libsensorsuez.so`, `libsueznanoappclients.so`, `aconfig_ultrasonic_udfps_flags_c_lib.so`, fingerprint AIDL V3 and the Google `fingerprint-ext-V3` and QTI AIDL NDK libs.
- `firmware/qfs.app`; Rust Trusty KeyMint, Trusty Gatekeeper, `storageproxyd`, `trusty_apploader`, `vndservicemanager` as on tegu (plus a Citadel KeyMint, not needed).
- rc: `/dev/qbt_fd`, `/dev/qbt_ipc` owned by `system`, 0660; data in `/data/vendor/misc/qti_fp` and **`/mnt/vendor/persist/qti_fp`** (stock's per-phone files; not needed, see 3); `persist.vendor.qfp.enable_pv "12 0 0"`; factory builds poke the touchscreen's `int2` sysfs (INTR2 goes through the touch IC, not a qbt GPIO).


## 2. What it takes

Kernel (linux-omamobile):

- `misc: add a Qualcomm ultrasonic fingerprint sensor AP-side driver`
  (`CONFIG_QCOM_QBT=m`) and its binding `qcom,qbt-handler`.
- The S2MPG15's LDO22S in `s2mps11` and in the `sec-acpm` regmap (without the
  regmap change the first read of LDO22S fails with -EIO and takes the whole
  `s2mpg15-regulator` probe down, cameras included).
- The sensor node in the komodo board file, with the Trusty node `okay`:

```dts
fingerprint {
	compatible = "qcom,qbt-handler";
	ipc-gpios = <&gpa7 6 GPIO_ACTIVE_HIGH>;
	touchscreen = <&touchscreen>;
	vdd-supply = <&udfps_1v8>; 	/* LDO22S, 1.80-1.85 V */
	pinctrl-names = "default";
	pinctrl-0 = <&fp_ipc>;	/* gpa7-6, EINT, pull-up */
};
```

- `CONFIG_TRUSTY*`, `CONFIG_CHR_DEV_SG=m`, `CONFIG_DMABUF_HEAPS_SYSTEM=y`,
  as on the 9a.

Userspace (this repository):

- `tools/extract-fingerprint-vendor -d komodo` takes `qfp-daemon` and its
  library closure, `qfs.app`, the Rust Trusty KeyMint, Gatekeeper,
  `storageproxyd`, `trusty_apploader`, `vndservicemanager` and
  `vendor/etc/init` from the owner's own factory image (tested with
  `CP4A.261105.040.A1`).
- `omamobile-fp-chroot`'s `komodo` case: TA `qfs.app`, HAL
  `/vendor/bin/hw/qfp-daemon`, nodes `/dev/qbt_fd` and `/dev/qbt_ipc`, module
  `qcom_qbt`, Trusty's stores mapped as block devices as on the 9a (same
  `storageproxyd` line in `init.zumapro.board.rc`), no LHBM, panel
  `google-km4.20a8a00a` at 1344x2992.
- `props-komodo.conf`: `persist.vendor.qfp.enable_pv=12 0 0` (stock's
  early-boot setting) and `persist.vendor.qfp.cmd_ver=352:1` (section 3).
- The bridge's `--komodo 1`: before each enrollment it calls the Google
  extension's `IFingerprintExt.onPreEnroll` (transaction 7, oneway) with a
  callback and starts the enrollment on "finished", as stock's settings app
  does; it skips the LHBM step.

## 3. The one thing that blocked it: `cmd_ver`

With everything above but the property, `qfp-daemon` starts, sees the
sensor through `qfs.app`, waits for a touch and then fails `qfp_init` with
-402. Its log also complains about missing calibration (`vfs_calib.dat`,
"CALB 0/0", `loadBGEBinsVer` -110), which looked like the cause, but isn't:
the -402 comes from `qfp_init`'s last step, `postEventVer` (command 352).
For this daemon's QFP API profile it defaults to version 2, and the CP4A
`qfs.app` refuses version 2. `persist.vendor.qfp.cmd_ver=352:1` makes the
daemon send version 1, and `qfp_init` reaches TA API 6. In four alternating
runs in one boot only that property changed the result. The calibration
warnings stay and are harmless: no calibration file was made, copied or
written, and nothing on `persist`, `mfg_data` or other factory partitions
was touched.

## 4. Safety

- **RPMB (irreversible).** The first `storageproxyd` start writes Trusty's
  secure storage, as on the 9a; stock Android on the other slot may then
  lose its fingerprints and keys. The package enables the unit, which stays
  inert until `tools/phone-provision` has pushed Google's files; owner
  consent before the first start comes with #1273. Before it: an NV backup and
  read-only copies of `trusty_persist` and `trusty_userdata`, kept off the
  phone.
- One storage proxy per boot; the runner enforces it.
- No kexec with Trusty up: Trusty can't come back after a kexec (FF-A RXTX
  stays mapped), so test kernels go to slot B.
- The phone's `persist` never enters the chroot: the daemon's
  `persist/qti_fp` is an empty Linux-owned directory.

## 5. First start (runbook)

Do this once, with the phone on a slot-B kernel that has the sensor node,
`qcom-qbt` and LDO22S. Stop at any step that doesn't match.

1. **Backup, kept off the phone:** `tools/nv-backup`, and
   read-only copies of `trusty_persist` and `trusty_userdata`.
2. **Check the AP side:** `/dev/qbt_fd` and `/dev/qbt_ipc` exist and LDO22S
   is on at 1.8 V. Without the nodes the runner stops before the storage
   proxy.
3. **Linux-owned stores** in `/var/lib/omamobile-fp` (0700, root), made on
   the phone and never copied off it, as on the 9a
   (`device/tegu/FINGERPRINT-PLAN.md` F3 and F4b). On this phone the runner
   doesn't make or check the TDP copy: it only checks that `tdp.img`
   exists, so this step is what protects stock's store.
   ```sh
   install -d -m 0700 /var/lib/omamobile-fp
   truncate -s 128M /var/lib/omamobile-fp/td.img && chmod 600 /var/lib/omamobile-fp/td.img
   # trusty_persist by PARTNAME in /sys/class/block/*/uevent; read-only
   p=/dev/$(grep -l '^PARTNAME=trusty_persist$' /sys/class/block/*/uevent | xargs dirname | xargs basename)
   blockdev --setro "$p"
   dd if="$p" of=/var/lib/omamobile-fp/tdp.img bs=1M && chmod 600 /var/lib/omamobile-fp/tdp.img
   cmp "$p" /var/lib/omamobile-fp/tdp.img   # stop here if they differ
   ```
   Never map the real partitions.
4. **First start:** `systemctl start omamobile-fp`. Expect in the journal:
   "secure storage ready" with "Using 0x8000000 as max file size",
   `qfs.app` loaded, KeyMint and Gatekeeper up, `qfp-daemon` waiting for a
   touch, and IPC interrupts in `/proc/interrupts` when you touch the sensor
   area (the driver turns that interrupt on only when the service asks).
   **This start writes Trusty's RPMB: that is permanent**, and stock
   Android on the other slot may lose its fingerprints and keys.
5. **Stop** (`systemctl stop omamobile-fp`, then reboot before any other
   start) if you see RPMB errors, a Trusty panic, the AoC going down, or
   `qfp_init` failing (-402 means `cmd_ver` isn't `352:1`). There is no TDP
   check in the runner on this phone: the compare in step 3 is the guard.
   Don't recreate the stores by hand.
6. **Enroll and verify:** `fprintd-enroll`, then `fprintd-verify` with that
   finger (match) and another finger (no match), then a reboot and one
   unlock from the lock screen.

## 6. Record (2026-12-21)

- Stores: `td.img` a fresh 128 MiB file; `tdp.img` a `dd` of the phone's
  `trusty_persist` partition, made by hand before the first start (no
  runner copy).
- Kernel `7.3.0-rc6-omamobile-komodo-tfp #2` (the board file with the sensor
  node, the driver and LDO22S), slot B. LDO22S at 1.8 V, `/dev/qbt_fd` and
  `/dev/qbt_ipc` present, IPC interrupts on touch.
- `storageproxyd` with the Linux-owned `td.img`/`tdp.img`: "secure storage
  ready", `qfs.app` loaded, KeyMint and Gatekeeper up, no RPMB errors, no
  Trusty panic, the AoC alive.
- With `cmd_ver=352:1` and `--komodo 1`: `onPreEnroll` started and
  finished(0), `fprintd-enroll` completed, `fprintd-verify` match, no-match
  with another finger, match after a restart; after a reboot `omamobile-fp`
  came up by itself and the HAL listed the enrolled finger.
- Unlock by touch on the lock screen works (AUTH target 672,2233, radius
  115); unenrolled fingers are refused. A `tools/phone-smoke` report is in
  the pull request.
- Open: battery cost of the service.
