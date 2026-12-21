<!-- SPDX-License-Identifier: MIT -->
# oulu camera sensor probe checklist (on-device, attended)

Moto Edge 2025 (`oulu`, XT2519V, MT6878), kernel `omamobile-oulu-camera2`
snapshot. **Offline-prepared 2026-12-19; every step below runs on the phone
only with the coordinator's identity gate and human attendance.** No host
USB/adb/fastboot command is issued by these scripts.

## 0. Safety and identity gate

1. Coordinator confirms exactly one XT2519V (`ro.product.device=oulu` /
   fastboot `product=oulu` / helper `verify-device.sh`) before any host
   command; these phone-side scripts additionally verify the live device-tree
   model/compatible (`motorola,oulu` / `XT2519V`) and the I2C helper refuses
   transfers without `--confirm-oulu`.
2. Announce camera activation and every torch change to the human. Stream
   `/dev/kmsg` to the laptop and arm a watchdog for risky loads (as in
   `TEST-MATRIX.md` TG-8). One active camera stream at a time (single CAMSV);
   no concurrent adb/fastboot/USB process.
3. **Read-only only:** never write EEPROM/calibration, sensor registers other
   than the normal driver init, VCM movement data, DW9784 MTP/OTP or
   `mot_tele_dw9784.prog`, flash partitions or firmware. The I2C helper sends
   only the 2-byte register/address pointer required for a read.
4. Sensor/VCM/EEPROM reads need the module's rails powered. Kernel drivers
   use runtime PM and power the sensor off when idle, so a NAK while idle is
   expected; probe while the rail group is active (e.g. driver bound/streaming
   or G1 rail test). A NAK is not proof of a wrong address unless rails are on.
5. `/dev/i2c-*` needs root (or a local `video` group rule + root-created
   device) on the bring-up image. The kernel build already has
   `CONFIG_I2C_CHARDEV=y` (verified in `out-oulu-camera2/.config`), although
   `device/oulu/kernel.config` does not list it explicitly.
6. Stop and roll back (disable one overlay, approved power-off reboot) on any
   I2C timeout, rail/clock error, IOMMU fault, IRQ storm, hang or unexplained
   device reset. Logs stay private and free of serial/IMEI/MEID.

## 1. Address, ID and DT map (7-bit addresses)

| Role | DT controller | Sensor (0x10) | ID read | VCM / actuator | EEPROM | Link / PHY | Model name |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Main | `i2c@11e03000` (node `soc/i2c@11e03000/sensor@10`) | Sony IMX896 @ **0x10** (DT reg 0x10; stock `sensor0@20` was an 8-bit placeholder) | 16-bit reg `0x0016`, 2 bytes BE -> **0x0896** (vendor +2 0x0898) | **VCM 0x0c** (AK7377 family) | **0x50** | C-PHY 3-trio, **1.2 GHz link** (`link-frequencies = <1200000000>`), settle 73 | `imx896` |
| Front | `i2c@11c23000` (`sensor@10`) | Samsung S5KJNS @ **0x10** | 16-bit reg/16-bit BE data, reg `0x0000` -> **0x38EE** (accept byte-swapped 0xEE38; vendor +2 0x38F0) | **VCM 0x0c** (GT9764 family) | **0x50** | D-PHY 4-lane, 700 MHz | `s5kjns` (legacy alias `s5kjn1s`) |
| UW | `i2c@11c22000` (`sensor@10`) | Samsung S5KJNS-UW @ **0x10** | reg `0x0000` -> **0x38EE** (swapped 0xEE38; vendor +3 0x38F1) | **VCM 0x0c** (DW9800W family) | **0x50**, try **0x52** too | D-PHY 4-lane, 700 MHz | `s5kjns` now; `s5kjns-uw` if kernel renames variant |
| Tele | `i2c@11e02000` (`sensor@10`) | Samsung S5K3K1 @ **0x10** | 16-bit reg/16-bit BE data, reg `0x0000` -> **0x30B1** (swapped 0xB130; vendor +2 0x30B3) | **DW9784 0x2a** (16-bit addr + 16-bit BE data): reg `0x7000` -> **0x9784**, `0xD060` -> **0x0020**; status `0x7010` (0x1001 = servo ready) | **0x50** | D-PHY 4-lane, 995 MHz | `s5k3k1` |
| Aux | `i2c3 @11e00000` | — | AW37004 **0x28**; SGM37864 **0x63** (ID reg `0x0C` = 0x11) | — | — | — | — |
| Aux | `i2c10 @11d70000` | — | AW37004 **0x28** | — | — | — | — |

