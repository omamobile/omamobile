<!-- SPDX-License-Identifier: MIT -->
# Review lessons: Shell and scripts (part 1 of 4)

Part of [the review lessons](../LESSONS.md), which says how they are used and how they grow.

- **L-1262. A phone tool that makes its own device node is checked for the
  mount it makes it on, because `/run` is `nodev` in our initramfs and on the
  root.** Main's `tools/mark-slot-b` puts its block node in
  `/run/omamobile-mark-slot-b`; `initramfs/init` mounts `/run` `nosuid,nodev`
  and systemd does the same, so the node can't be opened on any phone, and the
  tool's fake-SSH test can't show it. A second Pixel 3a owner found it on a
  first real run. *Check:* `git grep -n 'mknod' <head> -- tools bin packages`
  and, for each, the directory it uses against `grep -n 'nodev'
  initramfs/init` and `findmnt -no OPTIONS <dir>` on a systemd host; ask for a
  test that runs the node step on a `nodev` tmpfs (`unshare -rm`, then `mount
  -t tmpfs -o nodev`) and expects a refusal or the other path. Extends L-697
  and L-454. *From:* #1070, round 73, 2026-11-29.
- **L-1261. A message built from `${v:+...}${v:-...}` is read for the `:-`
  half, which expands to the value itself when it is set.** #1069's "DNS to
  <server>" line came out with the server twice, and its test matched the line
  as a substring, so it passed. *Check:* `git diff <base> <head> | grep -n
  '\${[a-z_]*:-[^}]*}'` next to a `:+` of the same name, run the line with the
  variable set and empty, and ask the test to match the whole line. Extends
  L-454. *From:* #1069, round 73, 2026-11-29.
- **L-1260. A contributor's "I'll turn my local override off for that boot" is
  read for every line of the package file the override shadows, and a tool's
  check of modprobe policy reads `modprobe -c`, not the files.** #282's author
  unblocked `max77759_charger` through a same-named file in `/etc/modprobe.d`,
  which replaces every line of husky's `omamobile-max77759.conf`, and that
  file also blacklists `tcpci_maxim`, which the host-mode tool checks
  separately. The tool's own "is the charger blocked" check greps both
  modprobe directories, so the package's shadowed `/usr/lib` file still
  satisfies it. *Check:* `git show
  origin/main:packages/omamobile-device-<x>/vendor/modprobe.d/<file>` for
  every line, and ask for `modprobe -c | grep` of each module and `lsmod` from
  the boot the go covers; ask for the tool's check to read `modprobe -c`.
  Extends L-609, L-810 and L-867. *From:* #282, round 72, 2026-11-29.
- **L-1259. A function that starts returning a new kind of string is grepped
  for every caller, render tests behind a switch included.** #1158 made
  `cellularIcon()` return `cell-bars:N` for a drawn stand-in, and five UI
  places were updated, but `test/bar-render.qml` (run only with
  `OMAMOBILE_BAR_RENDER`) still put it into a text glyph. *Check:* `git grep
  -n '<function name>(' <head> -- packages` for every caller, and for each one
  that feeds `text:`, say whether it draws the new form. Extends L-955 and
  L-462. *From:* #1158, round 72, 2026-11-29.
- **L-1258. A `cacheBuffer` raised so that every delegate exists up front is
  priced in the delegate's heaviest resource times the most windows a phone
  keeps open.** #1152's `pitch * 12` makes about 25 cards at open, each with a
  full-window capture buffer, where the default made a handful; the
  description measured up to five windows. *Check:* for a `cacheBuffer` or
  `reuseItems` change, name what each delegate holds (a capture, an image, a
  process), estimate it at the reference phone's resolution, and put a memory
  read with many windows open into the phone test. Extends L-1109 and C-65.
  *From:* #1152, round 72, 2026-11-29.
