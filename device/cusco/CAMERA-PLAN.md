<!-- SPDX-License-Identifier: MIT -->
# Camera plan (cusco / SM6450)

Status (2026-12-26): **the three cameras take photos in Omamobile's camera app, from RAM**.
The main camera also records video.

[V] = read from the phone or from source. [I] = inference, still to check.

## Hardware

| Camera | Sensor | Bus | PHY | Lens motor |
|---|---|---|---|---|
| Main, 50 MP | Sony IMX896, `0x10` | CCI0 master 1 | CSIPHY1, C-PHY, 3 trios | GT9764 |
| Ultrawide, 13 MP | GalaxyCore GC13A2, `0x39` | CCI0 master 0 | CSIPHY0, D-PHY, 4 lanes | DW9800S |
| Front, 32 MP | Samsung S5KJD1, `0x10` | CCI1 master 1 | CSIPHY2, D-PHY, 4 lanes | none |

- [V] A WL2866D regulator feeds part of the sensors. All supplies run at the stock voltages.
- [V] The main module keeps its factory calibration in an EEPROM at `0x50`. The driver reads
  it through `at24`, read-only, checks both CRCs and loads it into the sensor.

## Kernel

- [V] `qcom-camss` gains SM6450: the CSID and TFE of QCM2290 in a later version, and a
  3-phase CSIPHY. C-PHY support comes from David Heidelberg's series on the mailing list.
- [V] The three TFEs hang from one PLL. A camera that started changed the clock of one that
  was running, which then failed. They all use the top rate now.
- [V] The GPU only imports rows that are a multiple of 64 bytes. The raw path follows the
  row size in line mode and ignores it in frame mode.
- [V] The register tables come from Motorola's GPL sources (the MediaTek drivers in
  `MotorolaMobilityLLC/vendor-mediatek-kernel_modules-mtkcam`), without their stream-on entry:
  it started the sensor early and gave a mirrored first picture under load.
- [V] `rotation` is 90 on the three. Checked with the phone held upright.

## Modes

| Camera | Size | Top rate |
|---|---|---|
| Main | 4096x3072 | 30 |
| Main | 8192x6144 | 15 |
| Main | 4096x2304 | 60 |
| Main | 2048x1536 | 30 |
| Main | 2048x1152 | 240 |
| Ultrawide | 4208x3120 | 30 |
| Front | 3280x2460 | 30 |
| Front | 3280x1848 | 120 |

The modes above 30 start at 30, to leave room for the exposure. A shorter `VBLANK` gives the
top rate.

## Userspace

- `packages/libcamera`, patch 0058: black level, gain model, lens shading and autofocus of
  the three sensors.
- [`omacam-lenses.toml`](omacam-lenses.toml) is the lens table of the camera app. Copy it to
  `~/.config/omacam/lenses.toml`: there is no device package yet.
- The user needs access to `/dev/dma_heap`. The rule of `omamobile-device-r8q` works.
- [V] The contiguous memory pool has to be larger than 32 MB. The project's 384 MB works.

## Results

- [V] Every mode reaches its top rate, with no frame lost or marked bad in 30.
- [V] With the CPU under load, three modes of the main camera keep their rate. Five
  start-and-stop cycles and the three cameras at once at 30 pass too. Every camera supply is
  off afterwards.
- [V] Photos from the app: 12 MP with the main camera, 13 MP with the ultrawide and 8 MP
  with the front one, upright. Video: 1080p H.264 at 27.5 frames per second, encoded by the
  CPU, with a virtual microphone.
- [V] Autofocus on a target with detail stopped at 317 and 309 of 1023 in two tries, on a
  clear peak.
- [V] The factory calibration takes the difference between pixels of one colour at 50 MP from
  about 2.5 % to under 0.1 %.
- [V] The GPU draws the previews of the main and front cameras at 30.

## Known limits

- The preview of the ultrawide changes between 30 and 15 from one run to the next, with the
  GPU at its top speed: it has to read all 13 MP. A full-size stream runs at 7 to 15,
  depending on the camera.
- Autofocus picks a random position on a flat, dark subject: the sharpness hardly changes
  over the scan.
- The camera app offers no button for the ultrawide, because its zoom is 0.68 and the app
  expects one near 0.5. Changing lens by zooming was not tested; the photos were taken with
  a lens table that opens it directly.
- The colours are not calibrated. The main camera borrows the matrices of another sensor.
- The front camera gives 8 MP: the GPL sources have no table for 32 MP.
- Optical stabilisation is off. Motorola's published sources have no driver or data for the
  one in this phone.
- The phase detection pixels, the flash and hardware video encoding are not used.
- At 50 MP the mean signal drops by about a third when the calibration is loaded. The reason
  is not known.
- Not tested: video with the real microphones, 60 or 240 through the app, and long
  recordings.