Notes:
- Tele focus is the **DW9784 at 0x2a**, not a separate VCM at 0x0c; do not
  probe 0x0c on i2c7. The stock `main3_vcm@0a` DT node is a placeholder.
- Sensor IDs are raw wire values; MediaTek vendor drivers sometimes add
  +2/+3 in software. `s5kjn1s.c`/`s5k3k1.c` also accept `swab16` (reset
  endianness). All four DTS sensor nodes must be `reg = <0x10>` in the
  kernel2 DT (main `sensor@20` in earlier notes is stale).
- IMX896 is **3-lane C-PHY at 1,200,000,000 Hz** (`bus-type = <1>`) in the
  kernel2 DT and driver. The driver log's "C-PHY data rate 1983333333 sps"
  is the symbol/trio rate derived from it, not a different link setting.
- `V4L2_CID_CAMERA_ORIENTATION` is mandatory in libcamera 0.7.2
  `CameraSensorRaw::init()`. Kernel2 only calls `v4l2_fwnode_device_parse()`
  in `imx896.c`; `s5kjn1s.c`/`s5k3k1.c` do not, and no DT sensor node has
  `orientation`/`rotation`. This must be fixed kernel-side (not in this
  userspace tree) before libcamera enumerates all four sensors; IMX896 will
  otherwise default to External/0.

## 2. Commands

Run as root on the phone (install-shared helpers with `libcamera-tools` /
`v4l-utils` dev packages only, not in the rootfs):

```sh
# Offline integrity (on the build host, no phone):
device/oulu/camera/userspace/validate.sh
LIB_PATCH_TREE=/tmp/opencode/cam-user/libcamera-src device/oulu/camera/userspace/validate.sh

# On the phone, read-only overview:
omamobile-oulu-camera-validate --verbose

# I2C bus map from DT (no I2C transfers, no confirmation needed):
omamobile-oulu-camera-i2c-probe --list

# Read-only chip-ID / EEPROM-CRC / VCM-ACK probe, one sensor at a time while
# its rails are powered (requires explicit confirmation; no writes):
omamobile-oulu-camera-i2c-probe --role front --confirm-oulu
omamobile-oulu-camera-i2c-probe --role main  --confirm-oulu
omamobile-oulu-camera-i2c-probe --role uw    --confirm-oulu
omamobile-oulu-camera-i2c-probe --role tele  --confirm-oulu
omamobile-oulu-camera-i2c-probe --all --confirm-oulu

# Combined on-device check including the I2C helper:
omamobile-oulu-camera-validate --verbose --i2c --confirm-oulu

# Kernel probe logs and media/controls:
dmesg | grep -iE 'imx896|s5kjns|s5kjn1s|s5k3k1|dw9784|seninf|camsv'
media-ctl -p -d /dev/media0
v4l2-ctl --list-devices
for d in /sys/class/video4linux/v4l-subdev*; do
  echo "== /dev/$(basename "$d") $(cat "$d/name")"
  v4l2-ctl -d "/dev/$(basename "$d")" --list-ctrls
  v4l2-ctl -d "/dev/$(basename "$d")" --list-ctrls-menus
done

# libcamera enumeration and tuning/helper lookup (dev-only cam):
LIBCAMERA_LOG_LEVELS='SimplePipeline:1,SoftwareIsp:0,Debayer:1,IPAProxy:1,CameraSensor:1' cam -l
ls -l /usr/share/libcamera/ipa/simple /etc/libcamera/ipa/simple 2>/dev/null
cat /etc/libcamera/configuration.yaml 2>/dev/null

# Guarded smoke tests (announce first; see omamobile-oulu-camera-probe):
omamobile-oulu-camera-probe --list
omamobile-oulu-camera-probe --capture --allow-camera --sensor i2c@11c23000
omamobile-oulu-camera-probe --capture --raw --allow-camera --sensor i2c@11c23000
# torch only after announcing the visible light (auto-restores 0):
omamobile-oulu-camera-probe --torch 2 --allow-torch
```

