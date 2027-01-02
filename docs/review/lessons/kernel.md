<!-- SPDX-License-Identifier: MIT -->
# Review lessons: Kernel (linux-omamobile) (part 1 of 5)

Part of [the review lessons](../LESSONS.md), which says how they are used and how they grow.

- **L-1506. Each mode of a camera sensor driver is compared with the named
  source on its own, and comments are searched for vendor names.** *Why:* this
  driver came from a GPL tree with its authors kept, and only one added mode
  took its values from a vendor's camera package. The credit of the whole file
  hid that. *Check:* `git diff <base>...<head> -- drivers/media/i2c | grep -n
  -i 'camera files\|vendor\|xiaomi\|chromatix\|sensormodule'`, then diff every
  register table against the file at the cited commit and ask for a source for
  each table that isn't there. Extends L-544 and L-1404. *From:* kernel #549,
  round 103, 2027-01-01.
- **L-1505. A camss change is mapped to phones by its operation tables, not by
  its title.** *Why:* a series written for SDM670 changed `camss-vfe.c`, which
  SM8250 and later phones share. *Check:* for each changed function, `git grep
  -n '<function>' <head> -- drivers/media/platform/qcom/camss` for the
  `vfe_hw_ops` that name it, then the `.hw_ops` of each SoC in `camss.c`, and
  ask one owner per group for a run. *From:* kernel #548, round 103,
  2027-01-01.
- **L-1504. When a handler re-registers an object, compare it with the other
  places that register it.** *Why:* the other paths may queue follow-up work
  the new one misses. In #542 the replaced UCSI partner lost its altmodes,
  because only the power-mode and CAM bits queue that scan, and the author's
  own logged change word had neither. *Check:* list every caller of the
  register function and what each does next; decode the logged event bits by
  hand. *From:* kernel #542, round 103, 2027-01-01.
- **L-1503. Before a PR passes on a return value that was ignored, read every
  implementation of that callback.** *Why:* an ignored value can carry a
  deliberate non-zero result. `tcpci_maxim_core.c` returns -1 to skip the
  generic setup, and #525 would have removed the USB-C port on the Pixel 9a at
  every boot, with CI green. *Check:* grep for every assignment of the
  callback, read each return, then list our phones with that driver enabled
  and not blacklisted. *From:* kernel #525, round 103, 2027-01-01.
- **L-1502. A "the module won't load with an unknown parameter" sentence is
  checked in the kernel.** *Why:* `unknown_module_param_cb()` warns and
  returns 0, so the module loads with the option ignored; two people stated
  the opposite on this PR, and for a safety option the real case (running
  without it) is the one to review. *Check:* `git grep -n -A12
  'unknown_module_param_cb' kernel/module/main.c`, then read what the driver
  does with that option at its default. *From:* #1792, round 103, 2027-01-01.
- **L-1501. An interrupt number copied from a binding example is checked
  against the vendor's device tree.** *Why:* the example in
  `qcom,pmi8998-fg.yaml` has 4 where the vendor's `msoc-delta` is 3. The
  vendor driver's enum is only a table index and looks like it confirms 4.
  *Check:* read `interrupt-names` beside `interrupts` in the vendor dtsi, and
  compare with a sibling PMIC on main. *From:* kernel #496 (a near miss here),
  round 102, 2026-12-31.
- **L-1500. A "harmless" probe warning is followed to the code that runs
  because of it.** *Why:* #496's "Failed to get charger supply: -2" switched
  the gauge to a fallback whose sign test is inverted. *Check:* grep the
  driver for the pointer or flag the warning leaves unset, and read every
  branch that tests it. *From:* kernel #496, round 102, 2026-12-31.
- **L-1499. A panel init sequence that matches the vendor's panel file is also
  compared with the board files that include it.** *Why:* #218 equals the
  shared panel `.dtsi` byte for byte, while the production board's
  `dipper-p0.dtsi` overrides `qcom,mdss-dsi-on-command` without nine of its
  commands. *Check:* follow the includes from the production board's dts and
  grep each file for `mdss-dsi-on-command`; the last one wins. *From:* kernel
  #218, round 102, 2026-12-31.
