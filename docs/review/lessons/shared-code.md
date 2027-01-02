<!-- SPDX-License-Identifier: MIT -->
# Review lessons: Shared code and the reference device (part 1 of 4)

Part of [the review lessons](../LESSONS.md), which says how they are used and how they grow.

- **L-1470. A change that frees data early is checked for the fallback that
  used to read it.** *Why:* omacam#20 drops the processed pictures as they
  arrive, and the path that merged them when a raw frame couldn't be unpacked
  now ends in an error. *Check:* for each buffer a pull request frees, grep
  its readers on main, error paths included, and ask whether the condition for
  the fallback can still be met after the free. Extends L-1313. *From:*
  omacam#20, round 103, 2027-01-01.
- **L-1469. A WirePlumber hook described as "at startup" is checked for what
  sends its event.** *Why:* `select-profile` is also sent when the card's
  profiles change, so #1774's hook would act in the middle of a call. *Check:*
  grep WirePlumber's scripts for who pushes the event, and run the hook's
  function with the state of a live call. *From:* #1774, round 103,
  2027-01-01.
- **L-1468. "The same path as omamobile-sleepd" is checked against the list of
  refusals in that script's header.** *Why:* #1772 reused only `systemctl
  suspend` and left out the SSH, media and toggle checks. *Check:* compare the
  new caller with the "Never while" list, line by line. *From:* #1772, round
  103, 2027-01-01.
- **L-1467. A change gated on a scale factor is turned into the list of phones
  and apps that reach it.** *Why:* #1797 reads as "every phone's preview", but
  omacam's previews equal the binned modes on the 7 Pro and 9a and never reach
  it, while a 1280x720 video call on the 7 Pro does (0.637 against a limit of
  0.667). A test through the camera app alone would have shown nothing.
  *Check:* divide each lens table's `preview` and the common app sizes
  (1280x720, 640x480) by the sensor mode libcamera picks, and write the phone
  test for the sizes on the new side of the limit, with one on the old side as
  a control. Extends L-491. *From:* #1797, round 103, 2027-01-01.
- **L-1466. A better error message is followed to what the client receives.**
  *Why:* #1825's new texts are `ValueError`s, which `serve_one()` replaces
  with a generic line. *Check:* find the handler that turns the exception into
  a reply and send one bad request through it. *From:* #1825, round 103,
  2027-01-01.
- **L-1465. When the compositor starts sending a state, look for our own code
  that changes that state for every window at once.** *Why:* #1770 keeps
  captured windows awake, which is right, and our app switcher captures all of
  them, so every background app is told to resume whenever the switcher opens;
  omacam opens its cameras on that signal. *Check:* for a new window state,
  grep the shell for `ScreencopyView`, `live: true` and capture calls, then
  the apps for the handler (`connect_suspended_notify`, `is_suspended`), and
  walk through opening the switcher. Extends L-1320. *From:* #1770, round 103,
  2027-01-01.
- **L-1464. A watcher that moves to another clock is checked on a phone whose
  monotonic clock runs through s2idle and on one where it stops.** *Why:* the
  two families count a sleep differently. *Check:* name the clock behind the
  file (`fs/proc/uptime.c`), say what each family adds at resume, and replay a
  backward step on main. *From:* #1821, round 103, 2027-01-01.
- **L-1463. When a state moves from a stream to single messages, ask what
  happens when the last one is lost.** *Why:* #1818 marks a line as sent
  before the call and never reads the result, so a lost hang-up leaves a
  running chip. *Check:* find the exit code's reader, and walk the clearing
  message failing. *From:* #1818, round 103, 2027-01-01.
- **L-1462. A PR that starts setting a system-wide state is searched for a
  second writer in the open PRs and for everything that reads it.** *Why:*
  #1782 and #1145 both set `LockedHint`, and omatel's agent hides message text
  by it. *Check:* `gh pr list --state open --search "<name>"`, then grep the
  packages and app repositories for readers. *From:* #1782 with #1145, round
  103, 2027-01-01.
- **L-1461. A match tightened from "contains" to "the whole string" is run
  over names with the separator inside them.** *Why:* #1777's new pattern
  split a window class at dashes, and `brave-origin` has one, so web apps in
  that browser would no longer be found. Its test used only `chrome`,
  `chromium` and `brave`. *Check:* list every name the sibling lists know
  (here `omamobile-longpress-menu`'s browser classes), run each through main's
  and the head's matcher, and compare. *From:* #1777 with #1767, round 103,
  2027-01-01.
- **L-1460. After a behavior fix merges, an open pull request that adds a
  second view of the same state is read for that state, even where git merges
  cleanly.** *Why:* omaphone #14 added a "not hung up" warning to the call
  page; #8's car window shows the same call and would have kept showing it as
  normal, with no conflict in either file. *Check:* list the state the fix
  added (`git show <fix>`: new fields and what draws them), then grep the pull
  request for every other place that draws the same object. Extends L-431 and
  L-773. *From:* omaphone #8 with #14, round 102, 2026-12-31.
- **L-1459. A call or message backend that lands before its consumer is
  checked for what it takes away when it is switched on alone.** *Why:* imsd
  registers and receives incoming calls; the packaged agent only watches
  ModemManager, so nothing would ring. *Check:* for a new daemon that
  registers with a network, name the packaged version of the program that
  answers for it, `git grep` that version for the daemon's bus name, and put
  the minimum version beside the switch. *From:* #1529, round 102, 2026-12-31.
- **L-1458. When a device's section 3.1 entry lands, its waiting PRs are
  grepped for text that still waits for it.** *Why:* #1422's notes, descriptor
  and matrix row said "pending a section 3.1 entry" after #1754 had merged,
  and gave the way home without the entry's `-s <serial>`. *Check:* `git grep
  -n '3\.1\|pending\|until' <head> -- device/<x> docs/DEVICES.md`, then `grep
  -n 'fastboot' device/<x>/*.md | grep -v -- '-s <serial>'`, each hit against
  the entry. *From:* #1422, round 102, 2026-12-31.
- **L-1457. Every `ExecStart=` in a new device package is looked up in the
  package's own staged files, and every udev rule goes through `udevadm
  verify`.** *Why:* #1708's package test was green while two units named
  programs the PKGBUILD puts elsewhere and one rule had a key udev ignores.
  *Check:* grep `ExecStart=` in the units and compare with the PKGBUILD's
  `install` targets; `udevadm verify --resolve-names=never <rules>`. *From:*
  #1708, round 102, 2026-12-31.
- **L-1456. A conflict between two devices' exclusions in one condition is
  resolved by the union, and the other device's tests are run.** *Why:* main
  had added `rango` and #1070 `sargo` to the same `if [[ $DEVICE != ... ]]`;
  taking the branch's side parsed and passed sargo's cases, and failed four of
  rango's. *Check:* for a conflict in a shared tool's device list, compare the
  set of names on both sides with the result, and run the whole suite to its
  end, not under a short timeout. *From:* #1070, round 102, 2026-12-31.
- **L-1455. A build-time check that names a module is re-read when the driver
  it protects changes its supplies.** *Why:* #714's root image check requires
  the labibb regulator module, while kernel #218 moved the panel to fixed
  regulators and no config of ours builds labibb. *Check:* for each module
  name a tool greps for, find its Kconfig symbol in the defconfig and our
  fragments, and its consumer in the board's device tree. *From:* #714 with
  kernel #218, round 102, 2026-12-31.
- **L-1454. An early return added to a shared function is checked again for
  new callers at every rebase.** *Why:* #1176 returned early from `wake()`,
  which had one caller when it was approved; #1682 added a second, and keeping
  both sides of the conflict would have switched that feature off with every
  existing test green. *Check:* `git grep -n '<function>(' origin/main --
  <file>` against the callers at the old merge base, then run each caller with
  the switch on. *From:* #1176 with #1682, round 102, 2026-12-31.
- **L-1453. A shared `.pragma library` singleton is checked for how many
  copies the phone loads.** *Why:* #1280 passed every offline test while the
  bar, loaded through another path, had its own copy of WakeLink.js and never
  refreshed. *Check:* for a JS library meant to be one instance, list every
  import path that reaches it (plugin link, package path, qs. import) and ask
  for a test that loads two copies. *From:* #1280, round 101, 2026-12-30.
- **L-1452. Two pull requests that set the same single-valued QML property
  merge clean in git and break the file.** *Why:* #1550 and #1686 both set
  `mask` on one window; the shell's tests pass on the merge because CI has no
  Quickshell. *Check:* for two open PRs that touch one QML file, merge them
  and run `tests/qml-parse` (#1687) or `qmllint` on the result, or count the
  property inside its object. *From:* #1550 with #1686, round 101, 2026-12-30.
- **L-1451. A handler added to a pager or list is tested with the press on a
  child that takes it, not only on empty space.** *Why:* a PointHandler
  declared in a ListView lives on its content item, under the delegates, and a
  MouseArea that accepts the press hides it completely; #1711's flicks from
  icons lost their speed while all its tests passed. *Check:* in the test
  view, start each gesture on a tile, on a scrolling widget, on a
  `preventStealing` area and on empty space, and compare with main. *From:*
  #1711, round 101, 2026-12-30.
- **L-1450. When a delegate starts to survive a change that used to rebuild
  it, list the state the rebuild was resetting.** *Why:* a drag offset or a
  "resizing" flag left on a kept cell would only show after the second move.
  *Check:* list each writable property of the delegate and find where it is
  reset before the model changes. *From:* #1710, round 101, 2026-12-30.
- **L-1449. A pull request that renames an id used by a test template is
  checked against main's newer lines in that template, not only the conflicts
  git shows.** *Why:* main's `test_connectingIsReadAgain` used `drag.pressed`,
  merged cleanly into #1686's version without `drag`, and failed only when
  run. *Check:* `git grep -n '<old id>'` on the merged tree, then run the
  test. *From:* #1686, round 101, 2026-12-30.
- **L-1448. A shell change that swaps `qs ipc` for an in-process call is run
  against the pinned package's own `IpcRegistry.qml`, offscreen.** *Why:*
  #1749's stub always returns what the test sets, while the real registry also
  refuses a wrong argument count or an undeclared function, and that decides
  whether the fallback runs. *Check:* extract `Commons/IpcRegistry.qml` and
  `ShellIpc.qml` from the pinned Omarchy package into a scratch folder, add a
  small `shell.qml` with a stand-in handler, run it with
  `QT_QPA_PLATFORM=offscreen qs -p`, and print the result for the PR's
  arguments, an unknown target and a wrong count. Extends L-1401. *From:*
  #1749, round 101, 2026-12-30.
- **L-1447. A yes/no reply that a client reads as "refused, nothing changed"
  is checked in every server that offers it.** *Why:* omatel #20 tells
  "refused" from "unknown", while omamobile #1338's bridge folds a timeout
  into `false`, so the two would disagree about a live microphone. *Check:*
  list the failure cases of the server's method and which of the client's
  branches each one lands in. Extends L-1134. *From:* omatel #20 with #1338,
  round 101, 2026-12-30.
- **L-1446. `systemctl is-enabled` is no test for "this unit is started at
  boot".** *Why:* #1743 used it to decide whether to start the data unit, and
  on the 7 Pro a target's `Wants=` starts that unit, so the answer is
  "disabled". *Check:* for each `is-enabled` a PR adds, `git grep -n
  'Wants=.*<unit>\|wants/<unit>' -- packages`, then `systemctl --root=<staged
  root> is-enabled <unit>`. Extends L-1076. *From:* #1743, round 101,
  2026-12-30.
- **L-1445. A warning added to a docs page is laid against what the tools
  print for the same phone.** *Why:* #1696 tells Fold owners never to make
  slot A active, while `install-phone`, `install-guided` and the bundle's
  README text still tell them to. *Check:* `git grep -n '<the forbidden
  command>' <head> -- tools docs` and list each hit that the warned phone can
  reach. Extends L-1285. *From:* #1696, round 101, 2026-12-30.
- **L-1444. A PR that changes two packages is checked for two version files.**
  *Why:* #1682 bumped sensors and named a shell version in its title, while
  the shell's file kept main's number, so the shell half would have reached no
  phone. *Check:* for each `packages/<p>/` in `git diff --stat`, compare
  `<p>/version` at main and head. Extends L-1371. *From:* #1682, round 101,
  2026-12-30.
- **L-1443. A bridge that calls a proprietary library directly says where the
  library's function signatures and result codes come from.** *Why:* #1716's
  plan names the GPL source of the ioctls and is silent about `anc.hal.so`,
  the one part with no public source named. *Check:* for each `dlsym` or
  vendor prototype in a bridge, find the line in the code or plan that names
  its source. Extends L-1412. *From:* #1716, round 101, 2026-12-30.
- **L-1442. A pattern on interrupt names is checked against the names the
  drivers register, on every phone the shared code runs on.** *Why:*
  `host_wake` reads like Wi-Fi, and is Bluetooth's in `hci_bcm.c`. *Check:*
  `git grep -n '"<name>"' github/omamobile -- drivers` for each alternative in
  the pattern, then a test case with that name. *From:* #1742, round 101,
  2026-12-30.
- **L-1386. "Started by hand" in a device README names the unit, not the script
  behind it, when another unit has `Requisite=` or `Requires=` on it.** *Why:*
  run as a script, the service stays inactive and the dependent unit refuses.
  *Check:* grep the README for the script's name and the package's drop-ins for
  `Requisite=`. *From:* #1548, round 98, 2026-12-24.
- **L-1385. A change to a shared policy script is compared by running main's
  copy and the head's over a table of the other phones' states.** *Why:* the
  PR's own tests change along with the script, so they can't show that the
  other phones are unaffected; 36 cases for three phones took seconds on #1548.
  *Check:* extract both versions with `git show`, set every input through the
  script's own variables, and compare the output and exit code for each phone's
  compatible string. Extends L-1030. *From:* #1548, round 98, 2026-12-24.
- **L-1384. A second window that can be closed from outside is walked with a
  call up and the first window closed.** *Why:* omaphone #8's close action
  could end the app during a call. *Check:* for each `remove_window` or `quit`,
  list the windows left and whether a call is live, and ask for a test of that
  state. *From:* omaphone #8, round 98, 2026-12-24.
- **L-1383. An app that keeps a radio or a poll running "while it is in front"
  is run against the service that stops the same thing on purpose.** *Why:*
  omanfc restarted NFC polling after each stop by the screen-off rule, and then
  took the loop for its own; its tests had only the app talking to neard.
  *Check:* with the PR's stand-in, turn the shared state off from a second
  connection while the app is active, and read the call log and the state after
  the app leaves. Extends L-235. *From:* #1569, round 98, 2026-12-24.
- **L-1382. An asynchronous "record, then send" is walked with the target
  changed between the start and the end.** *Why:* omamessages #8 sent the
  dictation to whichever thread was open at the end. *Check:* for each
  start/finish pair, list what `finish` reads from the current selection
  instead of from the start, and every tap that can change it in between.
  Extends L-537. *From:* omamessages #8, round 98, 2026-12-24.
- **L-1381. A recursive parser of received files needs a depth limit.**
  *Check:* build a file of 100,000 nested containers and run it through a
  release build on a 2 MB thread. *From:* omatel #3, round 98, 2026-12-24.
- **L-1380. A "metadata is removed" claim is tested with a format the code
  doesn't name.** The cleaner returned unknown formats unchanged, so a WebM
  left with its location while the docs said videos go without. *Check:* write
  a location into every container the picker offers (`ffmpeg -metadata
  location=...`), send each through the mock and grep the sent bytes; the
  default branch must refuse, not pass. *From:* omatel #3, round 98,
  2026-12-24.
- **L-1379. A pixel limit doesn't bound a PNG's memory.** A compressed color
  profile (`iCCP`) is inflated whole by the decoder: 388 KB of 10x10 pixels
  took 817 MB. *Check:* for any code that decodes received pictures, run a PNG
  with a 400 MB profile of zeros through it under `ulimit -v` and read VmHWM,
  besides the huge-dimension case. *From:* omamessages #3, round 98,
  2026-12-24.
- **L-1378. Code that deletes a user's file because a counter is zero is
  checked for data that skips the counter.** *Why:* omacam #12 counts only
  buffers with a timestamp; had a muxer written the others, a video with a
  picture would have been deleted. *Check:* list what the counter ignores (no
  timestamp, buffer lists, a probe on another pad), feed each to the real
  muxer, and see whether the file gets it. *From:* omacam #12, round 98,
  2026-12-24.
- **L-1377. A change to a shared crate's key function is checked with one
  consumer updated and the others not.** *Why:* omatel #9 is right on its own,
  but with only the agent updated, contacts saved without a country code stop
  matching their threads in the apps. *Check:* list the repositories that pin
  the crate (`git grep 'tag = ' origin/main -- Cargo.toml`), then compare the
  new key with the old consumer's reading of the same input. *From:* omatel #9,
  round 98, 2026-12-24.
- **L-1376. A status inferred from two reads is tried right after the command
  that changes it.** *Why:* #1580 infers "on" from a registration that can
  outlive AT+CFUN=0, and the radio-off action polls at once. *Check:* with the
  test's mock client, run the off action, then a poll with the old registration
  still reported; note how long the wrong answer lasts. *From:* #1580, round
  98, 2026-12-24.
- **L-1366. A state file offered as a guard is checked for which phones write
  it.** *Why:* A proposed fix for #636's power key race read `going-off`, which
  `omamobile-keys` writes only with `OMAMOBILE_POWER_KEY_ANDROID=1`; the 7 Pro
  never writes it. *Check:* `git grep -n '<file>' origin/main -- packages` for
  the writers, then the switch around each, then the device packages that set
  it. Extends L-989. *From:* #636, round 97, 2026-12-23.
- **L-1354. When a package starts to `provide` a capability, compare its files
  with those of the packages that already provide it.** *Why:*
  `omamobile-modem-policy` means "the modem's drivers are blacklisted", and
  dependents trust the name alone. *Check:* `git grep -n
  'provides=.*<capability>'`, then list what each provider ships for it.
  Extends L-1204 and L-938. *From:* #1548, round 96, 2026-12-23.
- **L-1353. A content-addressed store is tested by cutting its first write.**
  *Why:* #1002's modem store wrote straight to the final name, so an
  interrupted copy left a short object that refused every later good copy of
  the same digest; its interruption test checked only that no manifest
  appeared. *Check:* feed the store's write function a generator that raises
  half way, list what is left, then run a good copy of the same object. *From:*
  #1002, round 96, 2026-12-23.
- **L-1352. A pre-migration copy of private data needs an end date.** *Check:*
  for each backup a migration makes, find what deletes it, and whether a later
  deletion by the owner reaches it. *From:* omatel #3, rounds 95 and 96,
  2026-12-23.
- **L-1351. A "cleaned up later" sentence about a downgrade is tested by the
  whole round trip.** The downgrade drops the triggers that fill the cleanup
  list, so deletions made under the old version are never listed. *Check:*
  upgrade, downgrade, delete under the old version, upgrade again, list the
  leftovers on disk. *From:* omatel #3, round 96, 2026-12-23.
- **L-1350. A file path built from a row id is checked for id reuse.** SQLite
  reuses the highest id after a delete unless the column is `AUTOINCREMENT`; a
  deferred cleanup list then names a live file. *Check:* create, delete, create
  again with the same file name, run the sweep, and look for the live file.
  *From:* omatel #3, rounds 95 and 96, 2026-12-23.
- **L-1349. A daemon we would package is read for what it logs at its normal
  level, not only in debug.** mmsd-tng prints each message's subject and
  address with `g_message`. *Check:* `grep -n
  'g_message\|g_warning\|syslog\|printf'` over the source at the pinned tag,
  and name every line that carries message text, numbers or addresses. *From:*
  #936 with #697, round 96, 2026-12-23.
- **L-1348. A received file is opened by its sender's name and decoded by its
  declared type: check both.** *Check:* send a part named `photo.html` with
  type `image/jpeg` through the mock and follow it to the launcher (`gio info
  -a standard::content-type` on the stored name); list every decoder that runs
  before a tap, and feed it a small file with huge dimensions, reading time and
  peak memory. *From:* omatel #3 and omamessages #3, rounds 95 and 96,
  2026-12-23.
- **L-1347. A strength or volume cap is tabulated per event against the default
  theme before it is called safe.** #1552's 0.2 cap was chosen for a key tick
  the theme already set; its only effect was on calls, alarms and emergency
  alerts. *Check:* list each event's default magnitude in feedbackd's
  `data/default.json`, apply the clamp, and ask for a felt test of the ring and
  the alarm at the capped value. Extends L-705. *From:* #1552, round 96,
  2026-12-23.
- **L-1320. An app that starts to handle Back is walked through every state
  that ends when its window hides.** omacam #7 sends Back to the home screen,
  and the app stops recording when hidden. *Check:* read the app's suspend and
  focus handlers, list what they stop, and compare with the "Back is
  phone-wide" rule in the shell plugins' README. *From:* omacam #7, round 95,
  2026-12-22.
- **L-1319. A "falls back if it fails to start" claim is checked against when
  the element does its work.** omacam #4 falls back on an error seen right
  after PLAYING, but a V4L2 encoder negotiates and allocates at the first
  buffer. *Check:* for a live GStreamer pipeline, name which failures happen at
  open, at caps and at the first buffer, and which of them the fallback can
  see. *From:* omacam #4, round 95, 2026-12-22.
- **L-1318. A cargo feature switch in a shared crate is checked in the
  consumers' runtime, not only in the crate that asked for it.** omatel #6
  moves zbus to `tokio` in crates that Phone and Messages use from a GLib loop
  with no runtime. It is safe only because zbus 5.19 picks its backend at run
  time when both features are on. *Check:* read the locked version's feature
  selection (`grep -rn 'feature = "tokio"'
  <registry>/zbus-*/src/abstractions`), list which features the apps ask for,
  and run a small consumer with no runtime. *From:* omatel #6, round 95,
  2026-12-22.
- **L-1317. Turning "use it if it runs" into "start it" makes every caller
  wait, and turns the cleanup into a start.** omatel #5 swapped `has_owner` for
  "owned or activatable" in one helper: the answer page and the call state then
  waited up to 25 s for a daemon that hangs, and switching call audio off began
  starting the daemon. *Check:* list every caller, what runs after it, and
  whether it is an "off"; test with a service file whose `Exec` is `sleep 300`.
  *From:* omatel #5, round 95, 2026-12-22.
- **L-1316. A custom-drawn list loses the text-size setting, keyboard and
  screen reader without a failing test.** *Check:* when a PR replaces list
  widgets with a drawn one, grep for `set_absolute_size`, a key controller and
  accessible roles, and compare with what the old rows did. *From:* omaphone
  #5, round 95, 2026-12-22.
- **L-1315. A link in a received message asks before it opens.** The sender is
  unverified and the visit itself tells them the number is read. *Check:* in
  any app that shows received text, follow the tap to the launcher, and look
  for a user part and direction characters in the shown address. *From:*
  omamessages #2, round 95, 2026-12-22.
- **L-1314. A patch that removes an identifier from one log line is checked
  against every log line that prints a value derived from it.** *Why:* the IMSI
  left one line and stayed in four as part of the IMS identity. *Check:* find
  what is built from the identifier, then grep the log calls for those names.
  *From:* #1529, round 95, 2026-12-22.
- **L-1313. A fallback that drops one stream is checked for what the remaining
  one contains.** omacam #16 asks for a raw stream because the processed
  picture of that mode is unusable, and the older "no raw stream, carry on with
  the processed one" path then saves exactly that picture. *Check:* for a new
  mode that depends on an optional resource, follow the existing fallback for
  that resource and name what the user gets. *From:* omacam #16, round 95,
  2026-12-22.
- **L-1291. A new daemon that talks to a SIM or modem is grepped for the
  identifiers it logs by default.** *Check:* grep its log calls for IMSI, IMEI,
  MSISDN and number. *From:* #1529, round 94, 2026-12-21.
- **L-1290. A touch listener that resets its slot state is walked through a
  finger that is already down.** *Why:* the input core sends
  `ABS_MT_TRACKING_ID` only when it changes, so a reset to "up" loses the
  contact and its later "up". *Check:* for each reset call, list what the user
  may be touching at that moment and which event would restore the slot.
  *From:* kernel #456, round 94, 2026-12-21.
- **L-1289. A policy copied from another device's package is compared with that
  package's whole list of files for the unit, not only with the files the PR
  brings.** *Why:* #1532 says "the 7 Pro's files" and pins three of them with
  `cmp`, but the 7 Pro has a second sitd drop-in (the wait for ONLINE) that
  neither the PR nor its test names. *Check:* `git ls-tree -r --name-only
  origin/main packages/omamobile-device-<reference> | grep '<unit>\|modem'`
  against the same list at the head, and say what each missing file did.
  *From:* #1532, round 94, 2026-12-21.
- **L-1288. A second use of a modem request is checked against every other
  device's record of that request, for where its reply carries a refusal.**
  *Why:* #1530 checked only the SIT error of `SEND_SMS`; the Pixel 6 Pro's plan
  says the SIT error stays 0 and the cause sits at offset 249 of the reply. The
  simulator refused only by SIT error, so its test passed on a false "sent".
  *Check:* `git grep -n '<REQUEST NAME>\|0x<id>' origin/main --
  'device/*/*.md'`, then make the simulator answer the way the record says and
  read what the user is told. *From:* #1530, round 94, 2026-12-21.
- **L-1255. A setting a shared package leaves to Omarchy (DNS, a monitor's
  mode) is walked through every Omarchy script that writes or re-sends it, at
  the pinned version, and through what those scripts leave untouched.** #1147
  keys on `resolvectl dns`'s `Global:` line; `omarchy-dns` in 4.5.0-3 writes
  `DNS=` for three choices and nothing for DHCP, and changes only Wi-Fi and
  Ethernet connections in NetworkManager, which is why the leak was cellular's
  alone. On #1115 the author found that `omarchy-hyprland-monitor-clamshell`'s
  `sync_internal_scale` re-sends the panel with `mode = "preferred"` whenever
  the live scale differs from the configured one, which on husky undoes a 60
  Hz choice at every lock wake. *Check:* `bsdtar -xf` the signed omarchy
  package into scratch and grep its `usr/bin/omarchy-*` for every writer of
  the setting (resolved.conf, NetworkManager drop-ins, `nmcli connection
  modify`, `hl.monitor`, `keyword monitor`, `mode =`); for each, name the
  condition it runs on, what it keeps and which link types or devices it never
  reaches, and test that condition on the PR's device. Extends L-1234, L-1184
  and L-948. *From:* #1147, round 71, 2026-11-28, and #1115, round 73,
  2026-11-29.
- **L-1254. A shell PR for one phone that adds the shell's first import of a
  QML module is checked for whether every phone loads that file, because a
  module that fails to load takes the whole plugin down there.** #932's
  `LightDisc.qml` is the shell's first `import QtQuick.Shapes`, and
  `Fingerprint.qml` creates it unconditionally, so a 7T Pro feature changes
  what the 7 Pro's lock screen loads. *Check:* `git diff origin/main...<head>
  | grep '^+import '`; for each module, `git grep -n '<module>' origin/main --
  packages` (empty means new), then the package that owns the module's
  directory (`pacman -Qo`, or `pacman -Fl qt6-declarative | grep <module>`)
  against the shell's `depends`, and put the plugin's load into the reference
  phone's run. Extends L-491 and L-608. *From:* #932, round 72, 2026-11-29.
