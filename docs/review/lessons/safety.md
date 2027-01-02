<!-- SPDX-License-Identifier: MIT -->
# Review lessons: Safety model (AGENTS.md section 1) (part 1 of 5)

Part of [the review lessons](../LESSONS.md), which says how they are used and how they grow.

- **L-1441. A guard that reads names with `read` is tested with a padded name
  on its own, not only in a crowd of hostile names.** *Why:* #1757's `read -r
  l` strips a trailing space, so `"dtbo_b "` matched the allowlist. A mixed
  set of hostile names hid it, because a padded second `userdata` made the
  guard close everything. *Check:* one fixture per hostile name beside an
  otherwise normal disk, on base and head; look for `read -r` without `IFS=`.
  Extends L-1030 and L-1312. *From:* #1757, round 103, 2027-01-01.
- **L-1440. A change to a safety matcher is compared old against new over
  generated input, and the one thing looked for is "old said yes, new says
  no".** *Why:* for omatel#25 a few seconds of `rustc` on the two extracted
  functions answered what its test list can't. *Check:* cut both versions into
  one file as two modules, build every string of up to five tokens from the
  grammar's pieces, and print the lost cases; then judge each, since a made-up
  list entry can produce one. Extends L-896. *From:* omatel#25, round 103,
  2027-01-01.
- **L-1439. A one-time repair tool is asked what it does with a guessed
  setting.** *Why:* omatel#24 is careful with the database, and would still
  move every conversation to another country if the time zone said so.
  *Check:* for a command that changes stored data, list each input it takes
  from the environment (locale, time zone, clock) and ask for an explicit
  value before it writes. *From:* omatel#24, round 103, 2027-01-01.
- **L-1438. A path guard that resolves names is also tried with a mount on the
  path.** *Why:* `readlink -f` and `-b` say nothing about what is mounted
  there; #1776's guard refused every link and node, and passed a mounted
  image. *Check:* in `unshare -rm`, mount a tmpfs or image on the guarded
  folder and run the guard. *From:* #1776, round 103, 2027-01-01.
- **L-1437. A recovery that treats "not configured" as stuck is walked through
  a normal connection.** *Why:* USB passes through attached, powered, default
  and addressed each time. *Check:* list the healthy path's states, and ask
  what a poll does in each. *From:* #1773, round 103, 2027-01-01.
- **L-1436. A test that stands plain files in for sysfs or configfs can't show
  a write the kernel refuses.** *Why:* #1773's fake `UDC` accepted an empty
  write that the kernel answers with `-ENODEV`, and under `set -e` the
  recovery ended there. *Check:* for each write in the script, read the
  attribute's store function for its error returns, and make the fake refuse
  the same way. *From:* #1773, round 103, 2027-01-01.
- **L-1435. "A stop is no hang" needs a start time limit on the same unit.**
  *Why:* without `TimeoutStartSec` a hung start ends only when the owner
  restarts, and that stop reads as clean, so the hang marker is cleared.
  *Check:* for each `ExecStopPost=... --stopped`, read the unit's
  `TimeoutStartSec`, then run the real script through `systemd-run --user`
  with a fake `modprobe` that returns on SIGTERM, one that ignores it, and a
  short limit. *From:* #1812 to #1814, round 103, 2027-01-01.
- **L-1434. A `sleep.conf` with `SuspendState=freeze` no longer applies
  `MemorySleepMode=`.** *Why:* systemd writes `mem_sleep` only when the state
  list contains `mem`, so a phone whose kernel default is `deep` keeps `deep`
  for any hand-typed `mem` sleep. *Check:* for each phone that gets the line,
  look for `mem_sleep_default=s2idle` in the bootargs or a tmpfiles rule, and
  grep scripts for `rtcwake -m mem` and writes to `/sys/power/state`. *From:*
  #1794 and #1795, round 103, 2027-01-01.
- **L-1433. A set of short codes scoped by a numbering plan is checked against
  the emergency numbers of every country in that plan.** *Why:* #1825 and
  #1262 allowed 211, 311, 511 and 811 for all NANP countries, and some of them
  are police, fire or ambulance in Barbados, the British Virgin Islands and
  Trinidad and Tobago; an earlier review of #1262 missed it. *Check:* list the
  countries behind each MCC in the set, look up each one's emergency numbers,
  run the function for each pair, and ask what a roaming SIM does. *From:*
  #1825 with #1262, round 103, 2027-01-01.
- **L-1432. A second display that shares the owner's session is checked for
  the lock at its launcher, not only in each app.** *Why:* linux-auto 0.3.0
  moved the car shell from a private session to the user's own; Phone and
  Messages gained lock checks, while the Apps page beside them starts any app.
  *Check:* find where the display's environment is built, list everything it
  can start, and grep the shell and daemon for a lock query. Extends L-161 and
  L-1250. *From:* #1576, round 102, 2026-12-31.
- **L-1431. When two sibling apps get their own copy of a safety check, the
  copies are compared line by line.** *Why:* Phone's lock check counts a
  silent Hyprland as locked and Messages', from the same author and week,
  counts it as unlocked. *Check:* diff the decision function and its tests in
  both repositories, and ask for the stricter rule in both. Extends L-161.
  *From:* omamessages #8 with omaphone #8, round 102, 2026-12-31.
- **L-1430. A microphone mute that names "the default source" is tested across
  every change of the default source, and after the call.** *Why:* omatel#23
  muted `@DEFAULT_SOURCE@` once, then switched card profiles, and its own
  tests only checked mute with the profile standing still. *Check:* with a
  fake `pactl` that logs, mute, change the route, and require a mute after the
  last `set-card-profile`; then hang up with the card already on the call
  profile, and call SetMute with no call. Extends L-695. *From:* omatel #23,
  round 102, 2026-12-31.
- **L-1429. A daemon whose client socket was closed on review is read once
  more for every other address family it binds.** *Why:* two rounds on #1441
  checked `\0diag` and accepted "only root can reach DIAG", while the same
  daemon publishes QRTR ports that any local process can send to, because
  `AF_QIPCRTR` needs no capability for ordinary ports. *Check:* `grep -n
  'socket(\|qrtr_open\|qrtr_publish\|bind(\|open("/dev' <source>`, one table
  row each (who can reach it, is the sender checked), next to the unit's
  `RestrictAddressFamilies=`. *From:* #1441, round 102, 2026-12-31.
- **L-1428. A start marker is read on the "no answer" exit as well as on the
  hang.** *Why:* #1680's modem script kept the marker over a hang and removed
  it on its own timeout, and its test asserted the removal, so the suite was
  green against the project's rule. *Check:* list every exit between the
  marker's write and its removal, and compare each with "a clean stop clears
  it; a hang, a timeout or a logged hardware error keeps it". *From:* #1680,
  round 102, 2026-12-31.
- **L-1427. Before asking for proof of a way back, check whether giving that
  proof is itself a write the rules don't allow yet.** *Why:* the natural
  request on a single-slot entry ("restore stock `boot` once and tell us")
  asks the contributor to flash before the entry exists. *Check:* for each
  piece of evidence a draft asks for, name the partition it writes; if there
  is one, make it the first step under the entry and have the row say "not yet
  confirmed". Extends L-284. *From:* #1731, round 102, 2026-12-31.
- **L-1426. A new single-slot RAM-only descriptor is compared with its
  siblings for `INITRAMFS_USB_RECOVERY`.** *Why:* without `=no`, the shared
  initramfs crashes after 45 s with no USB host and the phone restarts the
  same image for ever; four sibling descriptors set it, this one described the
  loop in its notes instead. *Check:* `git grep -L INITRAMFS_USB_RECOVERY --
  'device/*/device.conf'` against the descriptors with `BOOT_METHOD=ram-only`
  and one slot. *From:* #1730, round 102, 2026-12-31.
- **L-1425. "RAM-only" is checked for what the RAM boot needs first.** *Why:*
  joyeuse's image writes nothing, but the bootloader only starts it after
  `fastboot erase dtbo`, and the builder's closing text said "nothing
  persists". *Check:* follow the runbook from a stock phone to the prompt,
  list each `fastboot` verb other than `boot`, `getvar` and `reboot`, and
  compare the builder's printed steps with it. Extends L-1237 and L-1285.
  *From:* #1590, round 102, 2026-12-31.
- **L-1424. A safety rule's exact numbers are grepped in both AGENTS.md and
  CONTRIBUTING.md before one is changed.** *Why:* #1690 changed the sector
  list in one of them. *Check:* `git grep -n '<the numbers>' -- AGENTS.md
  CONTRIBUTING.md docs`. *From:* #1690, round 102, 2026-12-31.
- **L-1423. A slot check fed by a chain-loader's packed value is no evidence
  of the booted slot.** *Why:* the Saga's stage 1 reports `_b` from slot A and
  from a RAM boot. *Check:* follow `androidboot.slot_suffix` back to who sets
  it. *From:* #1690, round 102, 2026-12-31.
- **L-1422. Before a `SLOT_B_MARK` entry or a descriptor's `UFS_RW_LUNS` is
  judged, find the tool that writes or installs slot B on that phone.** *Why:*
  #1690 asked to mark an install that `flash`, `push` and `install-phone` all
  refuse, and #1667 opened a firmware LUN that no tool in the tree could
  write. *Check:* `grep -n 'refuses BOOT_METHOD' bin/omamobile` and the
  accepted methods in `tools/install-phone`, compared with the sibling
  descriptors. Extends L-601. *From:* #1690 and #1667, round 102, 2026-12-31.
- **L-1421. An owner's "off" file is a condition on the unit that does the
  work, not only on the one it requires.** *Why:* systemd counts a unit
  skipped by `Condition*=` as started, so `Requires=` still passes; #1689's
  `sensors.disable` left the sensor daemon running. *Check:* for each
  `ConditionPathExists=!`, list the units that require that one and whatever
  else starts them (udev's `SYSTEMD_WANTS`). *From:* #1689, round 102,
  2026-12-31.
- **L-1420. A LUN named in a descriptor by its kernel name is tested with the
  disks out of order.** *Why:* `UFS_RW_LUNS="sde"` opened another LUN's
  `boot_b` on main and on #1757. *Check:* give the named disk another LUN's
  address in the fake and see which partition opens. *From:* #1369, round 102,
  2026-12-31.
- **L-1419. A guard that finds its disk by partition name is run with the main
  LUN missing, and with a USB disk that carries the same names.** *Why:* #1757
  passes its own tests, but with LUN 0 missing it falls back to boot partition
  names and opens `boot_b` on LUN 4, which main keeps closed. *Check:* on one
  fake sysfs, run main and the head with the main LUN absent, late, and behind
  a foreign disk with the same names; anything open on the head and closed on
  main is a finding. Extends L-1312 and L-1030. *From:* #1757 beside #1369,
  round 102, 2026-12-31.
- **L-1418. A deliberate `systemctl restart` of a supervised unit is counted
  against its start limit.** *Why:* six theme changes in ten seconds left a 7
  Pro without a keyboard (#1291); a manual restart uses the same 5 in 10 s as
  a crash loop. *Check:* for each unit with `Restart=`, grep for callers that
  restart it on a user action, run that action six times in ten seconds, and
  expect `reset-failed` before the restart. *From:* #1291, round 101,
  2026-12-30.
- **L-1417. A unit whose start gets faster is checked for what is ordered
  after the target it used to hold.** *Why:* #1744 frees `multi-user.target`
  12 s earlier, and `omamobile-boot-success` (`After=multi-user.target`) then
  marks the slot before the hardware step that used to come first. *Check:*
  `git grep -n 'After=.*multi-user.target\|After=.*graphical.target' --
  packages`, and for each hit name what it writes and which boot step now runs
  after it instead of before. *From:* #1744, round 101, 2026-12-30.
- **L-1416. A daemon that keeps one state in two files is killed between the
  two writes.** *Why:* #1699 saved the user's brightness in `/var/lib` before
  the backlight write and its `/run` state at the end of the cycle; after a
  kill in between, the restarted guard trusted the older file and deleted the
  good one. *Check:* list the state files and the hardware write in order,
  insert `kill -9 $$` after each with `sed` on a scratch copy, restart, and
  compare the end state with an undisturbed run. Extends L-727 and L-1168.
  *From:* #1699, round 101, 2026-12-30.
- **L-1415. A "starts at boot" link in a device package is checked against
  that device's `DTB_OVERLAYS`.** *Why:* #1737 enables the modem stack on a
  phone whose descriptor leaves the modem's node off; the start then refuses
  after loading the drivers, which keeps the sleep block for the whole boot.
  *Check:* name the node the unit needs, read its `status` in the published
  DTS, and look for the overlay in `device/<x>/device.conf`; then follow the
  unit's refusal path for what it leaves behind. Extends L-442 and L-1204.
  *From:* #1737, round 101, 2026-12-30.
- **L-1414. A default-on network wake is reviewed for who else can trigger
  it.** *Why:* a WoWLAN pattern on a source port, or a magic packet, lets
  other hosts wake a locked phone. *Check:* for each trigger, name who can
  send it and what one wake costs (sleepd's grace), and put the default to the
  maintainer. *From:* #1741, round 101, 2026-12-30.
- **L-1375. Unchanged checksums of the NV partitions say nothing about what a
  modem command made the modem store.** *Why:* Linux never writes those
  partitions; the modem works on RAM copies, so the checksums stay equal
  whatever it writes. *Check:* for a claim that a request "leaves the NV
  alone", ask for `omamobile-modem nv-overlay diff` before and after, with the
  overlay on. *From:* #1207, round 98, 2026-12-24.
- **L-1374. A single-slot port's "backup from a temporary recovery" is itself
  the first flash.** *Why:* without fastboot there is no RAM boot, so the
  recovery is written before the backup that must come first. *Check:* in the
  plan, name the command that starts the backup environment and the partition
  it writes, and compare it with CONTRIBUTING 3.1's order. *From:* #1563, round
  98, 2026-12-24.
- **L-1373. A versioned dependency on a number another open pull request also
  claims is a safety finding, not only a numbering one.** *Why:* #1145's
  `omamobile-usb` needs the lock that sets the hint through
  `'omamobile-omarchy>=0.1.67'`; #1572 claims the same number without that
  patch, the two merge without a conflict, and the dependency would then let
  USB data through on a locked phone. *Check:* for each `>=X` a pull request
  adds for a feature it ships itself, look for X on the other open heads, and
  list every line that must move with the number. Extends L-426 and L-477.
  *From:* #1145 with #1572, round 98, 2026-12-24.
- **L-1365. A reply that says "no new hardware trial" is checked against the
  trial records in the commits pushed after it.** *Why:* slot tries are
  counted, and a stated pause can be overtaken by a later push. *Check:*
  compare the reply's time with the commit times, then grep the added lines for
  new "Attended" headings. *From:* #1002, round 97, 2026-12-23.
- **L-1364. An owner's "this kernel has fix X" file names the kernel release.**
  *Why:* #1537's empty marker would have passed every later kernel, fixed or
  not, and the guarded step hangs the phone. *Check:* for a marker about the
  kernel, ask what it says after `omarchy update`, and test it with another
  release. Extends L-1129 and L-1226. *From:* #1537, round 97, 2026-12-23.
- **L-1346. A package rename that moves a phone's own state is reviewed as a
  migration: what is consent, what is in use, and when it moves.** *Why:* the
  proposed rename of `omamobile-device-hotdog` moves an RPMB opt-in file, the
  owner's vendor files and enrolled fingers; an install script would do it
  under a running service that may not restart in the same boot. *Check:* list
  every path outside the package that carries the old name (`git grep -n
  '/etc/omamobile/\|/var/lib/' <package>`), mark each as consent, state or
  cache, and ask for "rename only if present", a move before the service
  starts, and an answer for both folders existing. Extends L-442. *From:* #1316
  with #931, round 96, 2026-12-23.
- **L-1345. A patch that publishes a component's state at start is read against
  that component's crash recovery.** #1145's lock patch sent "unlocked" to
  logind whenever the shell started, while the compositor could still hold the
  previous shell's lock and the recovery check ran in the background; four
  rounds missed it. *Why:* a freshly started process has empty state, and empty
  reads as "unlocked". *Check:* for each state a patch sends at start
  (`Component.onCompleted`, a unit's start), grep the same file for `stranded`,
  `recover` and `restore`, and ask what the reader sees between the start and
  the recovery's answer; the signal should wait for that answer or keep its
  last value. Extends L-1250. *From:* #1145, round 96, 2026-12-23.
- **L-1344. modprobe runs the first matching `install` line, so a check that
  accepts any `/bin/false` line can pass on a config that loads the module.**
  *Check:* put a loading line in `a.conf` and `/bin/false` in `b.conf`, and
  compare the tool's answer with `modprobe -n -v -b -C <dir>`. *From:* #1554,
  round 96, 2026-12-23.
- **L-1343. A check that guards the next boot reads only configuration that
  survives the reset.** *Why:* #1554 moved a check from files to `modprobe -c`,
  as we had asked (L-1260, since corrected), and so began to accept a blacklist
  in `/run/modprobe.d`, which the reset it protects against deletes. *Check:*
  for a "blocked at the next boot" check, list the tool's search path
  (`strings` on the library, the man page) and its other inputs
  (`/proc/cmdline`), put the setting only in each volatile one, and expect a
  refusal; for modprobe pass `-C` with the persistent folders. Extends L-1260.
  *From:* #1554, round 96, 2026-12-23.
- **L-1312. A change to the shared storage guard is run against every device
  descriptor's own `UFS_RW` and LUN layout, not only the new phone's.** Two
  phones list `boot_b` in `UFS_RW` although it is on a LUN the guard never
  opens. Main ignores that; a guard that waits for every listed name closes
  everything. *Check:* build a fake `/sys/class/block` per descriptor, run
  main's and the head's guard, and compare which partitions stay writable.
  *From:* #1536, round 95, 2026-12-22.
- **L-1311. An "interrupts count" check in a runbook is placed after the step
  that enables the interrupt.** *Why:* `qcom-qbt.c` requests its lines with
  `IRQF_NO_AUTOEN` and enables them on an ioctl, so a check before the service
  starts can only read zero. *Check:* `grep -n 'NO_AUTOEN\|enable_irq'` in the
  driver and name the caller. *From:* #1535 with kernel #456, round 95,
  2026-12-22.
- **L-1310. A runbook copied from a sibling phone is walked through the
  runner's branch for this phone, naming who creates each file an irreversible
  step reads.** *Why:* #1535's first-start steps reused the 9a's `install
  persist-ss/0 tdp.img`, but there the file came from an earlier hand-made
  copy, and the runner's own copy is made only on phones without mapped stores;
  the runner checked only that the result exists. *Check:* for each file a
  runbook step reads, `grep -n '<name>'` the runner for the line that writes it
  and read the condition around that line (`MAP_STORES`, the device `case`);
  then read what the guard checks beyond existence. *From:* #1535, round 95,
  2026-12-22.
- **L-1287. A single-slot entry whose `boot` holds a second-stage bootloader
  names which fastboot writes it.** *Why:* #1524's row says "written whole from
  its start", while its description updates through lk2nd's fastboot, whose
  `boot` is a virtual partition starting 512 KiB in. The combined image would
  land after lk2nd. The accepted jeter row (#1503) has the same gap. *Check:*
  for any port with lk2nd or another chainloader in `boot`, read how that
  loader names and offsets the partition (`lk2nd/device/2nd/partition.c`), then
  compare every `flash boot` in the entry and the plan with the fastboot it is
  typed into. Extends L-856 and L-1092. *From:* #1524, round 94, 2026-12-21.
- **L-1286. A feature's default is read against its own runbook's limits.**
  #1516 put `wireless-charging` in the default overlays while its W5 said "no
  longer sleep until FOD is in", a limit no owner would know. *Check:* for each
  overlay, unit or package a PR turns on by default, grep its plan for `until`,
  `no longer than`, `attended` and `not run`, and ask whether an owner's
  ordinary use crosses the limit. Extends L-1060 and L-861. *From:* #1516 with
  kernel #442, round 94, 2026-12-21.
- **L-1285. When a decision forbids a step that a runbook already contains, the
  runbook step is re-read, not only the rule's own paragraph.** #1316 added
  "nothing flashes boot_a" to its status section while H4 still instructed that
  flash. *Check:* grep the plan for the forbidden command after the rule is
  added, and ask that each hit be marked as history. *From:* #1316, round 94,
  2026-12-21.
- **L-1284. "Opt-in" in a fingerprint pull request is checked against the
  package's wants link and the runner's consent list.** *Why:* #1535 said
  opt-in while the package enables the unit. *Check:* `grep -n 'wants/'
  packages/omamobile-fingerprint/install`, the unit's `Condition` lines, and
  `AUTO_START` in the runner. *From:* #1535, round 94, 2026-12-21.
- **L-1283. A `-` added to an `ExecStartPre=` in a shared unit is read for what
  the failure used to prevent.** *Why:* #1535 made `modprobe goodix_fp`
  optional for one phone, and on every phone that line had also been the stop
  before storageproxyd's RPMB writes. *Check:* `git diff <base>...<head> --
  '*.service' | grep '^+Exec.*=-'`, then follow the start path to the first
  irreversible step with that command failing. *From:* #1535, round 94,
  2026-12-21.
- **L-1248. A GPT writer's "one copy stays valid" property is checked against
  the target's own headers, because a disk can point both headers at one entry
  array.** On a second Pixel 3a both headers point their entries at LBA 2, so
  `SLOT_B_MARK`'s primary and backup entry sectors are the same, every mark
  passes through a moment with no valid table, and the tool's "copies equal"
  check passes trivially. *Check:* for a new or reported `SLOT_B_MARK`,
  compare `P_ENT` with `B_ENT` and ask for each header's `PartitionEntryLBA`
  (bytes 72-79) as read; equal values mean the write order changes (one
  header, the entries, the other header), or the §3.1 entry names the window
  and the owner accepts the EDL case explicitly. Extends L-727 and L-698.
  *From:* #1070, round 73, 2026-11-29.
- **L-1247. A third party's bring-up report on a device PR is read for
  protected writes before its results, and a fix it proposes is checked for
  the phone family it was written for.** A report on #1070 recorded a GPT slot
  mark made by hand with a locally changed `tools/mark-slot-b`, on a phone
  with no CONTRIBUTING §3.1 entry, planned to repeat it after every kernel
  flash, and proposed extending `omamobile-boot-success` (a Tensor `devinfo`
  writer) to eMMC; the PR's author endorsed the last. *Check:* `grep -n -i
  'mark\|slot_successful\|fastboot .*flash\|devinfo\|boot-success\|by hand'
  <the comment>`; for each hit name the rule (AGENTS.md §1's GPT line,
  CONTRIBUTING §3.1), and for a proposed tool change, `git grep -l '<tool>'
  origin/main -- 'packages/omamobile-device-*'` for which devices ship it.
  Extends L-359, L-1193 and L-486. *From:* #1070, round 72, 2026-11-29.
- **L-1246. A fixture that hands PID 1 to stock Android init is read for every
  init script that init can parse, not only the services its own rc starts,
  and the record is asked for the boot's evidence of what started.** #1002's
  RAM boot replaces `init.rc`, and its packer refuses any other `.rc` under
  the auto-import directories, which is what keeps storageproxyd (an RPMB
  writer) out; the record's sections said what the design keeps out, not what
  the log showed. *Check:* `grep -n 'service \|import\|AUTO_IMPORT\|glob('
  <the packer and rc>` for every place another script could be read, then ask
  for one ramoops or last-kmsg line per trial that lists the started services.
  Extends L-1012, L-1185 and L-158. *From:* #1002, round 72, 2026-11-29.
- **L-1245. A hang marker around a start that the kernel also makes on its own
  is read for which boots it guards.** #1138's marker sits around the firmware
  script's `echo start` for the remote processors, but the script returns at
  "already installed" before it reads the marker, and from the second boot on
  `qcom_q6v5_pas` boots the DSPs itself at module load, so a hang on any later
  boot leaves a marker that nothing reads. *Check:* for a marker in a boot
  unit, list every path to the guarded action (the script's own start, the
  driver's probe or auto-boot, udev) and find the `[[ -e $marker ]]` line on
  each; for a remoteproc, read the driver's `auto_boot` and whether the module
  is blacklisted. Extends L-1108 and L-170. *From:* #1138, round 72,
  2026-11-29.
- **L-1244. A superblock-only difference in a protected partition's compare is
  dated with the phone's own journal, in the clock the superblock was written
  with, before anyone guesses which boot made it.** #931's `persist` showed
  one more mount and new mount and write times since its reference set, and
  the record called it "most likely one of our boots" from the 1970 date: a
  raw RTC clock, which a stock Qualcomm boot also starts with. *Check:*
  `debugfs -c -R stats <node>` for the last mount time, `journalctl
  --list-boots` for the boot that covers it, then `journalctl -b <id> -k -g
  'EXT4-fs'`; no covering boot means a boot that didn't write this root's
  journal (stock, a RAM boot, the initramfs). Report it to the maintainer as a
  CONTRIBUTING §3.1 event, and keep the old reference until the cause is
  named. Extends L-168 and L-1043. *From:* #931, round 72, 2026-11-29.
- **L-1243. A stock-restore runbook's recovery step is read against what that
  screen offers and what stock may do before any screen, with the reference
  phone's and the 9a's records beside it.** #1070's A5 told the owner to pick
  "Reboot to bootloader" on "Cannot load Android system", a prompt that offers
  only "Try again" and "Factory data reset" on the 7 Pro (AGENTS.md, boot
  chain), and called the step low risk with the Arch root on `userdata`, while
  the 9a's stock overwrote `userdata` with no prompt at all. *Check:* for each
  "stock is expected to stop in recovery" in a runbook, `grep -n -i
  'recovery\|Try again\|Factory data reset\|overwrote userdata' AGENTS.md
  device/*/NOTES.md`, name the button path the records show works (Volume Down
  + Power), and ask that the step's Risk name `userdata` when stock reaches
  it. Extends L-260, L-158 and L-205. *From:* #1070, round 71, 2026-11-28.
- **L-1242. A file-sharing daemon is read for whether it follows symlinks, and
  its unit for what else in the home it can open.** #1145's umtprd lists with
  `stat64`, so a link in a shared folder reaches `~/.ssh`, while the package's
  text promised "never the home". *Check:* `grep -n
  'lstat\|stat(\|stat64\|O_NOFOLLOW\|realpath' <daemon source>` in the pinned
  tarball, and the unit's `ProtectHome=` and `BindPaths=`; ask for the shared
  folders to be bound into an otherwise empty home. Extends L-1186 and L-571.
  *From:* #1145, round 71, 2026-11-28.
- **L-1241. A sensor daemon that gains an actuator in a later commit of the
  same PR is re-read as an actuator, its default included.** #931's
  `omamobile-hotdog-sar` arrived as "nothing is sent to the modem", and two
  commits later it sent the modem a SAR state and Wi-Fi a power limit from a
  unit started at boot. *Check:* for a new daemon in a device PR, `git log -p
  <first reviewed head>..<head> -- <the daemon>` for added `sendto`,
  `subprocess.run`, `iw `, `qmicli` and QMI service ids; list each with its
  default and the unit's wants link, and put any radio change that is on by
  default to the maintainer (L-137, L-1125). *From:* #931, round 71,
  2026-11-28.
- **L-1200. A "microphone off" switch built on device-node permissions is
  checked against the root daemons that open the same PCM.** #1066 locks every
  capture PCM away from the session, while the 7 Pro's phone service, running
  as root, opens the AoC capture PCM itself for every call, so a call with the
  switch "off" still carries the microphone. *Check:* `git grep -n
  'snd_pcm_open\|hw:{\|arecord\|CapturePCM' origin/main -- packages` outside
  the session's own audio, and for each hit read the unit's `User=`; a root
  holder is either made to honour the switch or named in the switch's text.
  Extends L-1128 and L-608. *From:* #1066, round 69, 2026-11-26.
- **L-1199. A privacy fix that keeps the old source as a fallback is read for
  when the fallback runs and what it gives with no input.** #1073's Bluetooth
  address used `systemd-id128` as asked, but fell back to `sha256` of the
  serial, and of the empty string when there is none, which gives every such
  device one address. *Check:* for each `|| fallback` around an identifier,
  run the fallback with its input absent and print the result. Extends L-563.
  *From:* #1073, round 69.
