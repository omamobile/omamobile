<!-- SPDX-License-Identifier: MIT -->
# Solana Saga (ingot): firmware from the phone's own partitions

Status (2026-12-24): `tools/extract-vendor-firmware -d ingot` is written and
tested (tests/extract-vendor-firmware), and one phone (O1N1XT172305792)
booted with only its outputs, the device package and two linux-firmware
packages. ADSP, the GPU, Wi-Fi, Bluetooth and the loudspeakers came up
(Results, below). Nothing that comes from a hand copy is left on the phone.

The ADSP, the GPU's zap shader, Bluetooth and the Wi-Fi board data need
firmware that OSOM signed or tuned for this phone. Omamobile doesn't ship
it. The owner's computer reads it from OSOM's factory package (or from the
phone's own partitions) and puts it where the kernel looks first:
`/usr/lib/firmware/updates`, which no package owns.

## The files

| What the kernel asks for | Who asks | Read from |
| --- | --- | --- |
| `qcom/sm8475/osom/ingot/adsp.mbn` and its `.b00`-`.b23` | the ADSP (`qcom_q6v5_pas`) | `NON-HLOS.bin` (`modem`): `image/adsp.mdt` and `.bNN` |
| `qcom/sm8475/osom/ingot/a730_zap.mbn` and its `.b00`-`.b02` | the GPU's zap shader (`msm`) | `NON-HLOS.bin`: `image/a730_zap.mdt` and `.bNN` |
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

`omamobile-device-ingot` (0.2.2) depends on both.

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
  sets a locally administered address made once from the machine id, kept in
  `/etc/bluetooth/ingot-bdaddr`.
- **Not copied:** `*.jsn` (the kernel's `qcom_pd_mapper` covers SM8475:
  the results boot had none on the phone), the modem's own firmware (no
  modem support yet), and the vendor partition (it lives inside `super`,
  and nothing above needs it).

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
  02:ca:46:ae:b7:a9, a scan finds 17 networks, no firmware crash.
- Bluetooth: `wcnhpbtfw21.tlv`/`wcnhpnv21g.bin` from `updates/`
  (`BTFW.HSP.2.1.0-00570`), the address set by `omamobile-bt-addr@hci0`, the
  controller is powered, and `btmgmt find` sees LE and BR/EDR devices.
- `systemctl --failed`: none.