- **L-1498. For a charger that raises a limit, list what the chip does alone
  when the kernel hangs.** *Why:* every clean exit restored the float, while
  probe had turned off the chip's watchdog and charge timer. *Check:* grep the
  probe for the watchdog and timer fields, and add a "kernel hung" row to the
  table of exits. *From:* kernel #267, round 102, 2026-12-31.
- **L-1497. A driver table folded from a vendor's table is compared by script
  with the folding rule written down.** *Why:* a plain diff of k#513's pin
  table showed 106 differing lines, all of them `qup1_se0_l0` against
  `qup1_se0` or `qdss_gpio15` against `qdss_gpio`; with "the new name is a
  prefix of the old one" as the rule, none was left. *Check:* parse both
  tables into cells, state the allowed renames, and list only cells outside
  them. Extends L-1357. *From:* kernel #513, round 102, 2026-12-31.
- **L-1496. A board series is checked against the device's own notes for nodes
  that have only booted badly.** *Why:* the pen node arrived enabled while the
  notes recorded a black screen from the one kernel that had it. *Check:* grep
  `device/<x>/*.md` for each new node's part name and "black screen", "hang"
  or "not established". *From:* kernel #507, round 102, 2026-12-31.
- **L-1495. A driver that serves two buses is built with each bus off and with
  one as a module.** *Why:* the normal configuration has both, so the gate's
  W=1 build passes. *Check:* `scripts/config -d SPI`, then I2C=m with the
  driver built in, and `llvm-nm -u` for symbols that live in a module. *From:*
  kernel #506, round 102, 2026-12-31.
- **L-1494. A quirk set in a shared `case` is checked against every label
  above it.** *Why:* the labels share the code, so the quirk reaches every
  chip listed there. *Check:* list the labels, then `git grep` their
  compatibles in the DTS files and name the phones. *From:* kernel #505, round
  102, 2026-12-31.
- **L-1493. A fix ported from another kernel version is looked up in our
  branch's own log before it is reviewed.** *Why:* the QRTR wait was written
  for a tree without the upstream fix, and the PR's own base already had it.
  *Check:* `git log --oneline <base> -- <dir>` and `git log -S'<the state
  variable>'` for each ported fix. *From:* kernel #505, round 102, 2026-12-31.
- **L-1492. A reserved-memory region added to a shared SoC dtsi is checked for
  overlap on every board that includes it.** *Why:* a disabled remoteproc's
  region still takes effect, and this one covered two Chromebook-class boards'
  video and audio firmware memory; W=1 builds stay silent. *Check:* decompile
  each including board's DTB before and after and compare the `reg` ranges
  under `/reserved-memory` pairwise. *From:* kernel #504, round 102,
  2026-12-31.
- **L-1491. "Ported from the mailing list" is checked by parsing both register
  tables, then reading the posting's ` *From:* ` and sign-offs.** *Why:*
  kernel #503's tables were identical to the 2020 posting, so the provenance
  was clean and the authorship wasn't. *Check:* the patchwork API's `diff` and
  `content` for the named posting. From: kernel #503, round 102, 2026-12-31.
- **L-1490. A register-width fix in a later commit means the earlier one wrote
  neighbouring registers.** *Why:* rebase merges keep both commits, so a
  bisect can land on the bad one. *Check:* compare `val_bits` across the
  commits. *From:* kernel #502, round 102, 2026-12-31.
- **L-1489. A driver described as "telemetry only" is read at every commit,
  not only the head.** *Why:* kernel #502's first commit programmed charge
  limits and enabled charging; the third removed it, and rebase merges keep
  both. *Check:* `git show <each commit>:<driver> | grep -n
  'regmap_\(write\|update\)\|i2c_smbus_write'`. *From:* kernel #502, round
  102, 2026-12-31.
- **L-1488. `GPIOD_ASIS` needs a direction call later.** *Why:* a value set on
  an input returns -EPERM, usually ignored. *Check:* grep the driver for
  `gpiod_direction_`. *From:* kernel #501, round 102, 2026-12-31.
