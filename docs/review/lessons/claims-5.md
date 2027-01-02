<!-- SPDX-License-Identifier: MIT -->
# Review lessons: Claims and evidence (part 5 of 5)

Part of [the review lessons](../LESSONS.md), which says how they are used and how they grow.

- **L-649. A tool's documentation isn't a record of a run, and a console that
  ends at the confirm prompt doesn't show the write.** Kodiak's "both slots"
  came from the installer's online description, through the contributor's
  assistant; the correction's evidence then ended at "Flash these images? …
  ^C". *Check:* for any "the installer wrote X" or "didn't write Y", ask for
  the run's own write lines (`install.log`, the `fastboot flash` output), and
  read a pasted console to its last step before accepting it as evidence of a
  write. Extends L-29 and L-562. *From:* #511, round 46, 2026-11-09.
- **L-650. A phone run in an app's preview or demo mode is checked for what
  the mode skips.** #526's `--preview` replaces the device reads with
  fictional data and skips the D-Bus registration, so the phone screenshot and
  smoke report covered neither the real About page nor the single-instance
  path, and the contributor's private app owned the same bus name. *Check:*
  `grep -n 'preview\|demo' main.*` for every branch the flag skips, and ask
  for the run on a phone where no other owner of the app's bus name or files
  is installed. Extends L-361 and L-567. *From:* #526, round 46, 2026-11-09.
- **L-651. A shell page with a pluggable backend is tested on the backend the
  repository ships, not only on a private one.** #539 ran on the 9a against an
  off-tree hostapd backend; NetworkManager, what every other phone gets, ran
  only against a fake `nmcli`. *Check:* `git grep` the hook path
  (`hotspot-backend`) on main and the open heads; if no shipped backend
  implements it, ask for a phone run of the default path and a README line on
  where a device's backend comes from. Extends L-61 and L-567. *From:* #539,
  round 46, 2026-11-09.
- **L-652. "Stopped after X" in a report about an upstream script is checked
  against that script's order at the version the phone runs.** #548's body
  and #549's known issue said `omarchy update` "stops after updating" in
  `omarchy-update-dev`, but Omarchy 4.0.6's `omarchy-update` calls
  `omarchy-update-dev` before `omarchy-update-system-pkgs`, so nothing was
  installed, and that decides what the user is told. *Check:* extract the
  pinned package
  (`~/.cache/omamobile-rootfs/pkg/omarchy-<ver>-aarch64.pkg.tar.zst`, reading
  its own `usr/bin` per L-498), then `grep -n` the failing step's
  position in the caller. Extends L-29 and L-499. *From:* #548 with #549,
  round 46, 2026-11-09.
- **L-653. Release notes started from the previous release's are grepped for
  that release's version and for every sentence that rested on its
  evidence.** #549's Installing section kept `omamobile-cheetah-2026.11.03.tar`
  and its URL, and the Updates line kept "the release was tested with a
  kernel update" from a run of the previous kernel; `tools/release tag` checks
  only the kernel tag and `uname -r`. *Check:* `grep -n '<previous version>'
  docs/release-notes/<new>.md`, `diff` the new notes against the previous
  ones, and for each unchanged claim find the dated NOTES entry for this
  release (or reword it to the date it was shown); the tag stage could refuse
  any other `YYYY.MM.DD` outside a "previous release" line. Extends L-433 and
  L-435. *From:* #549, round 46, 2026-11-09.
- **L-654. A "fixed" line in release notes is checked against the open issue
  and the notes' own known issues.** #549 said a flat battery "recovers by
  itself on most boots" while #169 was open, NOTES said the retry "waits for
  the next real flat battery", and the same notes' known issue told people to
  recover in fastboot. *Check:* for each "new" item that cites an issue, `gh
  issue view N --json state`, and grep NOTES for "not yet", "waits for" and
  "untested" next to the fix. Extends L-29 and L-435. *From:* #549, round 46,
  2026-11-09.
- **L-655. "A kernel update through the hook" is checked against which images
  the hook wrote.** On cheetah the kernel is in `boot` and the DTB and
  initramfs in `vendor_kernel_boot`; #560's record shows `boot_b` "already
  there" and only `vendor_kernel_boot_b` written, with one `linux-omamobile`
  in the release repository, so the "kernel update" was a rewrite of the same
  kernel. *Check:* for a hook or `push` claim, read the per-image "written" and
  "already there" lines and the package versions before and after; a changed
  kernel writes `boot_b`. Extends L-435. *From:* #549 with #560, round 46,
  2026-11-09.
- **L-656. A record of a hook or `push` write that names only some images is
  a reproducibility question.** With the same packages,
  `omamobile-boot-update`'s hook should find all five images "already there"
  on a fresh bundle install (RELEASES §11.4); #560's hook rewrote
  `vendor_kernel_boot_b` alone. *Check:* when a record shows a partial write
  on a fresh release install, ask for the package transaction and for which
  part of the image differs, and compare the hook's saved previous set with
  the bundle's image. Extends L-425. *From:* #560, round 46, 2026-11-09.
- **L-657. A NOTES entry that records harm from a step also updates the older
  gotcha that prescribes that step.** NOTES 11-03 says root over SSH "needs
  `OMARCHY_PATH=…`", the step that let 59 migrations run as root on 11-09
  (#560). *Check:* `grep -n` the older entries for the command the new entry
  warns about. See L-623. *From:* #560, round 46, 2026-11-09.
