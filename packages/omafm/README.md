<!-- SPDX-License-Identifier: GPL-2.0-only -->
# omafm

"FM Radio": listens to FM stations on phones whose Qualcomm Wi-Fi and
Bluetooth chip (WCNSS, with a WCN36xx radio) has an FM receiver. Python,
GTK 4 and libadwaita. FM only, 76 to 108 MHz: no AM and no weather band.
A wired headset or a cable in the headphone jack is the antenna.

```sh
tools/phone-install-package packages/omafm
sudo systemctl enable --now omafmd.socket     # on the phone, once
```

| Piece | Use |
| --- | --- |
| `omafm/iris.py` | The receiver's protocol: tune, seek, signal, RDS |
| `omafm/rpmsg.py` | Its SMD channel, `APPS_FM`, through `/dev/rpmsg_ctrl*` |
| `omafm/daemon.py` | `omafmd`, the root service that owns the receiver |
| `omafm/audio.py` | Moves the sound from the audio DSP to PipeWire, as the user |
| `omafm/calls.py` | Watches ModemManager for phone calls; only reads |
| `omafm/app.py` | The window |
| `omafm/sim.py` | A pretend receiver, for the tests and for a PC |

On a PC: `python3 -m omafm.daemon --sim --socket /tmp/fm`, then
`python3 -m omafm.app --socket /tmp/fm`.

## What the kernel needs

- `CONFIG_RPMSG_CTRL` and `CONFIG_RPMSG_CHAR`. There is no FM driver: the
  receiver is driven from userspace over its SMD channel.
- For sound, the audio DSP's `INTERNAL_FM_TX` port (linux-omamobile, "ASoC:
  qdsp6: q6afe: Add the internal FM capture port"), and in the board's sound
  card a "MultiMedia5" capture front end and an internal FM backend link.
  Without them the app tunes, and says that there is no sound path.

The layouts of the commands and events follow Qualcomm's GPL-2.0
`radio-iris` driver from its Android kernels; that is why this package is
GPL-2.0-only.

## How it behaves

- `omafmd` starts with the first client on its socket (group `audio`), and
  turns the receiver off and exits when the last one leaves. It holds no
  capabilities, and can open only the rpmsg devices and, for the headphone
  switch, input devices (read only).
- It opens only the control device on the same edge as `APPS_FM`: the others
  belong to the modem and the audio DSP.
- A phone call stops the radio. It doesn't start during one, and it doesn't
  come back by itself afterwards.
- While it plays, the app holds a sleep lock.
- The band is North America's (87.5 to 108 MHz in 200 kHz steps). For another
  one, override `ExecStart=` with `omafmd --region eu` or `--region japan`.

## Checked on

A Motorola Moto G6 Play (MSM8920). Stations were found, and heard
through wired headphones, on a test kernel started from RAM. On the kernel
installed after that, only the capture path was checked, without an antenna.

On an Asus ZenFone 3 Laser (MSM8937) the tuner control works; reception with an
antenna and sound are not tested yet.

Known limits on the Moto: the stereo flag and the station's name (RDS) showed in one scan
and not in the later checks. Stopping for a phone call was tested against a
stand-in ModemManager, not with a real call. The `eu` and `japan` bands haven't
been tried.