Expected `cam -l` identifiers/paths (verify with `cam -l` and `pw-dump`):
`/base/soc/i2c@11e03000/sensor@10` (main), `/base/soc/i2c@11c23000/sensor@10`
(front), `/base/soc/i2c@11c22000/sensor@10` (UW), `/base/soc/i2c@11e02000/sensor@10`
(tele). The libcamera `model` is the subdev entity name before its first
space: `imx896`, `s5kjns`, `s5k3k1`; tuning lookup loads `<model>.yaml` from
`/etc/libcamera/ipa/simple` then `/usr/share/libcamera/ipa/simple`, falling
back to `uncalibrated.yaml`.

## 3. Gate sequence (one change per boot; coordinator on phone)

- **G0 offline:** `validate.sh` passes; libcamera patches apply to the
  patched `packages/libcamera` source; optional targeted C++ syntax check of
  `camera_sensor_helper.cpp` and `camera_sensor_properties.cpp` passes;
  tuning YAMLs parse; helper/property keys match kernel model names.
- **G1 DT + identity:** `omamobile-oulu-camera-validate --verbose` shows DT
  sensors at `sensor@10`, IMX896 bus-type 1 / 3 lanes / 1.2 GHz, Samsung
  bus-type 4 / 4 lanes / 700 or 995 MHz, DW9784 @0x2a; all camera nodes still
  disabled in base DTB until the per-gate overlay enables one.
- **G2 probe/bind (one sensor):** `modprobe`/`omamobile-oulu-camera-start`;
  dmesg shows the expected chip ID; `omamobile-oulu-camera-validate` reports
  modules, CAMSV bound, media device driver `mtk-camsv`, sensor entity; no
  `-EPROBE_DEFER`, I2C timeout or IOMMU fault. Run `--i2c --role ...` while
  rails are active to confirm 0x10, 0x0c/0x2a and 0x50 (0x52) read-only.
- **G3 controls:** `v4l2-ctl --list-ctrls` on the sensor subdev has
  `analogue_gain`, `exposure`, `horizontal_blanking`, `vertical_blanking`,
  `pixel_rate` and (when kernel DT/driver fixed) `camera_orientation` +
  `rotation`; IMX896 menu `link_frequency` shows 1200000000. Until the
  orientation gap is fixed, S5KJNS/S5K3K1 are expected to fail libcamera
  `CameraSensorRaw::init()`.
- **G4 libcamera enumeration:** `cam -l` lists the enabled camera(s); logs
  show `Matched on device ... mtk-camsv`, tuning file `<model>.yaml`, sensor
  helper created with no "Failed to create camera sensor helper"; Location /
  Rotation reflect DT once added.
- **G5 first picture/raw:** `omamobile-oulu-camera-probe --capture
  --allow-camera` processed and `--raw`; check size/bytes and colours;
  test-pattern `Solid Black` via `v4l2-ctl --set-ctrl test_pattern=1` if
  needed to separate sensor from lens/light. Delete temp files.
- **G6 EEPROM/calibration read-only (owner-private):** read full EEPROM
  dump read-only on the phone; decode offline with
  `device/oulu/camera/tools/decode_eeprom.py --sensor <name> <dump>`; never
  commit the dump or paste serial. Use `camera/tools/gen_tuning_yaml.py` with
  an owner flat-field raw frame to emit `/etc/libcamera/ipa/simple/<model>.yaml`.
