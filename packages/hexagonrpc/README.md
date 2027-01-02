<!-- SPDX-License-Identifier: MIT -->

# hexagonrpc

Upstream [linux-msm/hexagonrpc](https://github.com/linux-msm/hexagonrpc) packaged for `aarch64`, as a snapshot of main (598b591) with patches. Provides `libhexagonrpc`, `hexagonrpcd` (`hexagonrpcd-sdsp.service`, `hexagonrpcd-adsp-sensorspd.service`, `hexagonrpcd-adsp-rootpd.service`), the `fastrpc` system user (`sysusers.d`), and udev permissions (`0660`, group `fastrpc`) on `/dev/fastrpc-*`.

Device-specific served files (sensor JSON configs, persist registry, and `socinfo` links) belong on the phone under `/usr/share/qcom/<soc>/<vendor>/<device>/` rather than in git, paired with a device systemd drop-in passing `-R <root>`.

## Patches

- `0001`-`0007`: the SM8450 series from [aaronsb/sm-x800-linux](https://github.com/aaronsb/sm-x800-linux) (`pmaports-overlay/temp/hexagonrpcd`), by Fady Ackad (`0001`-`0005`, from upstream PR #26, which was closed rather than merged) and Aaron Bockelie. The Snapdragon Sensor Core on SM8450 and SM8475 rewrites its registry while it starts: with `DIR/sensors/persist/registry` present, `DIR/sensors/persist` is served writable as `/persist/sensors/registry` (the registry, `sns_reg_version`, `temp.json`). It also opens the `sns_registry` local interface for Android properties.
- `0008`: `sns_registry` answers from `DIR/sensors/properties` (`name=value` lines).
- `0009`: `sns_reg_version` (`DIR/sensors/sns_reg_version`, when there is no `DIR/sensors/persist/registry`) and `ssc_hw_rev` (`DIR/socinfo/ssc_hw_rev`), as the 0.5.0 package did.
- `0010` (omamobile): only the registry, `DIR/sensors/persist`, takes writes, and every path in it is opened with `O_NOFOLLOW`, so a link there is never followed out of the tree. The other served trees (sensor configs, DSP libraries, `socinfo`) are read-only, as before the series. `sns_registry` has no built-in table: a phone without `DIR/sensors/properties` gets empty answers, never another device's.

A device always serves a **copy** of its registry, never the mounted `persist` partition: the sensor hub rewrites what it is served. Upstream's open PR #31 keeps the served tree read-only and puts the hub's writes in an overlay, which may be the longer-term way.
