<!-- SPDX-License-Identifier: MIT -->

# hexagonrpc

Upstream [linux-msm/hexagonrpc](https://github.com/linux-msm/hexagonrpc) packaged for `aarch64`, as a snapshot of main (598b591) with patches. Provides `libhexagonrpc`, `hexagonrpcd` (`hexagonrpcd-sdsp.service`, `hexagonrpcd-adsp-sensorspd.service`, `hexagonrpcd-adsp-rootpd.service`), the `fastrpc` system user (`sysusers.d`), and udev permissions (`0660`, group `fastrpc`) on `/dev/fastrpc-*`.

Device-specific served files (sensor JSON configs, persist registry, and `socinfo` links) belong on the phone under `/usr/share/qcom/<soc>/<vendor>/<device>/` rather than in git, paired with a device systemd drop-in passing `-R <root>`.

## Patches

- `0001`-`0007`: the SM8450 series from [aaronsb/sm-x800-linux](https://github.com/aaronsb/sm-x800-linux) (`pmaports-overlay/temp/hexagonrpcd`), by Fady Ackad (`0001`-`0005`, upstream PR #26) and Aaron Bockelie. The Snapdragon Sensor Core on SM8450 and SM8475 rewrites its registry while it starts: with `DIR/sensors/persist/registry` present, `DIR/sensors/persist` is served writable as `/persist/sensors/registry` (the registry, `sns_reg_version`, `temp.json`). It also opens the `sns_registry` local interface for Android properties.
- `0008`: `sns_registry` answers from `DIR/sensors/properties` (`name=value` lines) before its built-in table, which is the Galaxy Tab S8+'s.
- `0009`: `sns_reg_version` (`DIR/sensors/sns_reg_version`, when there is no `DIR/sensors/persist/registry`) and `ssc_hw_rev` (`DIR/socinfo/ssc_hw_rev`), as the 0.5.0 package did.