- **L-1487. When a callback starts using driver data, check that the data is
  set before the object that owns the callback is registered.** *Why:* kernel
  #501 changed backlight callbacks from `dsi` to `mipi_dsi_get_drvdata(dsi)`,
  while probe sets it after registering the backlight. *Check:* for each new
  `*_get_drvdata()` in a callback, compare the line of `*_set_drvdata()` with
  the register call. *From:* kernel #501, round 102, 2026-12-31.
- **L-1486. A missing speed-bin entry is a safety question, not only a missing
  feature.** *Why:* `a6xx_set_supported_hw()` falls back to bin 0, whose table
  may allow a higher clock than the part's rating. *Check:* compare the top
  OPP of bin 0 with the vendor's top level for the new fuse. *From:* kernel
  #500, round 102, 2026-12-31.
- **L-1485. When a PR defines firmware structures from a public vendor header,
  compile that header with the vendor's production config and print the
  offsets of every field the driver writes.** *Why:* k#487's sizes and
  `static_assert`s were all consistent with each other, and two rounds passed
  them, while `state` sat 16 bytes from where the firmware reads it. *Check:*
  a small C file with the vendor's include paths and config header that prints
  `offsetof` for each field, compared with the PR's asserts; check the vendor
  tag's version against the one the firmware reports. *From:* kernel #487,
  round 102, 2026-12-31.
- **L-1484. Before reporting that a driver leaves out a mechanism the vendor's
  driver has, find the flag that turns it on for this chip.** *Why:* on kernel
  #401 Google's SPMI driver has a hardware lock and its device tree gives the
  lock's registers, but the flag isn't set for `google,smartdv-spmi`, so
  leaving it out is right; the review nearly asked for it. *Check:* read the
  vendor's match data for the compatible and grep each use of the flag.
  Extends C-1. *From:* kernel #401, round 102, 2026-12-31.
- **L-1483. Before judging a "not in the vendor's published source" statement,
  look in the newest published tree, not the one the author used.** *Why:* on
  kernel #394 the post-quantum load command and Malibu's audio command
  numbers, described as unpublished and partly read from a compiled driver,
  are in the Android 17 QPR2 source. That changes a provenance question into a
  message fix. *Check:* `grep -rni '<the constant>'` over the newest branch
  that carries the SoC, and note the file, line and licence. *From:* kernel
  #394, round 102, 2026-12-31.
- **L-1482. A PCI quirk that removes an ASPM capability is read for what
  `pcie_aspm_cap_init()` then skips.** *Why:* k#510 said nothing changes with
  the policy at `performance`, but the early return also skips the common
  clock setup and its retrain. *Check:* read the function from the first
  `aspm_*_support` test down and list each write it no longer makes, on every
  phone that has the device ID. *From:* kernel #510, round 101, 2026-12-30.