- **G7 auxiliary later:** DW9784 status read-only (0x7010); no MTP/firmware
  write until explicit approval; VCM movement/flash strobe require future
  kernel drivers, not this userspace deliverable.

## 4. Explicit hardware-validation unknowns

| Unknown | Why unknown / what to observe |
| --- | --- |
| IMX896 sensor actually ACKs at 7-bit 0x10 on this handset | GPL source strong evidence (8-bit 0x20 >> 1) and kernel2 DT fixed to 0x10, but never read on this board; probe read-only. |
| UW EEPROM at 0x50 vs 0x52 | Stock DT says 0x52, vendor driver overrides to 0xA0>>1 = 0x50; probe both; never write. |
| VCM presence/ACK and exact part families at 0x0c | Derived from `libcameracustom.lens.so` and GPL drivers (AK7377/GT9764/DW9800W); no mainline VCM driver; address ACK only, movement not validated. |
| DW9784 firmware version/status (`0xA901`, 0x7010=0x1001) | Not read yet; read-only ID/status probe only; OIS/AF servo behavior and AF DAC scale (0xD013=focus<<1) unknown. |
| Sensor CFA/Bayer order | GPL: IMX896 BGGR 4-cell, Samsung GBRG; wrong order swaps colours; verify with a known red/blue scene and test pattern. |
| Orientation/rotation values | DT has no `orientation`/`rotation`; back camera rotation (e.g. 270) and front (90) unmeasured; libcamera currently defaults External/0. |
| `V4L2_CID_CAMERA_ORIENTATION` presence | Missing in `s5kjn1s.c`/`s5k3k1.c` (no `v4l2_fwnode_device_parse`); libcamera 0.7.2 rejects those sensors until fixed in kernel/DT. |
| IMX896 C-PHY 1.2 GHz link and settle 73 | Derived from vendor `mipi_pixel_rate=1645710000` and FP6; actual lane lock/capture on oulu unproven; watch dmesg for C-PHY/FIFO errors. |
| S5KJNS stream-on register width | Vendor writes 0x0100 as 8-bit; TB323FU used 16-bit; kernel2 follows vendor; no stream captured yet. |
| Sensor streaming tables on hardware | Kernel2 built-in GPL tables compile, but no frame has been captured; verify test pattern then image. |
| CAMSV SMI/IOMMU clocks and DMA | SoC branch has placeholder clocks and minimal IOMMU; physical DMA path/production IOMMU unproven; no frame-start events -> DelayedControls bypassed (AGC may hunt). |
| Software ISP tuning | Uncalibrated: grey-world AWB, identity CCM, default Detail; EEPROM LSC mesh is not converted to radial model; owner flat-field + colour-chart calibration required. Stock ISP7SP tuning DBs/CCU/AIE are proprietary and not usable by SoftISP. |
| Torch current cap and thermal behaviour | DT caps 100 mA (stock table up to 510 mA); flash strobe/V4L2 flash/thermal cooling not implemented; verify low brightness first. |
| GPU EGL/Panthor debayer, CMA capacity | GPU path depends on Mesa/Panthor + `/dev/dri/renderD128`; 12 MP input ~100 MB CMA plus output buffers; full 50 MP not supported (needs system-heap output/CFA/CMA). |
| PipeWire/WirePlumber node names and `device.name` | `api.libcamera.path` uses `sensor@10` now; verify `cam -l`, `pw-dump`, and the V4L2 raw-node disable rule on the phone; may need node.name regex fallback. |
| Suspend/resume and runtime PM | No rails/runtime-PM measurement; camera off/on and suspend resume unverified; check regulator summary and IRQ storms. |
| `s5kjns` model shared by front/UW | Kernel2 hard-codes both JNSS subdev names to `s5kjns`; distinct `s5kjns-uw`/tuning requires a kernel name change; both use `s5kjns.yaml` today. |
