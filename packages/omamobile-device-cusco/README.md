# omamobile-device-cusco

What the Motorola Edge 50 Fusion (`cusco`) needs around the shared packages.
The phone has only run Omamobile from RAM: its descriptor says
`BOOT_METHOD=ram-only`, so no image, flash or installer path accepts it, and
this package was never installed on a phone's storage.

| Part | What it does |
| --- | --- |
| `10-omamobile-storage.rules` | hides Android's UFS partitions from the desktop; every whole disk and RPMB node loses its permissions |
| `20-cusco-torch.rules` | lets the desktop user turn the torch on |
| `70-omamobile-dma-heap.rules` | lets the desktop user take pictures |
| `omamobile-cusco-address` | gives Wi-Fi and Bluetooth their factory addresses, read from `utags` |
| `sleep.conf.d` | suspend to idle, the only kind that was tested |
| `ucm2`, `wireplumber` | speakers, earpiece and microphones, with a first volume that can be heard |
| `omacam-lenses.toml` | the three cameras |
| `omamobile-cusco-sensors.service` | gives the ADSP its sensor files |
| `omamobile-cusco-sensor-proxy` | accelerometer, light, proximity and compass for the desktop |
| `20-usb-gadget.network` | the USB network, 172.16.42.1 |

`utags` is only read, and the address is never printed. Without that partition,
as in a system in RAM without storage drivers, the radios keep what they have.

The sensors need the owner's own files in `/usr/share/qcom/sm6450/motorola/cusco`,
which `tools/extract-sensor-data-cusco` collects from copies of the phone's
partitions, and the `hexagonrpc` and `libssc` packages. `omamobile-sensors` then
rotates the screen.

Not here yet: the firmware, the sound topology, and starting the processor that Wi-Fi
and Bluetooth run on.