- **L-1481. A status newly accepted as success is checked for every answer
  that carries it.** *Why:* on kernel #514 a Type 2 tag's ACK and NAK both
  arrive with status 0x14, so accepting the status turned a refused write into
  a reported success. *Check:* list the replies that share the status, then
  read the consumer (here neard's `data_write_resp()`) for whether it looks at
  the payload, and look for a sibling stack in the same tree that already
  decides it (`net/nfc/digital_technology.c`). *From:* kernel #514, round 101,
  2026-12-30.
- **L-1480. "Affects every dwc3 host" is narrowed with `dr_mode` per board
  before a phone test is asked for.** *Why:* `git grep dr_mode` showed the
  reference phone is peripheral only, so a 7 Pro test would have proved
  nothing. *Check:* grep the board and SoC files for `dr_mode` and
  `usb-role-switch`, and list who can be a host. *From:* kernel #520, round
  101, 2026-12-30.
- **L-1479. Work moved to a freezable queue is checked against every suspend
  path that cancels it, and the "pending" flag its producer tests.** *Why:*
  `ucsi_suspend()` cancels the work and leaves `EVENT_PENDING` set, so the
  producer never queues again. *Check:* grep for `cancel_work_sync` on the
  moved work and for the `test_and_set_bit` in front of `queue_work`, and find
  who clears the bit when the work never ran. *From:* kernel #519, round 101,
  2026-12-30.
- **L-1478. A shared SoC patch is looked up on patchwork by file and topic
  before it is reviewed as new.** *Why:* two of three commits here had
  mainline equivalents from September with one more line (`use_rpm`) and a
  stricter binding. *Check:* `curl
  'https://patchwork.kernel.org/api/1.3/patches/?project=<list>&q=<words>&order=-date'`
  (the `project` parameter is required), then compare the hunks. *From:*
  kernel #508, #519 and #520, round 101, 2026-12-30.
- **L-1477. A derived board file is diffed for what it dropped, not only for
  what it changed.** *Why:* kernel #509 left out the SD card's two supplies
  that its source board has, and nothing in the message or the checks mentions
  it. *Check:* `diff <source board> <new board> | grep '^<'`, and for each
  dropped supply, pin state or reservation find the reason or ask. *From:*
  kernel #509, round 101, 2026-12-30.
- **L-1476. Before a probe refusal is "fixed", every other driver that matches
  the same compatible is listed.** *Why:* kernel #494 read max17042's -ENODEV
  on `maxim,max77705-battery` as a bug, while it is what lets `simple-mfd-i2c`
  bind the device and create the battery and hwmon children. *Check:* `git
  grep -n '"<compatible>"' -- drivers` for each compatible whose probe result
  changes. With two drivers on one bus, ask which one should own the device
  and what is lost if the other wins. *From:* kernel #494, round 101,
  2026-12-30.
- **L-1475. A new SoC's device tree is compared line by line with what was
  posted upstream, not only with what was merged.** *Why:* kernel #493's pin
  file matched an unmerged 2025 posting. Every gate passed, and upstream's
  tree has no such file to compare with. *Check:* search commits and
  mailing-list archives for the SoC name with "add initial support", fetch the
  patch, and count how many of the PR's non-blank lines are in it. Report the
  count and ask, without assuming how it happened. Extends L-1207. *From:*
  kernel #493, round 101, 2026-12-30.
- **L-1474. A reset added to an init path is checked for every software copy
  of a register it clears.** *Why:* #489 added a soft reset after
  `msm_devfreq_resume()` had saved the busy counter, and the review checked
  only what the reset would wipe in hardware. *Check:* for a new reset, list
  what the resume path reads before it (`gpu_busy`, saved counters, shadow
  registers) and who subtracts or restores it later. *From:* kernel #491 with
  #489, round 101, 2026-12-30.
- **L-1473. A PR that accepts a new chip revision is checked for everything
  the vendor driver does differently on it, not only the values the PR adds.**
  *Why:* #384's three B2 addresses were right, while our driver's
  unconditional errata for older revisions would have run on B2 too; the old
  "unsupported revision" refusal had hidden that. *Check:* `grep -n
  'revid\|REVID' <vendor file>`, and for each branch find the matching code in
  our driver and whether it is conditional. *From:* kernel #384, round 101,
  2026-12-30.
- **L-1472. A "suspended?" check in an interrupt handler is read for whether
  it still answers when runtime PM is disabled.** *Why:*
  `pm_runtime_suspended()` is false whenever `disable_depth` is above 0, which
  is the case in late suspend and after a shutdown callback's
  `pm_runtime_disable()`. *Check:* for each `pm_runtime_suspended()` that
  guards a register access, list the phases it can run in; where runtime PM
  may be off, ask for `pm_runtime_status_suspended()`, and check that the
  status is set active before the interrupt is requested. *From:* kernel #382,
  round 101, 2026-12-30.
- **L-1471. A wait for a device's first frame is checked on the close path
  too.** *Why:* `ndlc_close()` calls `enable()` to reset the chip, so a boot
  wait added for opening also delays every close. *Check:* `git grep -n
  'ops->enable'` for every caller of the function that gains the wait. *From:*
  kernel #381, round 101, 2026-12-30.
- **L-1399. Two devices on one SPI bus with GPIO chip selects are checked
  against what the controller does with its native chip select.** *Why:* on
  `omamobile` the s3c64xx driver drives the native one as well, so a volume or
  limit written to one of k#460's amplifiers would reach both. *Check:* for a
  board with `cs-gpios`, read the host's `set_cs` on the base for GPIO devices,
  and `git merge-base --is-ancestor` each fix the message names. *From:* kernel
  #460, round 98, 2026-12-24.
- **L-1398. When a driver change turns on a firmware handshake offload, read
  what the supplicant does with that flag for every key type, not only the one
  tested.** *Why:* wpa_supplicant 2.11 and 2.12 stop handling handshake frames
  for all key types once the PSK offload is advertised, but hand over the key
  only for PSK and FT-PSK. *Check:* grep `WPA_DRIVER_FLAGS_4WAY_HANDSHAKE_PSK`
  in `wpa_supplicant.c`, and walk PSK, PSK-SHA256, FT-PSK, SAE and Enterprise
  through the driver's connect function. *From:* kernel #471, round 98 (from
  reading the source; not yet confirmed on a phone), 2026-12-24.