- **L-1257. A tool that starts sourcing a helper is run from a bundle-shaped
  folder, and every open PR whose test copies that tool alone is run on a
  scratch merge once it lands.** #1137's `tools/lib/out-dir.sh` is the
  bundle's first file two levels deep: `bundle-manifest`, `install-phone`, the
  external installer's `is_path`, `release-upload`'s rsync and
  `tools/release`'s extra-files reader each had to accept it, and only the
  last needed a change. Once it was on main (`672314f8`), #1070's new bundle
  case, which copies `tools/extract-vendor-firmware` alone into a scratch
  folder, failed two checks on the merge while GitHub still showed
  "mergeable". *Check:* `git show <head>:tools/<f>` for each of
  `make-bundle`'s `provision_tools` into `<scratch>/bundle/tools/`, run each
  tool's refusal four ways (by path, through `bash`, through a symlink, from
  another directory) under `env -i`, and grep each reader's path rule, the
  installer's `core/src/manifest.rs` included; after such a commit lands, `git
  grep -n 'cp .*<tool>' <head> -- tests packages/*/test` in the open heads
  that touch the tool, and run their suites on a scratch merge. Extends L-497,
  L-421, L-195 and L-968. *From:* #1137, round 71, 2026-11-28, and #1070 with
  `672314f8`, round 72, 2026-11-29.
- **L-1256. Two open PRs that each change one condition of the same gesture
  are run together on the phone, even when `merge-tree` is clean.** #1150
  shortens the pill's hold to 200 ms, and #887 removes the 120 px route and
  adds a slop; neither conflicts, and together they make the hold the only way
  into recent apps, at a shorter wait, which neither PR's test or run covers.
  *Check:* for a PR that edits a gesture's timer or threshold, `gh pr list
  --search '<the handler or timer id>'` and grep the open heads' diffs of the
  same file for `interval`, `threshold`, `slop` and the handler's other
  branches; when two touch the same gesture, put the combined run into both
  phone tests. Extends L-925 and L-104. *From:* #1150 with #887, round 71,
  2026-11-28.
- **L-1240. A QML "in view" check names the item it measures against.**
  `intro->mapToScene(QPointF(0, 0)).y() >= 0` in #1030's test only says the
  intro starts inside the window; the page sits under a title row, so a cut of
  that row's height (about 34 px) inside the page would still pass. *Check:*
  for any visibility assertion in a Qt test, name the item it is measured
  against (window, page or flickable) and compare with the coordinates of the
  clip that would cut it (`mapToItem(<that item>, ...)`). Extends L-454.
  *From:* #1030, round 70, 2026-11-28.
- **L-1238. A wrapper that adds a stop signal to helpers is read for what each
  helper does on that signal, because a cleanup that never ran before now
  runs.** #998's parent-death TERM reaches `omamobile-bt-agent`, whose
  `finally` turns Pairable off; before, a crashed shell left the agent running
  with the pairing window open. *Check:* for each command a wrapper PR wraps,
  `grep -n 'signal\|SIGTERM\|finally\|atexit' <helper>` and write down what
  its exit path changes (a radio, a lock, a file), then list which of those
  used to be skipped on a crash; put the most consequential one in the phone
  run. Extends L-734 and L-1169. *From:* #998 with #1089, round 69.
- **L-1184. A change that makes a daemon offer a mode it didn't offer before
  is read against what upstream's own scripts pick when that mode appears.**
  #1045's stand-in driver adds `performance`, and Omarchy's
  `omarchy-powerprofiles-set` picks it on AC by default at every session
  start; the PR's description and test covered only the owner's explicit
  choice. *Check:* `bsdtar -xOf` the pinned package's callers of the daemon
  (`grep -a -l '<daemon CLI>'` over its files), find each default and fallback
  branch that names the new value, and walk a fresh session on each power
  source with no saved state. Extends L-1166 and L-818. *From:* #1045, round
  68, 2026-11-25.
- **L-1171. A test that reads the real machine (a fixed system path, the real
  `systemctl`) passes on a laptop and fails on a provisioned phone, where
  `tools/phone-install-package` runs `check()`, and a test that leans on the
  host's speed fails on the slower build host.** #933's "not installed" case
  read `/usr/lib/omamobile-vendor/gnss/root`, which a provisioned phone has;
  the set-pin keeper test forked once per `/proc` entry and raced on the build
  host (#1017). *Check:* `grep -n '"/usr/\|"/etc/\|"/var/\|/proc\|systemctl'
  <test>` for every path or command the test doesn't point at a stand-in, and
  say what a provisioned phone holds there; for a test that waits on a scan or
  a loop of forks, ask for a bound that doesn't depend on the host's speed.
  Extends L-933, L-1132 and L-454. *From:* #933 and #1017, the maintainer's
  assistant, 2026-11-24.
- **L-1170. A test that binds a Unix socket under its temporary folder fails
  where that path passes about 108 bytes (`AF_UNIX path too long`), and a
  phone's build folder does.** `tools/phone-install-package
  packages/omamobile-shell` could not install any shell on the Pixel 7 Pro
  until #1037 bound the install-hook test's socket by its short name from
  inside the folder; the tests of install-link, mmd, modem-sit and libfprint
  still bind full paths. *Check:* for a test that makes a socket (`AF_UNIX`,
  `UNIX-LISTEN`, `nc -lU`, `QLocalServer`), ask for a short name bound from
  inside the folder, or run it once with `TMPDIR` set to a folder whose path
  is 100 bytes long. Extends L-589 and L-334. *From:* #1037, the maintainer's
  assistant, 2026-11-24.
- **L-1169. A fix that relies on the parent-death signal is checked against
  how the parent's supervisor restarts it: an in-place restart under the same
  PID sends no signal.** #998's `setpriv --pdeathsig` covered the shell's end
  and an ordinary restart, and the author's palmtop run found that
  Quickshell's crash handler restarts the shell under its own PID, so the old
  helpers stayed and a second set started. *Check:* for a `pdeathsig`,
  `PR_SET_PDEATHSIG` or `prctl` change, find out whether the parent can
  restart without exiting (an `exec` of itself, a crash handler), and ask for
  a run of that path with the children counted. Extends L-734 and L-468.
  *From:* #998, round 67, 2026-11-24.
- **L-1168. An idempotency guard added on a review's suggestion is walked
  through the failure of the step between the saved state and the new one.**
  #995's `was_off = self.cfun == 0` made a repeated `radio on` harmless, and
  also made a `radio on` after a failed `AT+CFUN=0` (IMS already withdrawn,
  level unchanged) skip the restore that the earlier head would have run.
  *Check:* for a guard keyed on a state variable, list each step between
  reading the variable and updating it, make each raise in turn in the
  simulator, and ask what the next call does; a side effect done before the
  failing step needs its own flag. Extends L-1133 and L-757. *From:* #995,
  round 67, 2026-11-24.
- **L-1167. An Omarchy patch that changes layout by width is computed with the
  rounding of both sides and the phone's margin before a reference-phone run
  is asked for.** #1026's condition compares two rounded values
  (`fittedContentWidth` and `Style.space`), so it is false at full width by
  construction; with `availableCardWidth = screenW - 2 * Style.gapsOut`, the 7
  Pro's 480 px keeps the old branch. *Check:* read the helper that produces
  each side of the comparison in the pinned package (`bsdtar -xOf` the signed
  package), write the reference phone's value of each, and say which branch it
  takes; ask for a run only if it takes the new one. Extends L-703 and L-491.
  *From:* #1026, round 67, 2026-11-24.
- **L-1166. A shell PR that loads an upstream component unchanged is reviewed
  for everything that component offers, not only what the PR's description
  shows.** #1024 loads Omarchy's power, network and Bluetooth panels for their
  cards; with them come power profiles, a DNS changer, Wi-Fi sharing and a
  speed test, none named in the description. *Check:* `bsdtar -xOf` the signed
  package's file, list its buttons and the commands behind them (`grep -n
  'onClicked\|command:\|execDetached\|bar.run'`), and put each that changes
  system state or reaches a network on the maintainer's list. Extends L-818
  and L-1125. *From:* #1024, round 67, 2026-11-24.
- **L-1165. A daemon's test that sets `HOME` for a scratch config also sets
  every `XDG_*` variable the code prefers over `HOME`, or it reads the
  tester's own files.** #1025's `test/dozed.sh` set `HOME`, the daemon reads
  `${XDG_CONFIG_HOME:-$HOME/.config}`, and on a desktop session 7 of 52 checks
  read the reviewer's real `~/.config/omamobile/`. *Check:* `grep -n
  'XDG_[A-Z_]*HOME' <the code>` against the variables the test exports; run
  the suite once with `XDG_CONFIG_HOME` set to an empty folder outside the
  scratch tree, once unset, and compare. Extends L-1034 and L-454. *From:*
  #1025, round 67, 2026-11-24.
- **L-1164. A value a backend adds to its answer is grepped for in the page
  before the code that computes it is reviewed.** #1022's `get` returns
  `active`, computed by a new name list of "real keyboards" and a `hyprctl -j
  devices` call at every read; `KeyboardPage.qml` never reads it, so the only
  effect of the code was a third keyboard rule against the maintainer's
  one-writer decision. *Check:* for each key in a backend's JSON
  (`out({...})`, `state()`), `grep -n '<key>' app/*.qml` on the head; a key no
  page reads is asked out with its helper. Extends L-983 and L-1094. *From:*
  #1022, round 67, 2026-11-24.
- **L-1135. A Dockerfile branch on a BuildKit automatic argument is read for
  what the legacy builder leaves in it.** #1016's `TARGETARCH` test picks the
  non-amd64 branch when the argument is empty, which `DOCKER_BUILDKIT=0` and
  older builders give, so an x86 machine would build the arm64 image. *Check:*
  `grep -n 'TARGET\|BUILDPLATFORM' docker/Dockerfile`, and for each test name
  the value when the argument is unset; prefer `dpkg --print-architecture` (or
  `uname -m`) inside the `RUN`, with a refusal for anything unplanned. Extends
  L-282 and L-783. *From:* #1016, round 66, 2026-11-23.
- **L-1134. A tile that toggles from another package's published state is
  walked with that package at main's version: does the second tap undo the
  first?** #996's tile sends `radio off` and then reads `modem.radio`, which
  main's sitd takes from the modem's indications and which didn't follow
  `AT+CFUN=0` on the 9a; with sitd 0.3.44 every tap would read "off" and send
  `radio off` again, so the radio could be turned off from the tile and never
  back on. Its test set the state file by hand. *Check:* for each
  `*-state.sh`/`*-action.sh` pair, find the writer of the field the state
  reads (`git grep -n '<field>' origin/main -- packages/<writer>`), run the
  action and then the state against what main's writer would publish after it,
  and ask for a guard keyed on a field only the new writer has, or a versioned
  `depends`. Extends L-911, L-616 and L-161. *From:* #996 with #995, round 66,
  2026-11-23.
- **L-1133. A new state-restoring action is checked for being idempotent: run
  it twice in the state it restores to.** #995's `radio on` calls
  `radio_back()` whatever the previous level was, so a repeat while IMS is
  registered withdraws and re-sends the registration. *Check:* for each new
  "after X comes back, set Y up again" hook, read the guard that decides
  whether X actually went away, and write the repeat case into the test.
  Extends L-757 and L-913. *From:* #995, round 66, 2026-11-23.
- **L-1132. A simulator change that makes the fake modem end bearers (or raise
  any new event) is run with a logging stand-in for `systemctl` first on
  `PATH`, because the real daemon's recovery paths call the host's systemd.**
  #995's `sit-sim` now ends every bearer at `AT+CFUN=0`, so `test_sim` reached
  `reconnect()`, which stops and starts `omamobile-sit-data.service` on the
  machine running the test; main's suite never got there, and
  `tools/phone-install-package` runs `check()` on a phone. *Check:* `grep -n
  'subprocess.run(\[.systemctl' <daemon>` for every recovery path a new
  simulated event can reach, then run base and head with `PATH=<logging
  stand-in>:$PATH` and compare the logs. Extends L-410, L-454 and L-681.
  *From:* #995, round 66, 2026-11-23.
- **L-1131. A test case that hides a stand-in to test "the program is missing"
  reaches the host's copy when the stand-ins sit in front of the host's
  `PATH`, and a package that depends on the program has it on every phone that
  runs `check()`.** #1014's "no wf-recorder" case hid its fake recorder; with
  any `wf-recorder` later on `PATH`, the script started it on the screen's
  output and the cleanup killed only the fake's path. *Check:* for every
  `hide`, `mv`, `rm` or `chmod -x` of a stand-in in a test, grep the package's
  `depends` for the program; if it is listed, put a stand-in "host" copy later
  on `PATH` and run the case, which must not start it. Ask for the program's
  path in a variable the test sets. Extends L-961 and L-454. *From:* #1014,
  round 66, 2026-11-23.
- **L-1130. An exception raised from a signal handler is caught by every
  `except Exception` in the code it interrupts, so a "handle SIGTERM like the
  normal exit" fix is read for those blocks.** #932's `Stop(Exception)` is
  swallowed inside the iio-sensor-proxy calls ("keep the last state"), and the
  tool runs on until SIGKILL. *Check:* `grep -n 'signal.signal' -A3` for a
  handler that raises, then `grep -n 'except Exception\|except:'` in the same
  module and ask whether each wraps a blocking call; prefer a `BaseException`
  subclass or a flag the loop reads. Extends L-734 and L-960. *From:* #932,
  round 66, 2026-11-23.
- **L-1111. A helper that replaces several "check, then read again" call sites
  is reviewed as a per-caller table of what a failed read decided before and
  after, and each caller gets two mutations: "ignores the result" and "goes on
  after the helper fails".** #969's four callers each had a different old
  shape (one with no check at all), and only the table showed that none got
  weaker; the two mutations per caller showed that each is held by its own
  test, not only the helper. *Check:* `git grep -n '<file>' <base> -- tools
  bin` for the old readers, one table row each, then `sed` the caller's `||
  die` into `|| var=` and its match into `if false`, and read the `not ok`
  line for that caller's name. Extends L-1097 and L-742. *From:* #969, round
  65, 2026-11-21.
- **L-1110. A pipe from a producer into a remote "unpack, then swap" is asked
  what the producer writes when it fails.** GNU tar exits 1 or 2 on a source
  file it can't read and still closes a valid, shorter archive, so the
  consumer's own exit status says nothing, and `pipefail` reports the failure
  only after the remote swap has happened: `tools/repo-push` would have
  replaced the phone's repository with a partial one and deleted the old copy.
  *Check:* `git grep -n 'tar c.* | .*ssh\|tar c.* | tools/phone-ssh' -- tools
  bin` for other pushes of this shape, and for each ask whether the receiving
  side replaces something on success; the fix is to finish and check the
  archive before the link is opened. Extends L-15. *From:* #965, round 65,
  2026-11-21.
- **L-1109. A measuring tool that takes its sleep inhibitor after its first
  readings measures whatever auto-sleep leaves.** #953's first run was
  suspended for four seconds during its first part and lost its Wi-Fi line to
  the sleep hook; the author found it in the journal only because we asked why
  one line was empty. *Check:* in any on-phone measuring script, find the line
  that takes the inhibitor and list every reading above it; ask for a suspend
  count over the whole run in the output (`/sys/power/suspend_stats/success`
  at start and end). Extends L-1013 and L-725. *From:* #953, rounds 63 and 65,
  2026-11-21.
- **L-1097. A hardening of one reader of a checked file is followed by a grep
  for the other readers of the same file after the same check.** #960 closed
  `fetch-published`'s read-after-check gap on `omamobile-revoked`;
  `signing_key_load`, `release-upload` and `repo-publish` keep the same
  `2>/dev/null` read that fails towards "not revoked". *Check:* `git grep -n
  '<file>' -- tools bin` and, for each reader, what a failed read decides;
  name the follow-up or a shared helper. Extends L-788, L-803 and L-716.
  *From:* #960, round 64, 2026-11-21.
- **L-1096. A test runner that ends in `exec` never runs its own `trap ...
  EXIT`, and a PR that calls it from a second path doubles the leftovers.**
  `test/lock-glance` makes a work folder, sets the trap, then `exec`s
  qmltestrunner, so each run leaves the folder; #957 added a second caller.
  *Check:* `grep -n '^exec \|trap .* EXIT' <runner>` for both in one script,
  and list `TMPDIR` after a run made with a scratch `TMPDIR`. Extends L-468
  and L-734. *From:* #957, round 64, 2026-11-21.
- **L-1095. A fix that stops a session service "so the other one gets there
  first" is run with the other one failing to start.** #763's `on` began
  stopping squeekboard before restarting fcitx5; under `set -e` a failed
  fcitx5 restart then ended the script with no keyboard and no message, where
  the previous head left the keyboard running. *Check:* for each new `stop X;
  start Y; start X` in a `set -e` script, run it with Y's start exiting 1 (the
  test's stand-ins usually allow it) and read the order log for X's start; ask
  for an EXIT trap set right after the stop. Extends L-1087, L-962 and L-733.
  *From:* #763, round 64, 2026-11-21.
- **L-1088. A fix that restores state wiring is reviewed for every consumer of
  the restored state, not only the symptom in the title.** #920 restores three
  properties to the 4.5 lock view to fix a stale battery level; the same
  properties gate the dark-touch rule (0029), the wake guard, the glance's
  return and the media ticker, so the merge changes what a touch on a dark
  locked phone does on every phone. *Check:* `grep -n '<each restored
  property>'` over the patched files of the real package, list each consumer
  and what it did while the value was stuck at its default, and ask for the
  one that changes user input on a phone. Extends L-535 and L-491. *From:*
  #920, round 63, 2026-11-20.
- **L-1087. A cleanup step added to an `off` path under `set -e` is placed, or
  guarded, so that its failure can't stop the rest of `off`.** #763's
  `remove_language` runs between "switch removed" and "daemons stopped"; with
  a `gsettings` that exits 1 the script ends there, and `status` says off
  while fcitx5 still holds the input method. *Check:* for each new command in
  a teardown path, run the path with that command's stand-in exiting 1 and
  list which later steps didn't happen; ask for the new step last or behind
  `|| warn`. Extends L-468 and L-733. *From:* #763, round 63, 2026-11-20.
- **L-1081. A change that swaps the key Back sends to one class of window is
  checked against the states of that window where the old key did something.**
  #582 sends Alt+Left to a browser instead of Escape; Escape also leaves
  fullscreen and closes in-page overlays, which the test plan (edges, dialog,
  keyboard) did not name. *Check:* list what the replaced key does in the
  target app besides the case the PR is about, and put each on the phone run.
  Extends L-160 and L-722. *From:* #582, round 63, 2026-11-20.
- **L-1069. A `Condition*=` turned into a waiting `ExecCondition=` makes the
  unit's start job last as long as the wait on every phone where the awaited
  thing never appears.** #903's 10 s wait is free on a normal boot, but on a 7
  Pro whose AoC start was skipped it holds `multi-user.target`, and the units
  ordered after it (`omamobile-boot-success`, the camera start), for 10 s.
  *Check:* list the unit's `WantedBy=` targets and `git grep -n
  'After=.*<target>'` over the device packages; name the phones and boots
  where the wait runs to its end; reproduce the line with `systemd-run --user
  -p ExecCondition=...` (it also shows whether systemd leaves the shell's
  `$(...)` alone). Extends L-467 and L-670. *From:* #903, round 63,
  2026-11-20.
- **L-1054. A redraw flag set on every loop pass is traced through the output
  that has its own wake-up source.** #771's countdown sets `dirty` each pass,
  meant for a 500 ms poll timeout; on DRM the page-flip event wakes the poll,
  so the loop runs at the flip rate, and the tests' memory output has no such
  event. *Check:* for each `dirty = 1` outside an event handler, list the fds
  in the `poll` set and ask which of them the draw itself makes readable.
  Extends L-454 and L-618. *From:* #771, round 63, 2026-11-20.
- **L-1050. A journal query for "the boot in which unit X ran" must not match
  `UNIT=X`: a unit whose `Condition*=` fails logs a skip entry with that field
  on every boot.** #633's first-boot row matched `_SYSTEMD_UNIT=... +
  UNIT=...` for a `ConditionPathExists=` unit wanted by `multi-user.target`,
  so "the first boot" was the oldest boot in the journal, and its stand-in
  `journalctl` returned nothing for a rotated journal. *Check:* read the
  unit's `Condition*=` and `WantedBy=`; on any systemd host, `journalctl -b -o
  json --output-fields=UNIT,MESSAGE -g 'unmet condition' -n 1` shows the
  field; match `_SYSTEMD_UNIT=` (the process's own output) or the start
  message's ID instead, and write the opposite stand-in. Extends L-685 and
  L-454. *From:* #633, round 63, 2026-11-20.
- **L-1042. A report that names columns by position from one listing and reads
  values from another is fed a listing with a hole.** #953 named Part B's zone
  temperatures from Part A's order, and a failed zone read shifts every later
  name; a status of two words shifts the awk fields the same way. *Check:* one
  fixture with a missing middle element and one with a space inside a field,
  and read the summary line against the raw block. Extends L-16. *From:* #953,
  round 63, 2026-11-20.
- **L-1041. A redaction test whose two secrets contain each other tests one of
  them.** #953's fixture used a user name that is a prefix of its host name;
  with the host replacement removed the test still passed. *Check:* delete
  each replacement in turn and rerun; fixtures use names that share no
  substring. Extends L-419. *From:* #953, round 63, 2026-11-20.
- **L-1040. A tool that hides names by pasting them into a `sed` program is
  run once with a name that is a sed command.** #953's `sed
  "s/\b$user\b/<user>/g"`, with the name read from a file in the run folder,
  executed `touch` through GNU sed's `e`; the same quoting gap leaves a name
  with `/` or a regex character in the published report. *Check:* `grep -n
  'sed "s/.*\$' <tool>` for variables inside a sed script, find where each
  value comes from (a file the tool re-reads counts as outside input), and run
  the tool on a fixture whose value is `a/b/;e touch <scratch>/made-by-sed;#`.
  Extends L-716 and L-454. *From:* #953, round 63, 2026-11-20.
- **L-1037. A package test that opens a Unix socket under `$TMPDIR` fails with
  "path must be shorter than SUN_LEN" when the scratch folder is deep.**
  omamobile-install-link's `test/all` did under a review folder several levels
  down, on a PR that doesn't touch it. *Check:* read the failure message
  before blaming the PR; such a suite is run with a short scratch path, or
  left to CI. Extends L-674. *From:* #907, round 63, 2026-11-20.
- **L-1034. An XDG fallback is run with only `HOME` set.**
  `${XDG_DATA_HOME:-$HOME}` is the home directory, not `~/.local/share`, and a
  test that sets the XDG variable can't see it. *Check:* `env -i
  HOME=<scratch> <tool>` and list the scratch home afterwards. Extends L-681.
  *From:* #855, round 63, 2026-11-20.
- **L-1033. A new value of an existing option that is "extracted as a mode"
  before the option is used is followed through every later test of that
  option.** #855 emptied `known` for `tofu`, and the line that decides whether
  a call is a custom context (`-n $key$known$alias...`) then treated a pinned
  call as the default policy: the same control path, so a shared master opened
  unchecked carried it. *Check:* `grep -n '\$<var>'` below the extraction for
  every use of the cleared variable, and run the tool with a stand-in `ssh`
  under each mode with `OMAMOBILE_SSH_SHARE=1`, comparing `ControlPath`.
  Extends L-450 and L-454. *From:* #855, round 63, 2026-11-20.
- **L-1026. A call added to an essential step of a failure-tolerant runner is
  read against the fallbacks of its neighbours.** #839's `systemctl
  daemon-reload` sits in a function where every other `systemctl` ends in `||
  echo` or `|| true`; alone without one, it turns a slow reload into a skipped
  firewall setup, and the test's fake `systemctl` never fails. *Check:* for
  each new command in a `step ... essential` function, `grep -n '||'` its
  siblings; if they tolerate failure and the new one doesn't, list what
  follows it in the function and ask for the fallback and a failing-fake case.
  Extends L-468 and L-761. *From:* #839, round 63, 2026-11-20.
- **L-1020. A check script whose tests all run in a "config only" mode has no
  test of its hardware block, and a PR that extends that block inherits the
  gap.** #935 added an msm branch to `omamobile-waydroid-check` beside a
  Panthor branch no test reaches. *Check:* for each environment switch the
  tests set (`CONFIG_FILE`), list the blocks it skips, and ask the PR that
  edits one for a sysfs override and a case per branch, the old one included.
  Extends L-234 and L-454. *From:* #935, round 63, 2026-11-20.
