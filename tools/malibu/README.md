<!-- SPDX-License-Identifier: MIT -->
# Malibu D1 Stock KMS Diagnostic (`malibu-stock-kms-probe.c`)

Minimal dependency-free DRM/KMS ioctl caller (`DRM_IOCTL_MODE_GETRESOURCES`,
`GETCONNECTOR`, `GETENCODER`, `CREATE_DUMB`, `ADDFB2`, `SETCRTC`, and optional
`DRM_IOCTL_MODE_ATOMIC` / `OBJ_GETPROPERTIES`) built to inspect or trigger
cold DSI0 / CGYDA (`1280x2856`) or DSI1 / PKKDA (`1344x2992`) modeset against
stock D1 `vs_drm.ko` + `mipi-dsi2h.ko` + `mipi-cdphy.ko` + `panel-gs-pkcgda.ko`
directly from Linux rescue, without booting Android `init`, `servicemanager`,
`hwcomposer`, or `SurfaceFlinger`.

## Build

Compile statically for `aarch64` rescue initramfs / RAM overlays or natively:

```sh
aarch64-linux-gnu-gcc -static -Wall -Wextra -Werror -O2 \
  -o malibu-stock-kms-probe tools/malibu/malibu-stock-kms-probe.c
```

## Options

- `--card <path>`: DRM device path (default `/dev/dri/card0`)
- `--dump`: Read-only inspection; print connectors, modes, CRTCs, planes, and DRM properties without allocating or scanning out
- `--atomic`: Use `DRM_CLIENT_CAP_ATOMIC` + `DRM_IOCTL_MODE_ATOMIC` (`ALLOW_MODESET`) instead of legacy `SETCRTC`
- `--hold <sec>` / `--no-hold`: Hold scanout for `<sec>` seconds before cleanup (default `2`, `--no-hold` sets `0`)

## Verification Status

- `--dump --card /dev/dri/card0` has been executed read-only on Pixel 11 Pro XL (`kodiak`) Stock-D1 (`6.12.81`, `vs_drm`, `ro=1` UFS), enumerating 4 CRTCs, 2 connectors (`DSI-1` `1344x2992@120` + DP disconnected), 5 encoders, and 14 planes.
- Legacy `SETCRTC` and `--atomic` modeset paths are verified offline via `tests/malibu-stock-kms-probe` (intercepted DRM ioctl harness) and await attended phone display observation.
