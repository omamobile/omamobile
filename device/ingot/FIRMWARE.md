<!-- SPDX-License-Identifier: MIT -->
# Solana Saga (ingot): firmware from the phone's own partitions

Status (2026-12-24): `tools/extract-vendor-firmware -d ingot` is written and
tested (tests/extract-vendor-firmware), and one phone
booted with only its outputs, the device package and two linux-firmware
packages. ADSP, the GPU, Wi-Fi, Bluetooth and the loudspeakers came up
(Results, below). Nothing that comes from a hand copy is left on the phone.
The modem followed with omamobile-device-ingot 0.3.2: it registers on
T-Mobile (LTE and 5G NR) at boot and carries data over IPA (The modem,
below). The sensors followed with 0.4.2: accelerometer, light, proximity and
compass through the SLPI (The sensors, below).

The ADSP, the GPU's zap shader, the modem, Bluetooth and the Wi-Fi board data need
firmware that OSOM signed or tuned for this phone. Omamobile doesn't ship
it. The owner's computer reads it from OSOM's factory package (or from the
phone's own partitions) and puts it where the kernel looks first:
`/usr/lib/firmware/updates`, which no package owns.

## The files

| What the kernel asks for | Who asks | Read from |
| --- | --- | --- |
| `qcom/sm8475/osom/ingot/adsp.mbn` and its `.b00`-`.b23` | the ADSP (`qcom_q6v5_pas`) | `NON-HLOS.bin` (`modem`): `image/adsp.mdt` and `.bNN` |
| `qcom/sm8475/osom/ingot/a730_zap.mbn` and its `.b00`-`.b02` | the GPU's zap shader (`msm`) | `NON-HLOS.bin`: `image/a730_zap.mdt` and `.bNN` |
| `qcom/sm8475/osom/ingot/modem.mbn` and its `.b00`-`.b28` | the modem (`qcom_q6v5_pas`) | `NON-HLOS.bin`: `image/modem.mdt` and `.bNN` |
| `qcom/sm8475/osom/ingot/ipa_fws.mbn` and its `.b00`-`.b04` | IPA's GSI firmware (`ipa`, `qcom,gsi-loader = "self"`) | `NON-HLOS.bin`: `image/ipa_fws.mdt` and `.bNN` |
| `qcom/sm8475/osom/ingot/modem_pr/...` (156 files) | the modem's carrier configuration (MCFG), through `tqftpserv` | `NON-HLOS.bin`: the `image/modem_pr` tree |
| `qcom/sm8475/osom/ingot/slpi.mbn` and its `.b00`-`.b23` (no `.b22`, an empty segment) | the SLPI, the sensor DSP (`qcom_q6v5_pas`) | `NON-HLOS.bin`: `image/slpi.mdt` and `.bNN` |
| `qca/wcnhpbtfw21.tlv`, `qca/hpbtfw21.tlv` | Bluetooth's rampatch (`btqca`) | `BTFM.bin` (`bluetooth`): `image/hpbtfw21.tlv` |
| `qca/wcnhpnv21g.bin`, `qca/hpnv21g.bin` | Bluetooth's NVM (`btqca`, GF chip) | `BTFM.bin`: `image/hpnv21g.bin` |
| `ath11k/WCN6855/hw2.1/board-2.bin` | Wi-Fi board data (`ath11k`) | `NON-HLOS.bin`: `image/qca6490/bdwlang.elf`, with a MAC written in |

From packages, not from the phone:

- `linux-firmware-qcom`: `qcom/a730_sqe.fw`, `qcom/gmu_gen70000.bin`. The
  GMU file is byte-identical to the vendor partition's. The SQE differs from
  vendor's, and upstream's ran the compositor (FD725) without a GPU fault.
- `linux-firmware-atheros`: `ath11k/WCN6855/hw2.1/nfa765/{amss,m3}.bin`,
  `WLAN.HSP.1.1-04866.5` IOE in 20261124. Stock's `amss20.bin`
  (`HSP.2.0.c10`) crashes about 1 s after the interface comes up under
  ath11k.

`omamobile-device-ingot` (0.2.2 on) depends on both.

## Things to know

- **Split images stay split,** as for the OnePlus 6: each `.mdt` goes in
  under its `.mbn` name with its `.bNN` beside it. The squashed `adsp.mbn`
  used during bring-up is no longer needed.
- **btqca asks for the `wcn` names first.** For this chip, 7.3 asks for
  `qca/wcnhpbtfw21.tlv` and `qca/wcnhpnv21g.bin` before the `hp…` names,
  and `linux-firmware-atheros` has files under them: a generic rampatch
  (`BTFW.HSP.2.1.0-00660`) and NVM. The tool puts the phone's files under
  both names, so the board's NVM and stock's rampatch (`00570`) win.
- **The Wi-Fi MAC comes from the serial number.** Stock's board data has no
  address (Android sends one separately), and ath11k's interface is then
  00:00:00:00:00:00. `-n SERIAL` (from `fastboot getvar serialno`) writes
  02 followed by the first five bytes of sha256("SERIAL-wlan0") at 0x0e of the board
  data, then sets the word at 0x0a so the segment's 16-bit words still XOR
  to 0xffff. The board name is
  `bus=pci,vendor=17cb,device=1103,subsystem-vendor=17cb,subsystem-device=0108,qmi-chip-id=18,qmi-board-id=255,variant=OSOM_ingot`.
- **Bluetooth has no address of its own.** The controller comes up
  unconfigured with either NVM. The chainloaded kernel sees neither ABL's
  command line nor a serial, so `omamobile-bt-addr@hciN` (device package)
  sets a locally administered address made once from an app-specific
  machine id, kept in `/etc/bluetooth/ingot-bdaddr`.
- **Not copied:** `*.jsn` (the kernel's `qcom_pd_mapper` covers SM8475:
  the results boot had none on the phone) and the vendor partition (it
  lives inside `super`, and nothing above needs it). tqftpserv refuses the
  modem's requests for `rf_static_927` and `ota_firewall` files, which are
  not in `NON-HLOS.bin` either; the modem runs without them.

## The modem

The contributor's local `omamobile-device-ingot` (0.3.2 on) runs it, as on
dodge. These units are not in the tree: the SIM pull-up belongs in the
device tree first.

- **EFS is served from copies.** `omamobile-ingot-modem-efs` copies
  `modemst1`, `modemst2`, `fsg` and `fsc` once (dd, read only) into
  `/var/lib/omamobile/modem-efs`; `omamobile-ingot-rmtfs` serves those
  (`rmtfs -r -o`), never the partitions. Keep a copy off the phone first.
- **The kernel needs** `rmtfs_mem` at 0x9fd00000 (0x280000) kept in the
  device tree, `&remoteproc_mpss` with this firmware, the SM8450 IPA series
  (IPA v5.1, `ipa_fw_mem`, `qcom,gsi-loader = "self"`) and
  `CONFIG_RPMSG_WWAN_CTRL`. The chainloader loads stage 2 above 0xa0000000
  (`--mem-min`), so kexec doesn't place it inside `rmtfs_mem`.
- **Keep ModemManager off the AT ports.** The modem crashed
  (`glink_channel_migration.c:667` assertion, then recovered) when
  ModemManager probed the two glink AT ports `rpmsg_wwan_ctrl` makes
  (`wwan0at0`, `wwan0at1`) in its first seconds: three times with
  ModemManager already up when the MPSS booted, twice when it started 5 s
  after. The qcom-soc plugin uses QMI over QRTR and IPA only, so
  `79-omamobile-ingot-mm.rules` sets `ID_MM_PORT_IGNORE` on them; with
  that, three boots in a row had no crash. `omamobile-ingot-modem start`
  also returns only once the modem answers QMI.
- **A modem crash loses the SIM.** After recovery the modem comes back
  with the present pins unbiased and no session (sim-missing); `systemctl
  restart omamobile-ingot-modem` (or `omamobile-ingot-modem sim` with
  ModemManager stopped) brings it back. Nothing does that by itself yet.
- **It boots in "shutting-down".** The start step sets it online.
- **The SIM present pins need a pull-up.** The modem muxes GPIO 133
  (`uim0_present`, slot 1) and 137 (`uim1_present`, slot 2) with no bias,
  the card-detect line floats low and both slots read absent. The start
  step sets bias pull-up on both (TLMM, through `/dev/mem`) and cycles both
  slots' power.
- **The USIM session has to be activated.** Stock Android's RIL does it;
  ModemManager fails with "GW primary session index unknown" (state
  failed, sim-missing) without it. The start step activates the primary GW
  session on the first USIM it finds.
- `/etc/omamobile/modem.disable` keeps all three units from starting.

## The sensors

The SLPI (`&remoteproc_slpi`, the phone's `slpi.mbn`) runs the Snapdragon
Sensor Core: QRTR service 400 and the FastRPC node `/dev/fastrpc-sdsp`.
`omamobile-device-ingot` 0.4.2 serves it what it reads from Android:

- **The tree comes from the phone.** `omamobile-ingot-sensors init`
  (`omamobile-ingot-sensors.service`, once) builds
  `/var/lib/omamobile/sensors/ingot` from the phone's own partitions, read
  only: `/etc/sensors` from `vendor_a` (found in `super`'s LP metadata, read
  through a read-only loop device), the stock hub's registry with this
  phone's factory calibration from `persist`, and `/sdsp` (`fastrpc_shell_2`,
  the sensor skels) from `dsp_a`. It adds `socinfo/` (stock's
  `hw_platform=Ingot`, `platform_subtype=QRD` and so on, served as
  `/sys/devices/soc0`) and `sensors/properties` (`ro.revision=MP` and the
  rest, for the hub's `sns_registry` questions). A built tree is left
  alone: the hub keeps its own state in the registry.
- **hexagonrpcd has to serve writes.** The hub rewrites its registry
  (`temp.json`, then a rename) and asks the `sns_registry` interface for
  properties; 0.5.0 refuses both, and the hub retries forever. The
  `hexagonrpc` package is upstream main (598b591) with the SM8450 series
  from aaronsb/sm-x800-linux (PR #26 and the `sns_registry` interface)
  and a patch that reads the answers from `DIR/sensors/properties`.
  `hexagonrpcd-sdsp.service.d/ingot.conf` passes `-R` with the tree.
- **udev starts it.** `81-omamobile-ingot-sensors.rules` starts
  `hexagonrpcd-sdsp.service` when `/dev/fastrpc-sdsp` appears, and gives
  iio-sensor-proxy `ssc-accel ssc-light ssc-proximity ssc-compass` there
  (libssc 0.4.4 and iio-sensor-proxy 3.9 from ALARM), none on the ADSP.
- **No extra rails.** Unlike the Galaxy Tab S8+, whose sensors needed two
  PMIC rails declared, the Saga's read without any.
- **Not yet:** the accelerometer's mount matrix (libssc falls back to
  identity), the gyroscope, barometer, SAR and hall sensor (libssc has no
  support for them), and auto-rotate.

## On the computer

```sh
# from OSOM's factory package: a directory holding NON-HLOS.bin and BTFM.bin
tools/extract-vendor-firmware -d ingot -n "$(fastboot getvar serialno 2>&1 | sed -n 's/^serialno: //p')" \
  -o out/ingot-firmware path/to/factory/img
tar -C out/ingot-firmware --owner=0 --group=0 --numeric-owner -cf - usr |
  tools/phone-ssh 'tar -C / -xf - --no-same-owner --no-overwrite-dir'
tools/phone-ssh 'cd /usr/lib/firmware/updates && sha256sum -c --quiet' < out/ingot-firmware/vendor-firmware.sha256
```

## Results (2026-12-24, kernel 7.3.0-rc6-ingot-g51faa2c42770)

The bring-up's hand copies were moved to `/root/fw-hand-backup`, and
`linux-firmware-qcom` and `linux-firmware-atheros` 20261124-1 (ALARM, good
signatures) and `omamobile-device-ingot` 0.2.2 were installed, then the phone
was rebooted:

- ADSP: `remote processor adsp is now up` from the split `adsp.mbn`; the
  speaker sink "Built-in Audio Speaker playback" is present.
- GPU: `a730_sqe.fw` and `gmu_gen70000.bin` from linux-firmware, the zap
  shader from `updates/`; Hyprland's renderer is FD725, with no GPU fault.
- Wi-Fi: `WLAN.HSP.1.1-04866.5` from `linux-firmware-atheros`, the board-2.bin
  above (byte-identical to the hand-built one), permanent MAC
  from the serial as above (02:…), a scan finds 17 networks, no firmware crash.
- Bluetooth: `wcnhpbtfw21.tlv`/`wcnhpnv21g.bin` from `updates/`
  (`BTFW.HSP.2.1.0-00570`), the address set by `omamobile-bt-addr@hci0`, the
  controller is powered, and `btmgmt find` sees LE and BR/EDR devices.
- `systemctl --failed`: none.

Modem (kernel 7.3.0-rc6-ingot-g1a136d1a2284, omamobile-device-ingot 0.3.2,
modemmanager 1.24.2, a T-Mobile SIM in slot 1): `MPSS.DE.3.0.5.c1-00023-WAIPIO_GEN_PACK`
came up from `updates/`, `omamobile-ingot-modem` finished in 7.5 s
(online, pull-ups set, primary session activated), and ModemManager
(plugin `qcom-soc`, ports `qrtr0` and `rmnet_ipa0`) registered on T-Mobile,
home, LTE and 5G NR, in under a minute of uptime, with no modem crash. A
bearer (`apn=fast.t-mobile.com`, IPv4v6) came up on `qmapmux0.0`, and IPv6
pings and HTTPS went over it.

Sensors (kernel 7.3.0-rc6-ingot-g102b6bb417d0, omamobile-device-ingot 0.4.2,
hexagonrpc 0.5.0.r20260824.g598b591): the SLPI came up from `updates/`,
`omamobile-ingot-sensors` built the tree (77 configs, 278 registry files),
and the hub rewrote its registry through hexagonrpcd. `ssccli` read the
accelerometer (X 1.49, Y 0.33, Z 10.04 m/s², the phone nearly flat), light
(167 lux), proximity (far), magnetometer (-71, 19, -21 µT) and compass
(73.6°), and `monitor-sensor` saw all four of iio-sensor-proxy's sensors
(tilt face-up) after a reboot, with the modem registered and no modem
crash.
