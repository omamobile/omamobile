<!-- SPDX-License-Identifier: MIT -->
# lpac (Omamobile build)

[lpac](https://github.com/estkme-group/lpac), the open local profile
assistant (GSMA SGP.22) for eSIM chips. Arch Linux ARM doesn't package it.
`omamobile-esim` (in `omamobile-modem-sit`) runs it to download, enable,
disable and delete profiles on the phone's eUICC, answering its APDUs over
the modem's SIT channel (`lib/esim.py`).

Build and install it on the phone:

```sh
tools/phone-install-package packages/lpac
```

- **Version:** a commit on lpac's main (`2b8cfbc`), not the 2.3.0 tag. 2.3.0's
  stdio driver tests `json_request()` the wrong way round and stops after its
  first request (reported as lpac#436, fixed on main by lpac#399). Move to the
  next tag once it carries that fix.
- **Drivers built:** the `stdio` APDU driver (what `omamobile-esim` talks to)
  and the `curl` HTTP driver (the SM-DP+ over HTTPS). PC/SC, AT, QMI and MBIM
  are left out: the phone has none of those modems or readers.
- **cJSON:** Arch's own `cjson` (`-DUSE_SYSTEM_DEPS=ON`). The cJSON fork
  lpac fetches otherwise differs only in its CMake files
  (DaveGamble/cJSON#949, #955); lpac's stdio driver works with Arch's.
- **Opt-in:** `tools/build-packages` builds it only when named
  (`NAMED_ONLY`), so it is not in the nightly repository; build it yourself to
  use `omamobile-esim`.
- **Licences:** the `lpac` program and its drivers are AGPL-3.0-only;
  `libeuicc` is LGPL-2.1-only (upstream also offers it under a commercial
  licence, not used here); `utils/lpac/list.h` is GPL-2.0-only;
  `euicc/sha256.c` is CC0-1.0; `cjson-ext` and the build files are MIT.
- Run lpac through `omamobile-esim`, not by itself: without the bridge it has
  no way to reach the eUICC.
