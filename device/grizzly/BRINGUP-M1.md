<!-- SPDX-License-Identifier: MIT -->
# Grizzly M1 bring-up plan

[Stock Composer and UFS trial log](TRIALS-M1.md) · [Hardware and recovery log](TRIALS-M1-HARDWARE.md)

## Where it stands

[v104 and v105](TRIALS-M1.md#panel-and-suspend-results) closed the
reset wait and suspend checks. Defer the first TE dependency on reset
until the panel has initialized and woken. Preserve enabled handoff.
Stock accepted zero layer readings during suspend. Mainline still
needs proof that fetches stop and outstanding reads finish.

[The DSI0 power traces through v115](TRIALS-M1.md#dsi0-shutdown-and-reacquisition)
showed a new ON request before reset after PHY power-off. A second
enable reused a supplier without a new ON request. Check ownership
before each backend acquisition on both paths. Keep the mainline
driver unbound until shutdown and resource lifetimes are proven.

**Keep holding Volume Down through a black screen until Fastboot
is visible. If only one B try remains, select and verify stock A
immediately.** See [return risks](#return-risks) before staging.

## Next steps

1. **Keep live scanout gated.** No repeat is planned. Qualify transfer
   timing, latch identity and safe shutdown offline. Keep buffers mapped and power
   available until all readers have stopped and responses have drained.
   Keep the [flip model](TRIALS-M1.md#offline-single-frame-interrupt-and-fence-handling)
   fail-closed on unknown latch identity. Qualify the BE interrupt bank
   separately before access. Keep mainline frame-start masked and DSI0
   host and PHY TX reads disabled.
2. **Observe startup failures during necessary backups if feasible.**
   The return-check and v93 rescues stopped at lane setup and the v82
   rescue at NOP OUT. None reached the fixture. The [rescue tracing study](TRIALS-M1.md#offline-rescue-tracing-after-v92)
   describes a possible opt-in path. Keep the verified rescue unchanged
   pending separate implementation and validation.

## Before every trial

Before starting a new series, post its question and stopping condition
on [Grizzly issue #26](https://github.com/omamobile/omamobile/issues/26)
and agree on both with the maintainers before the first boot. Record
who approved each attempt, including retries and aborted rescues.

- Stop before reboot or staging if the backup volume has less than
  20 GB free. Follow the [shared modem backup procedure](bringup/NV-STORE.md)
  when using a private store. Take a fresh standalone backup alongside
  the first compact one. Keep an independently verified modem copy on
  another disk before relying on compact backups alone. Obtain approval
  before copying to another disk. Recheck all nine images before staging.
- Obtain approval for the specific operations. Check healthy stock A,
  matching D1 bootloaders, signed images, readback and the return route.
  Keep private backups, captures and device identifiers out of Git.
- After every Android boot, including fallback, require a fresh guarded
  backup of all nine read-only, unmounted NV partitions. Independently
  verify each copy against its phone-side digest. Stop on any failure.
  Keep Android off between rescue and trial. See the [backup decision](https://github.com/omamobile/omamobile/pull/1002#issuecomment-7171826035).
- Keep both returns attended. Record B counters before selecting A,
  verify A before rebooting and check Android after recovery. Report
  each rescue and trial on [#26](https://github.com/omamobile/omamobile/issues/26)
  the same day. Update this summary and the appropriate log.

## Return risks

- **The timed return can leave the phone on a black screen.** Five
  December sessions through v71 needed Power + Volume Down to reach
  Fastboot. Two logs confirm a warm restart request. The [v27 fixture](TRIALS-M1.md#attended-v27-outer-label-trial-and-offline-v28-block-size-repair)
  logged a UFS UIC timeout during restart, and a [v29 rescue](TRIALS-M1.md#attended-v29-retry-stopped-at-nv-reader-startup)
  requested a return at 180.896 s after the reader exited. Neither log
  establishes why the phone stayed black. The [v25 rescue](TRIALS-M1.md#attended-v25-backup-rescue-failure),
  [another v29 rescue](TRIALS-M1.md#attended-resynchronizing-host-rescue-stopped-before-v29)
  and [December 17 v67 retry](TRIALS-M1.md#attended-unchanged-v67-retry) lack a fresh
  console proving the timer fired. Keep every boot attended. Confirm
  Fastboot on screen, check the selected slot and verify stock A after
  recovery. See the [return comparison](TRIALS-M1.md#offline-d1-timed-return-comparison)
  for the last confirmed step in each case.
- **Missing Fastboot can exhaust slot B retries.** During the first
  [v73 Composer rescue](TRIALS-M1.md#attended-d1-composer-v73-startup-trace), the
  rescue ran again without a host and the bootloader fell back to A.
  Stock A recovered intact on this Grizzly. A similar fallback on a
  Pixel 9a cost the data partition. Do not rely on automatic fallback
  to preserve user data. An [extra v76 boot](TRIALS-M1.md#attended-d1-composer-v76-property-directory-trial)
  also left only the second boot's console available after recovery.
  [v78](TRIALS-M1.md#attended-d1-composer-v78-property-handoff-trial) consumed a
  second B try too. Its recovery gate preserved Composer publication
  evidence and suppressed another startup. It cannot prevent re-entry.
  **If the observer reports one B try left, select stock A immediately
  and verify it before rebooting.** Never spend the last try on another
  capture. Hold Volume Down through the black screen until Fastboot
  appears. The [return check](TRIALS-M1.md#attended-fastboot-return-check-after-v80)
  recorded 19.22 s of DRAM training before Fastboot on the cold boot.
  See the [return investigation](TRIALS-M1.md#offline-fastboot-return-comparison-through-v80).

## Verified milestones

- **Boot and recovery.** The Grizzly test phone is back on November D1 stock A.
  Slot B reached [Omarchy systemd and authenticated USB SSH from a read-only
  RAM root](TRIALS-M1-HARDWARE.md#attended-usb-ssh-handoff-trial). Stock A is the recovery path.
- **Storage.** The [v72 UFS trial](TRIALS-M1-HARDWARE.md#attended-v72-slot-b-trial) verified
  read-only GPT discovery and a 4 KiB read through `boot_b`. The
  [v73 trial](TRIALS-M1-HARDWARE.md#attended-v73-slot-b-trial) verified the guarded partition
  range. The [stock D1 RAM rescue](TRIALS-M1-HARDWARE.md#stock-d1-read-only-ram-rescue) can
  back up all nine NV partitions. Persistent installation is pending.
- **Display.** Stock D1 identified the CGYDA panel. The
  [mainline PHY scaffold](TRIALS-M1-HARDWARE.md#slot-b-mainline-dsi0-phy-vote-fixture) acquired
  wrapper → BE → DSI0 and released it in reverse. First native output
  still needs verified APB and external reset readiness and a working
  compressed display pipeline. PHY TX and DSI0 host reads stay disabled.
- **Stock trace.** [Perfetto on A](TRIALS-M1-HARDWARE.md#attended-stock-d1-perfetto-result)
  captured live SurfaceFlinger frames while scrolling. The two vendor
  events remain unavailable. A [resolution switch](TRIALS-M1-HARDWARE.md#attended-stock-d1-resolution-switch)
  captured the Composer configuration call and a matching present
  fence. Take a fresh verified nine-partition backup after the stock
  session before the next Linux trial.

## Failure counts

- **UFS startup through v98.** Twelve lane writes
  timed out across twelve boots. Ten failed setting `0x1560=2`. Nine were diagnostic fixtures (frame-start
  IRQ guard, first v17, both v21 attempts, first v51, v62 retry,
  [v79](TRIALS-M1.md#attended-d1-composer-v79-stopped-at-ufs-lane-setup),
  [v96](TRIALS-M1.md#attended-v96-ufs-lane-timeout) and its
  [retry](TRIALS-M1.md#attended-v96-retry)). The tenth
  was the [v79 retry rescue](TRIALS-M1.md#attended-v79-retry-stopped-in-backup-rescue).
  The [return-check rescue](TRIALS-M1.md#attended-fastboot-return-check-after-v80)
  and [v93 rescue](TRIALS-M1.md#attended-v93-rescue-stopped-at-lane-setup)
  both failed at the earlier write of `0x1580=2`. See the [two-selector
  comparison](TRIALS-M1.md#offline-comparison-of-both-d1-lane-attributes-after-v80).
  The [first six dumps](TRIALS-M1.md#offline-d1-lane-completion-comparison-after-v62)
  and [both v79 dumps](TRIALS-M1.md#offline-comparison-of-both-v79-ufs-stops) showed
  completion pending and enabled after timeout. The assertion time is
  unknown. Separately, the [PHY-reset boot](TRIALS-M1-HARDWARE.md#attended-stock-d1-phy-reset-trace)
  timed out reading `0x1587` and the v62 rescue failed at power mode
  `0x44`. [v80](TRIALS-M1.md#attended-v80-ufs-delivery-result) completed both lane
  writes in 40 and 43 µs. [v81](TRIALS-M1.md#attended-v81-dual-lane-delivery-result)
  captured both selectors twice with all four results successful.
  [v97](TRIALS-M1.md#attended-v97-frame-rejection) continued past a
  separate `0x1569=1` timeout. Exclude it from the lane counts.
- **UFS shutdown through v98.** The 29 distinct retained `0xd085=1`
  timeouts include [23 through the first v64 boot](TRIALS-M1.md#offline-d1-shutdown-and-lane-timeout-comparison),
  then the v64 retry, v66, the v73 retry, v80,
  [v84](TRIALS-M1.md#attended-v84-cpu-0-idle-and-irq-result) and
  [v94](TRIALS-M1.md#attended-v94-composer-frame-start-and-fence). Count each attribute
  error timestamp once across overlapping console and DropBox copies.
  [v95](TRIALS-M1.md#attended-v95-trigger-and-fence-result) and the
  [second v96 retry](TRIALS-M1.md#attended-v96-second-retry) timed out
  on `0x8118=0` during shutdown. Exclude these from the `0xd085`
  and startup counts.
- **Backup failures through v98.** Sixteen rescue attempts
  ended without a verified backup. Eleven failed at the USB reader or
  transport. Five never yielded a verified reader (shader, v16, v17 retry,
  v25 and one v29 attempt), three readers exited with status 15 (two v29
  attempts and v43), v52 rejected the `devinfo` scan order, and two v29
  transfers timed out mid-copy. The [first v62 rescue](TRIALS-M1.md#attended-v62-backup-rescue-stopped-before-the-binder-trial)
  failed earlier at UFS power mode `0x44`. The v79 retry, return-check and v93
  rescues stopped at lane setup and count in both lists. The
  [v82 rescue](TRIALS-M1.md#attended-v82-backup-rescue-stopped-at-ufs-nop-out)
  stopped at UFS NOP OUT. [v83](TRIALS-M1.md#attended-v83-d1-nop-out-result)
  completed NOP OUT on its first attempt. Each failure stopped the trial
  before the fixture boot. Recovered errors within a verified backup are
  excluded.

See the [D1 recovery and trial record](NOTES.md#november-d1-recovery-and-first-light-checks)
and the [kernel provenance and fixtures](bringup/README.md). Coordinate with
the October-build Grizzly in [#26](https://github.com/omamobile/omamobile/issues/26).