- **L-1397. When two PRs add a guard for the same missing state, compare their
  return values, not only the conflict.** *Why:* #464 leaves a bound device
  without driver data and returns 0 from suspend; #390 returns -EBUSY there,
  which would block every suspend. *Check:* `git grep` the guard's condition in
  both heads and walk the state one creates through the other. *From:* kernel
  #464 with #390, round 98, 2026-12-24.
- **L-1396. When a driver asks the firmware again while handling a queued
  event, treat "the answer is about something newer" and "no answer" as
  different cases.** *Why:* #464 treated both as an unknown target and
  disconnected a working link. *Check:* for each event handler with a second
  firmware query, walk two events in a row before the first is handled, and see
  what the second one finds. *From:* kernel #464, round 98, reported by
  Somnius, 2026-12-24.
- **L-1395. A suspend callback that returns an error when its device isn't
  working is checked for the device that never works again.** *Why:* #390's
  `-EBUSY` guard is right during setup and stops the whole phone from sleeping
  after a failure. *Check:* for each new error return in a suspend path, name
  the state that causes it and what ends that state. *From:* kernel #390, round
  98, 2026-12-24.
- **L-1394. A property write that queues work is checked against the unwind
  order.** *Why:* devm cancelled the poll before the supply went, so a write
  re-armed it. *Check:* for each `mod_delayed_work` or `schedule_*` in
  `set_property`, find the cancel and the unregister and which comes first; ask
  for `disable_delayed_work_sync` or a gate flag. *From:* kernel #479, round
  98, 2026-12-24.
- **L-1393. A new power-supply attribute is checked against every script that
  tests for its presence.** *Why:* `[[ -w charge_control_end_threshold ]]` in
  the 9a's package switched to a branch that never lifts an inhibit. *Check:*
  `git grep -n '<attribute>' origin/main -- packages` in omamobile, then run
  each hit on a stand-in sysfs with and without the file, from the state a
  crash leaves. *From:* kernel #479, round 98, 2026-12-24.
- **L-1392. A node that describes something an older comment calls "not
  described yet" is grepped for that comment.** *Why:* `mfc`'s comment relied
  on `pd_mfc` being absent. *Check:* `git grep -n '<label>' <head> -- <dtsi>`
  for every new label. *From:* kernel #478, round 98 (found by Somnius),
  2026-12-24.
- **L-1391. A new power domain "like gs101's" is compared with that SoC's own
  power-off sequence, not only its offset.** *Why:* k#478's twelve offsets were
  right, but Google's zuma table clears `CMU_*_CONTROLLER_OPTION` before
  `CONFIGURATION`, which gs101's doesn't for g2d and mfc, and the driver has no
  such step. *Check:* in kernel/google-modules/soc/gs, diff `<block>_off[]` in
  `cal-if/<soc>/flexpmu_cal_local_<soc>.h` with gs101's; list each extra write.
  *From:* kernel #478, round 98, 2026-12-24.
- **L-1390. A cleanup added to a retry loop is followed out of the loop's last
  failure as well.** Kernel #474's loop cleans up between attempts and breaks
  before the cleanup on the last one, so the next suspend does it; a guard
  placed in the loop would have left that second path open. *Check:* for each
  error return of the retried call, write down what is still allocated, then
  list every caller of the cleanup function (`git grep -n '<cleanup>('`), the
  next suspend and the driver's remove included, and ask for the check inside
  the cleanup. Extends L-776 and L-727. *From:* kernel #474, round 98,
  2026-12-24.
- **L-1389. The words "confined" and "isolated" next to a restricted DMA pool
  are checked against the reference phone's own comment on its pool.** Kernel
  #473's binding, comment and message said the pool confines a bus-master
  chip's DMA; it only places Linux's buffers, as `gs201-cheetah.dts` says at
  `wifi_dma_pool`, and our own comment on #255 had said the chip "can reach
  only the memory we give it". *Check:* `git grep -n -i
  'confine\|isolat\|protect' <head> -- <the files>` and the commit messages,
  and for each hit name what enforces it (an IOMMU, an S2MPU, or only the
  allocator). Extends L-905 and L-777. *From:* kernel #473, round 98,
  2026-12-24.
- **L-1369. A sysfs or module-parameter knob over `clk_set_rate()` is checked
  for what the writer is told.** The clock core drops the driver's `set_rate`
  error and skips the call when the cached rate matches, so the write reports
  success either way. *Check:* read `clk_change_rate()` and
  `clk_core_set_rate_nolock()` on the base, then ask for a refresh before and a
  read-back after. *From:* kernel #466, round 97, 2026-12-23.
- **L-1357. Panel sequences taken from a phone's dtbo are compared by script
  with the vendor's public panel file, timing by timing.** *Why:* OnePlus's
  file holds four timings whose HBM sequences differ in two bytes and their
  waits; only the 1440x3120 90 Hz one matches, which also proves the right one
  was taken. *Check:* parse each `qcom,mdss-dsi-*-command` array into type,
  wait and payload, diff the payloads against the driver's writes for every
  timing, and name the one that matches. Extends L-412. *From:* kernel #470,
  round 96, 2026-12-23.
- **L-1356. A driver's "turns itself off" promise is walked through a failed
  off, including what the userspace client does next.** *Why:* kernel #470
  keeps `hbm` set after a failed off sequence, then cancels the timer, the
  timed work does not retry, the backlight ignores writes while `hbm` is set,
  and the bridge forgets HBM was on, so one failed DSI write leaves an OLED at
  full brightness. Order checks alone (re-arm, cancel, remove) pass. *Check:*
  for each delayed "off" work, make the off command return an error in both
  callers (the attribute and the work), and list what is still queued, what the
  state flag blocks, and whether the client writes "off" again. Extends L-332
  and L-302. *From:* kernel #470 with #931, round 96, 2026-12-23.
- **L-1355. For a PIO timeout, ask for the FIFO level at the timeout before
  asking for boots.** *Why:* on kernel #204 we asked for A/B boots with one
  amplifier held back, though the other already loaded cleanly on every logged
  boot; the level the driver never reads says in one failure whether the
  transfer or only its interrupt was lost. *Check:* find the early return on
  the wait (`git grep -n -A2 wait_for_completion_timeout <driver>`), and name
  the status register that separates "didn't finish" from "finished, no
  interrupt". Extends L-440 and L-687. *From:* kernel #204, round 96,
  2026-12-23.
- **L-1331. "Ported from" in a commit body is checked against the author and
  sign-off lines.** The sign-off gate passes when one person signs everything,
  so 77 ported commits with the original author dropped came through as ok.
  *Check:* `git log -i -E --grep='(ported|imported|cherry-picked) from'` and
  compare each hit's author and `Signed-off-by` with the source's. *From:*
  kernel #458, round 95, 2026-12-22.
- **L-1330. An opt-in property on one device is checked in the other driver
  that acts on it.** Kernel #465 gates the AK7375's half on
  `omamobile,powered-with-sensor`, but the sensor driver powers any
  `lens-focus` target, so the 7 Pro's ultrawide changed too and the description
  didn't list it. *Check:* for each new opt-in DT property, grep every driver
  the PR touches for the code that serves it, and grep
  `device/cheetah/overlays` for the phandle that reaches it. *From:* kernel
  #465, round 95, 2026-12-22.
- **L-1329. New gates in a clock driver's shared table are writes on every
  phone of that SoC, whatever the device tree uses.** Kernel #460 said its USI1
  clocks "don't change any other board", while `CLK_IS_CRITICAL` and the
  manual-mode list act at registration on the Pixel 9a too. *Check:* for each
  id added to a `samsung_gate_clock` table or a `clk_regs` list, list the
  boards that bind that CMU, and ask whether the read-only list serves the
  bootloader-owned case. Extends L-206 and L-384. *From:* kernel #460, round
  95, 2026-12-22.
- **L-1328. A pin drive value taken from a stock file is decoded through the
  vendor's header.** #459 had 2 (X3) where the vendor's dtsi says X1 (0), while
  the sibling pull request used the same scale correctly. *Check:* fetch
  `include/dt-bindings/pinctrl/<soc>.h` and map each `DRV_Xn`. Extends L-388.
  *From:* kernel #459 with #460, round 95, 2026-12-22.
- **L-1327. A "not set yet" state in a limit-setting driver is checked against
  what a warm reset leaves in the chip, not only against a cold boot.** Kernel
  #450's `temp_range < 0` meant "the bootloader's voltage is in place", while
  its own message said a reset that skips `.shutdown` leaves the driver's 4.48
  V there. *Check:* for each "before the first X, nothing changes" branch, list
  the register values probe can find (bootloader's, this driver's raised one,
  its hold), and walk each with X never arriving. Extends L-1138 and L-1294.
  *From:* kernel #450, round 95, 2026-12-22.
- **L-1326. A poll moved to a freezable workqueue is read for what stays
  programmed while it is frozen.** Kernel #442's fix is right for the bus, but
  it leaves the charger's input limit as it was before the sleep, while the pad
  can restart at a lower profile. *Check:* for each work item a fix makes
  freezable, list the hardware state it keeps current (a limit, a mode), say
  who corrects it during a sleep, and put a read of it at each wake into the
  phone test. Extends L-367. *From:* kernel #442, round 95, 2026-12-22.
- **L-1298. A poll that treats a failed bus read as "the part has gone" is
  checked for what one bad read does, and for the bus's own suspend window.**
  Kernel #442's 2 s poll ran on `system_wq` and stopped itself after one error,
  while `i2c-exynos5` refuses transfers from `suspend_noirq` to `resume_noirq`;
  a phone asleep on a pad could end up not charging, and three clean lift-offs
  awake could not show it. *Check:* for each new `delayed_work` that does I2C
  or SPI, read which workqueue it is on, `git grep -n 'mark_adapter_suspended'
  drivers/i2c/busses/<host>`, and what re-arms the work after an error. Extends
  L-861 and L-332. *From:* kernel #442, round 94, 2026-12-21.
- **L-1297. A fix for lost writes is asked for the run after it and for the
  state of the root that lived through the fault.** *Check:* look in the
  message for a count after the change, and ask for a file system check before
  accepting other results from that install. *From:* kernel #453, round 94,
  2026-12-21.
- **L-1296. A board file made by renaming a sibling's is diffed against it for
  comments that record measurements.** #453 changed "hotdog" to "guacamole" and
  kept "(Android 12 ABL)" and "garbage on this phone" on a phone with another
  bootloader. *Check:* diff the two board files, and for each unchanged comment
  with a date, version, reading or "this phone", ask where it was measured.
  *From:* kernel #453, round 94, 2026-12-21.
- **L-1295. A driver rewritten to a vendor driver's interface is checked for
  the vendor's copyright lines, not only for its SPDX tag.** *Why:* kernel
  #456's header names Google's `qbt_handler` as its source and carries its
  structs, enums and ioctl numbers, but not its two copyright lines; the gate
  checks neither. *Check:* fetch the named vendor file, `head -10` it, and grep
  the new file for each `Copyright` line. *From:* kernel #456, round 94,
  2026-12-21.
- **L-1294. A charger driver that raises the voltage by temperature is read for
  what it does when the reading disappears after the raise, not only before the
  first one.** Kernel #450's `if (!bt.found) return;` is safe at boot, when the
  bootloader's voltage is still set, and unsafe afterwards, when 4.48 V stays
  with nothing checking it; its header described only the first case. *Check:*
  for each early return in a limit-setting path, write down the register's
  value at that point for "never set" and "already raised", and compare both
  with the comment. Extends L-1138 and L-1172. *From:* kernel #450, round 94,
  2026-12-21.
