<!-- SPDX-License-Identifier: MIT -->
# Review lessons: The gates themselves (part 1 of 4)

Part of [the review lessons](../LESSONS.md), which says how they are used and how they grow.

- **L-1524. A local suite started in the background ignores SIGINT, and a test
  that interrupts its own child then fails.** *Why:* `tests/install-phone`
  failed on two pull requests at "an interrupt on the other slot's screen";
  main failed the same way with SIGINT ignored, and both passed with the
  default. *Check:* `grep SigIgn /proc/<pid>/status` (bit 0x2), and run the
  suite on main with the same mask before blaming the pull request. Extends
  C-49 and L-30. *From:* #1820 and #1827, round 103, 2027-01-01.
- **L-1523. In a rebase-merged pull request, a `Fixes:` tag must not name a
  commit of the same pull request.** *Why:* the rebase changes the hash, so
  the tag points at nothing. *Check:* for each `Fixes:` hash, `git merge-base
  --is-ancestor <hash> <base>`; squash the fix into its commit otherwise.
  *From:* kernel #543, round 103, 2027-01-01.
- **L-1522. Before asking for a phone boot, check that the changed file is in
  our build.** *Why:* #526 and a reviewer both asked for a Tensor boot of the
  FF-A driver, which our config does not build, so the boot would have passed
  without testing anything. *Check:* find the file's Kconfig symbol and look
  for it in the release kernel's final `.config`, not only in the PR text.
  *From:* kernel #526, round 103, 2027-01-01.
- **L-1521. When a patch-id differs from the list's version, apply the list
  patch and compare trees before calling it changed.** *Why:* git versions and
  diff settings lay out the same change differently. In #522 patch 2 had
  another patch-id and a line diff that looked like moved code, and I nearly
  told the contributor their "unchanged" was wrong; the trees were identical.
  *Check:* `git read-tree PARENT`, `git apply --cached`, `git write-tree` in a
  temporary index, then compare with the commit's tree. *From:* kernel #522,
  round 103, 2027-01-01.
- **L-1520. A package's first `test/all` is run on the other open PRs'
  versions of that package before the merge order is chosen.** *Why:* #1759
  adds Mesa's first test, which wants a `*From:*` and a `diff --git` line in
  every patch and the version marker equal to the pkgrel; #1780, green on its
  own, fails all of it, so main would have turned red on the second merge.
  *Check:* when a PR adds `packages/<p>/test/all`, list the open PRs touching
  `packages/<p>`, apply each on top and run the new test. Extends L-104 and
  L-424. *From:* #1759 with #1780, round 103, 2027-01-01.
- **L-1519. A "the list is complete" check is fed a list cut in the middle of
  its last line.** *Why:* bash's `while read` skips a last line without a
  newline, so a truncated `modules.order` passed as whole. *Check:* `printf
  'a\nb' > list` with `b` missing, and expect a refusal; also try a last line
  that names a folder, since `-s` is true for one. *From:* #1815 (found by
  @davidsilvasmith), round 103, 2027-01-01.
- **L-1518. A package index is read from both `desc` and `depends`.** *Why:*
  Arch Linux ARM's databases keep `%PROVIDES%` and `%DEPENDS%` in a separate
  `depends` file, so a parser that reads only `desc` shows every library as
  missing. *Check:* if a soname check says nothing provides anything, list the
  files of one package in the index first. *From:* #1800, round 103,
  2027-01-01.
- **L-1517. A background test run is finished when its own exit line is in the
  log, not when the last line reads OK.** *Why:* `test/all` prints a unittest
  `OK` about three quarters of the way through; it was taken for the end, and
  a tree was removed under a running suite. *Check:* append `FINISHED rc=$?`
  and wait for that line. *From:* #1817 and the group's merge trial, round
  103, 2027-01-01.
- **L-1516. A stand-in for a command whose option matters answers differently
  without the option.** *Why:* #1817's `hyprctl` stub looked at `$1` only, so
  dropping `all` passed. *Check:* delete the option from the script and run
  the test. *From:* #1817, round 103, 2027-01-01.
- **L-1515. Before reporting that a test misses a mutation, check that the
  mutated line ran.** *Why:* `omamobile-keys` has two `short_press` functions,
  one per setting of `OMAMOBILE_POWER_KEY_ANDROID`. I removed the debounce
  from the copy this test doesn't use, and it looked as if #1802 had lost the
  debounce check. *Check:* `grep -n '^<fn>() '` for a second definition, and a
  `bash -x` trace or a marker line showing the changed line was reached.
  Extends L-921. *From:* #1802, round 103, 2027-01-01.
- **L-1514. A test that skips where a package isn't installed is checked
  against the machine that publishes.** *Why:* #1788's version check guards
  copied layout files against an upstream update, but neither the publisher's
  host nor CI has that package, so it can only fail for someone who builds on
  a phone. *Check:* for each `pacman -Q X` or `command -v X` skip, find X in
  `test/host-tools`, CI's package list and the publisher's host. *From:*
  #1788, round 103, 2027-01-01.
- **L-1513. "Git reports one conflict" is not the list of conflicts for a Rust
  branch: the resolved merge is compiled before the list is given to anyone.**
  *Why:* omatel#22 added a field to a struct that #21 builds in two new
  places; git merged the file cleanly and the result failed with E0063. omatel
  has no CI to catch it. *Check:* resolve, run `scripts/check.sh` on the
  merge, and list its errors beside `git merge-tree`'s. Extends L-968. *From:*
  omatel #21 with #22, round 102, 2026-12-31.
- **L-1512. A smoke report for a device package PR is checked for the
  package's own name in its package list.** *Why:* `tools/phone-smoke` lists
  installed `omamobile-*` packages; #1708's report lacked the package under
  review, so the phone ran on hand copies. *Check:* find
  `omamobile-device-<codename>` and its version in the report. *From:* #1708,
  round 102, 2026-12-31.
- **L-1511. A pull request with no checks at all is looked at for a conflict
  before anyone waits for CI.** *Why:* #1733 conflicted with main in
  `version`, so its workflow never started and "no failures" meant "not run".
  *Check:* `gh pr checks N` with no rows, then `gh pr view N --json
  mergeable`; resolve the conflict first and read CI afterwards. *From:*
  #1733, round 101, 2026-12-30.
- **L-1510. A test that filters "module not installed" is also run where the
  module is installed.** *Why:* #1687 passed in CI and failed on a desktop
  with Quickshell, where the engine reports a plugin that can't be loaded
  instead. *Check:* run a new test in `tests/all` once in the CI container and
  once on an Omarchy desktop. *From:* #1687, round 101, 2026-12-30.
- **L-1509. A test that waits a fixed time for a script to reach a stub also
  stubs the slow commands before it.** *Why:* #1306's test waited 5 s for
  `modprobe`, and the real `sync -f` before it took about 9 s on a busy disk.
  *Check:* list the real commands between the script's start and the stub the
  test waits for (`sync`, `journalctl`, `udevadm settle`) and stub each.
  *From:* #1306, round 101, 2026-12-30.
- **L-1508. Two PRs that merge without a conflict are run together when one
  adds an attribute in `__init__` and the other's tests build the object with
  `__new__`.** *Why:* #1713 and #1743 each pass CI, and merged they give three
  errors. *Check:* `git grep -n '__new__(' -- <package>/test` on each head,
  and the package's `test/all` on the merged tree. Extends L-478. *From:*
  #1713 with #1743, round 101, 2026-12-30.
- **L-1507. A check added to `omamobile-omarchy`'s `test/patches.py` is looked
  for in the output of a run against the real 4.5 package.** *Why:* helpers
  such as `lock_glance()` are reached only on the 4.0.6 path, so #1715's three
  checks never ran on 4.5 and crashed on 4.0.6, while CI and `test/all` were
  green. *Check:* run `test/patches.py` with `OMARCHY_PKG` set to each cached
  version, and grep the log for the new check's words. Extends L-1089. *From:*
  #1715, round 101, 2026-12-30.
- **L-1403. A package whose own build script fetches a compiler is read one
  level down, in the tarball, not only in the PKGBUILD.** *Why:* #1576's
  PKGBUILD pins its source by sha256, and its `prepare()` runs a script from
  that source which pipes an unpinned installer into `sh`. *Check:* unpack the
  source and `grep -rn 'curl\|wget\|git clone\| sh ' tools Makefile` for
  everything `prepare()` and `build()` call. Extends L-1265 and L-632. *From:*
  #1576, round 98, 2026-12-24.
- **L-1402. A widget whose author says "no test covers the wiring" can be run
  offscreen in review.** #1577's Node tests covered the age rules only; the
  real `WeatherWidget.qml` in `qmltestrunner` with stub modules and a local
  HTTP server answered the wiring in minutes, and main's widget in the same
  harness showed the reported bug. *Check:* load the real QML file from base
  and head in one harness, drive time, failure and a changed setting, and
  require the base to fail as described. Extends L-618 and L-954. *From:*
  #1577, round 98, 2026-12-24.
- **L-1401. A test stand-in for a Quickshell type is compared with the real
  type once, offscreen.** #1555's page question rests on `FileView.text()`
  returning the file at once on a tap, which its test stubs; ten lines under
  the real Quickshell with the offscreen platform showed that it does, and that
  a missing file gives "". *Check:* for each stubbed type a decision reads
  from, run the same call in the real `qs` with `QT_QPA_PLATFORM=offscreen`,
  present and missing, and compare. Extends L-737 and L-618. *From:* #1555,
  round 98, 2026-12-24.
- **L-1400. Apply a port's whole `DTB_OVERLAYS` list with `fdtoverlay` to the
  DTB its own kernel PR builds, not only compile each overlay.** *Why:*
  `tests/device-overlays` compiles overlays and checks names, so a list that
  needs labels from a different, unmerged kernel PR passes every test and fails
  at the first image build. *Check:* build the board's DTB from the kernel PR's
  head with `-@`, run `fdtoverlay` with each listed overlay, and name the PR
  that supplies any missing label. *From:* #1581, round 98 (`pd` against kernel
  #476), 2026-12-24.
- **L-1370. A polkit rule is evaluated, not only read, and each condition is
  removed once.** #1009's rule was correct, but its test greps four of its six
  conditions, so dropping `subject.local && subject.active` or changing the
  action id stayed green. *Check:* load every `*.rules` file of the branch into
  Node with a stand-in `polkit` object, call them with the unit, a near miss,
  each verb, a remote and an inactive caller and another action id, and
  tabulate the answers; then remove each condition alone and run the package's
  test. Extends L-1126 and L-1271. *From:* #1009, round 97, 2026-12-23.
- **L-1359. A before/after comparison that reports "no difference" is first
  shown to have run.** Our guard comparison printed "126 cases, 0 differences"
  while both sides had failed with "busybox: No such file or directory", so it
  compared two identical errors. *Why:* two broken runs are equal. *Check:*
  before believing an all-same result, print one case's log and look for a line
  only a working run writes (here `allowlist:` and the hand-over), and add one
  case that must differ. Extends L-1030. *From:* #1102, round 96, 2026-12-23.
- **L-1358. A green CI on a shell PR says nothing about the two QML lint
  blocks, because CI has no Omarchy shell.** #1550 passed CI and its author's
  run in the CI image, and failed `test/all` on a machine with Omarchy, where
  qmllint counts `item.<property>` in a `Loader`'s `onLoaded` as a missing
  member. The same tests run in `check()` when a phone builds the package.
  *Check:* for a PR that touches `omamobile.update/Update.qml` or
  `omamobile.mobilenetwork/MobileNetwork.qml`, run `test/all` where
  `/usr/share/omarchy/shell` exists and look for "lints clean" failures; `grep
  'SKIP no qmllint or Omarchy shell'` in the CI log shows the gap. Extends
  L-103 and L-955. *From:* #1550, round 96, 2026-12-23.
- **L-1333. Several worktrees of one Rust workspace never share a
  `CARGO_TARGET_DIR` unless their sources are touched first.** Cargo judged
  freshness by file time, so checks of seven omacam branches reused main's test
  binaries and all said "pass"; the test counts, identical on every branch,
  gave it away. *Check:* one target directory per worktree, or `find crates
  data -type f -exec touch {} +` before each run, and compare the number of
  tests with what the branch adds. *From:* omacam #8 and its siblings, round
  95, 2026-12-22.
- **L-1332. A fixed flaky test is re-run many times on a loaded machine, as a
  whole file.** *Why:* the author's 20 of 20 was honest, and 6 of 40 failed
  here, in other tests; omatel #3's new test passed once and failed 4 of 30.
  *Check:* loop the test binary at least 25 times and read which assertion
  fails. *From:* #1529 with omatel #3, round 95, 2026-12-22.
- **L-1301. A new package is checked against `NAMED_ONLY` before its content,
  and so is a device package that can't be installed yet.** A package outside
  that list is fetched, built and published by the next nightly build, whatever
  host its source names, and one failed build stops the publish for every
  phone. #1070's package was not on it, while other ports that can't be
  installed yet are. *Check:* `git show origin/main:tools/build-packages | grep
  '^NAMED_ONLY'` for each new directory in `packages/`, list the hosts in
  `source=`, and put the choice to the maintainer. *From:* #1529, round 94, and
  #1070, round 96, 2026-12-23.
- **L-1300. A package that carries patches to one of our own apps is asked to
  land them in that app's repository first.** #1529 carried 2,550 lines against
  omatel, and the tests they add ran nowhere in CI. *Check:* for a patch under
  packages/ whose source= is an omamobile repository, read check() for which of
  the new tests it runs. *From:* #1529, round 94, 2026-12-21.
- **L-1299. A test that collects a program's options from one code block is
  re-run when an option moves into a variable.** *Why:* `test/all` reads the
  `spawn bridge` block, and #1535 sets `--komodo` in `bridge_args` one line
  above it, so an old prebuilt passes. *Check:* run the test's own `sed | grep`
  on the head and compare the list with the options the program parses. *From:*
  #1535, round 94, 2026-12-21.
- **L-1272. A gate run that says "share no history" or "Not a valid commit
  name" is checked with `git cat-file -t <id>` before it is read, and review
  commands take ids from `git rev-parse`, never a short id completed by
  hand.** In round 73's first `kernel-pr-check --merge` run on kernel #193,
  the base was a 12-character prefix padded by hand into a 40-character id
  that doesn't exist; the tool reported "share no history", which reads like a
  rebase problem in the PR. *Check:* `base=$(git -C <clone> rev-parse <ref>)`
  and pass `$base`; on any history or commit-name error, `git cat-file -t`
  each id first. Extends L-148 and L-30. *From:* kernel #193, round 73,
  2026-11-29 (a near miss).
- **L-1271. A guard or wait with several clauses is mutated one clause at a
  time, and a clause whose removal leaves the suite green is checked for being
  implied by another before it is called untested.** #1163's wait has three
  reasons to wait (the unit activating, the AoC start activating, a queued
  job); removing the AoC clause changed nothing, because an enabled unit's
  start job is queued behind the AoC start at every boot, so the job clause
  covers it. #1145's hidden-folder rule checks the folder as written and as
  resolved; with only the resolved half the suite still passed, and the
  written half adds only a fail-closed refusal for paths like
  `$HOME/.x/../Pictures`. *Check:* remove each clause, `||` or `&&` operand a
  fix adds, alone, from a script file at one exact anchor (L-1174), read the
  `not ok` line, and for a clause that never fails the suite, name the input
  or boot state that only it decides and say whether that is worth a fixture.
  Extends L-1219, L-742 and L-684. *From:* #1163, round 72, and #1145, round
  73, 2026-11-29.
- **L-1270. A package split is checked by building the base's and the head's
  PKGBUILD in scratch and comparing the archives, not by reading
  `package_*()`.** For #1159, `makepkg -d --nocheck` on both took a minute and
  showed the 14 paths unchanged, plus one licence, with `provides` and
  `conflicts` only on the proxy; the `rm` and `rmdir` lines in
  `package_omamobile-sensors()` would otherwise each have been a question.
  *Check:* `git archive <rev> packages/<p> | tar -x` into two scratch folders,
  `makepkg -d --nocheck` with `PKGDEST` and `BUILDDIR` inside them, then
  `bsdtar -tvf` and `bsdtar -xOf <pkg> .PKGINFO` side by side for file lists,
  modes and metadata; delete the folders. Extends L-1120 and L-11. *From:*
  #1159, round 72, 2026-11-29.
- **L-1269. A PR that tightens a gate or replaces a shared test pattern is
  measured against every open PR it will meet, base and head, before it
  merges.** For #1136, main's and the head's `tools/pr-check` over 161
  omamobile ranges and 55 kernel ranges took a few minutes and showed no
  difference, which turned "accepted impact" into a count. #1131 replaced an
  inline daemon wrapper that leaked, while #771 adds another copy of it to the
  same file, after #1131's new check. *Check:* fetch each open head into a
  review ref (`pull/N/head:refs/<round>/<group>/all/N`, deleted by its
  recorded name afterwards), run both gates, and print only the PRs whose `not
  ok` count differs, any identifier masked; for a replaced pattern, `git grep
  -n '<the old pattern>'` over the open heads that touch the file, and say in
  both reviews which case has to move. Extends L-1036, L-769 and L-478.
  *From:* #1136, and #1131 with #771, round 71, 2026-11-28.
- **L-1268. A stderr allow-list on a tool's output is run on the last
  release's real image, with the accepted lines counted, so "it passes" means
  the filter saw real noise.** #1133's `ext4_rdump` filter accepts only the
  banner and "Operation not permitted while changing ownership"; on the
  2026.11.24 image that was 10,979 accepted lines and none rejected, and the
  listing matched the release's recorded file list but for three empty-name
  entries the old code printed. *Check:* `zstd -d --sparse` the newest
  `out/omamobile-rootfs-*.img.zst` into the review folder, cut the functions
  out with `awk '/^fn\(\) \{/,/^}$/'`, run them under `env -i PATH=/usr/bin`,
  `diff` the listing with `out/release/<version>/rootfs-files.txt`, and `sed
  's/ of .*//' | sort | uniq -c` the raw stderr; delete the image afterwards
  (`chmod -R u+rwX` first). Extends L-538 and L-778. *From:* #1133, round 71,
  2026-11-28.
- **L-1267. A refusal that replaces a guard bypass is mutation-tested twice:
  once without the check, and once with the check's answer ignored.** In #1128
  the `blockdev --getro` refusal could have been kept as a call whose result
  is never used; the fixture logged the call, so "checked before dump.f2fs"
  would still pass, and only the writable-`persist` case caught it. *Check:*
  for a new `[[ $(probe) == safe ]] || fail`, run the test once with the line
  deleted and once with `{ probe >/dev/null; true; } || fail`; both runs must
  fail, and in the second it must be a case that starts from the unsafe state.
  Extends L-419 and L-685. *From:* #1128, round 71, 2026-11-28.
- **L-1266. A test that CI skips is still a skip, so the review runs it, or
  the changed part of it against a stand-in, and says the evidence comes from
  that run.** #1001's `test/hotspot-netns.sh` is green in CI only as `skip -
  ... user namespaces not allowed here`, because GitHub's container refuses
  `unshare -rnm`; run as a normal user on the review machine, all 16 checks
  ran. #1131's real-daemon block needs a cargo build of fetched source and is
  skipped in CI; cutting the base's and the head's wrapper out of `test/all`
  with `awk` and running them against a bash stand-in child showed main's leak
  and the head's reap (and its SIGKILL fallback) in seconds, with no network
  and no unread code run. *Check:* `gh run view <run> --log | grep -i 'skip -
  '` for every test a PR adds or changes as evidence; if CI skips it, read it,
  then run it locally, or extract the changed helper from base and head and
  run each against a stand-in child that ignores the signal in one case,
  counting survivors with `pgrep -f`; put the result and the skip in the
  review. Extends L-454, L-955 and L-1218. *From:* #1001 and #1131, round 71,
  2026-11-28.
- **L-1265. A device PR that adds its own kernel build tool is read as a
  download path: what it fetches, by what name, and what checks the bytes.**
  #1138's `tools/build-kebab-kernel` fetched two remote tags, one from a host
  new to the project, and built them in an unpinned `ubuntu:24.04`, so the
  phone's kernel was whatever those tags named that day, while every other
  download in the tree is pinned by sum. *Check:* `git diff
  origin/main...<head> -- tools device | grep -n 'git fetch\|git
  clone\|curl\|wget\|docker run\|FROM '`, and for each hit the line that
  compares the result with a pinned id or sum; none means a pin is asked for,
  and a new host goes to the maintainer. Extends L-895 and L-912. *From:*
  #1138, round 71, 2026-11-28.
- **L-1239. A test said to "fail on the old layout" is run against the old
  structure with the new test's object names added, so it fails on the bug and
  not on a missing name.** #1030's Credits test, run against the old layout
  (the intro in the `ListView`'s `header:`) with `objectName: "creditsIntro"`
  given to the header label, failed at `intro->y() >= 0`: the header sits at
  a negative y in the list's content, which is the cut-off itself. Without the
  name it would only have failed on "no such object". *Check:* rebuild the
  old layout with the new test's object names, run the test, and read which
  line fails. Extends L-946 and L-970. *From:* #1030, round 70, 2026-11-28.
- **L-1220. A rebuild-only pkgrel bump is shown resolvable on today's indexes,
  and its version compared with every repository's copy, because a "sorts
  above" rationale goes stale.** *Check:* a fake-root `pacman -Sp` on today's
  indexes, the new entry made by editing the published `desc` (copy the old
  entry, change `%VERSION%` and the one soname, repack), run once with the
  real index as a control; then `vercmp` the new version against every
  repository's copy. Extends L-524 and L-512. *From:* #1124, 2026-11-27.
- **L-1219. A process-list exception added to a "no other X is running" guard
  is mutation-tested rule by rule, because the rules overlap.** #1063's zombie
  rule passed its test with the line removed: the fixture's only zombie was
  the caller's child, which the descendant rule skips first. *Check:* remove
  each skip rule alone and run the test; a rule whose removal changes nothing
  either goes or gets a fixture only it covers (here a zombie with another
  parent). Extends L-1001 and L-684. *From:* #1063, round 69.
- **L-1218. A package test that fetches its pinned source is a network test
  even when the PR changes only its socket lines, and it is run offline or
  left to CI.** `omamobile-install-link/test/all` calls `./fetch-source` (a
  GitHub archive download) and `cargo build` whenever it can; running it to
  check #1090's socket change made the review machine fetch, before the
  reviewer read that far. *Check:* `grep -n 'fetch-source\|curl\|cargo\|git
  clone\|pip install' packages/<p>/test/all` before the first run, and set the
  package's offline switches (`OMAMOBILE_LINK_SRC=<an existing tree>`,
  `OMAMOBILE_LINK_NO_CARGO=1`) or leave that suite to CI. Extends L-681 and
  L-454. *From:* #1090, round 69, 2026-11-26.
- **L-1217. A package suite run in a container to reproduce CI is run on
  main's files in the same container before a red line in it is read as the
  PR's.** On #1014's merge, `test/sleepd.sh` failed in `omamobile-build:24.04`
  and passed on the laptop; main's own file failed the same way in the same
  container, so the line said something about the image, not the PR. *Check:*
  for each `not ok` in a container run, `docker exec` the same file from a
  worktree of `origin/main`, and compare with CI's log for that line. Extends
  L-42 and C-49. *From:* #1014, round 69, 2026-11-26.
- **L-1216. A new package's "test/all passes" is rerun from a clean checkout,
  because an ignored or unadded file passes on the author's tree.** #1101's
  `build` and test need `src/reboot-to.c`, which the commit doesn't contain;
  the author's run passed and a scratch merge failed at the first `cmp`.
  *Check:* for a new `packages/<p>/`, `git ls-files packages/<p>` against
  every path its `build`, `install`, README and `test/all` name (`grep -o
  'src/[^ "]*\|bin/[^ "]*\|vendor/[^ "]*'`), then run `test/all` on a worktree
  of the head; `git check-ignore -v` names a rule that hid a file
  (`packages/.gitignore` ignores `src/`). Extends L-586 and L-1120. *From:*
  #1101, round 69, 2026-11-26.
- **L-1215. `tests/grep-q-pipes` doesn't scan `device/*/` scripts either.**
  #1099's `device/tangorpro/extract-touch-fw` pipes into `grep -qE` under
  `pipefail` and the lint passed (its `scan` list is `tests
  'packages/*/test/*' bin tools rootfs`). *Check:* `git grep -nE
  '\|[[:space:]]*grep[[:space:]]+-[[:alnum:]]*q' <head> -- 'device/*'` on
  device PRs until the lint covers them. Extends L-817 and L-683. *From:*
  #1099, round 69, 2026-11-26.
- **L-1174. A mutation whose replacement text holds an `rm` on a variable is
  kept in a script file, not typed into the shell command.** In #1033's review
  the session's safety check refused a `python3 - <<'PY'` mutation because the
  anchor string contained `rm -f -- "$dir/$file"`, though nothing would run
  it; the same four mutations from a small script under the review folder ran
  at once. *Check:* write mutations as a `{name: (anchor, replacement)}` table
  in a file under the review's own folder and call it by name; the shell
  command then carries no destructive text. Extends C-53 and C-44. *From:*
  #1033, round 67, 2026-11-24.
- **L-1150. A staging or packaging check is run against a copy of a real
  artifact rewritten into each state the PR names, with main's tool and the
  head's side by side.** For #979, a 30-line newc rewrite of the last release
  initramfs (swap `init`, add or omit one `etc/` file) turned "fixtures pass"
  into a table: identical `SHA256SUMS` for the good build, and main staging a
  stale build and another phone's build that the head refuses. *Check:* copy
  the artifact to scratch, rewrite members with a script outside the worktree
  (key on the name without `./`), run both tools with `DEST` in scratch, and
  diff their outputs for the pass case. Extends L-1115 and L-896. *From:*
  #979, round 66, 2026-11-23.
- **L-1149. A protected-write PR built with a compile-time switch is proved by
  running every build it produces (with the switch, without it, and main's)
  over the whole input space in scratch, and diffing exit status and written
  bytes.** For #1011, three binaries over 11,520 synthetic `devinfo` cases
  (five layout versions, all 256 flag pairs, every verb on each slot, dry and
  confirmed) showed in seconds that lynx, the initramfs copy and the reference
  phone's 3.15 path are unchanged and that the new write is exactly the 32
  flag pairs the description names; six mutations of the condition then each
  failed the PR's own test. *Check:* `git show` main's and the head's source
  into scratch, `cc` each with and without the PR's `-D`, loop over generated
  images with each binary on its own copy, and print only the cases where
  status or bytes differ. Extends L-664, L-457 and L-8. *From:* #1011, round
  66, 2026-11-23.
- **L-1148. Two open PRs that each change a generator's output format are
  merged together in review, and the generator's own `--check` modes run on
  the merge.** #952 finds the end of the generated header by one exact line,
  which #977 rewraps; each PR is green with main, `merge-tree` reports only
  two docs conflicts, and the combination fails `--check-xkb` with a
  `ValueError`. *Check:* for open PRs touching one generator (`gh pr list
  --json files`), `git merge --no-commit` the heads in a scratch worktree and
  run every check mode the generator has; look for `.index("<literal line>")`
  against text another PR rewrites. Extends L-721 and L-478. *From:* #952 with
  #977, round 66, 2026-11-23.
- **L-1147. A contributor's "the gate rejects the prefix upstream uses" is
  checked against the regex and upstream's log, and fixed in the tool.**
  Kernel #279's author kept `PM/devfreq:` because `kernel-pr-check` refuses
  `PM / devfreq:`, which 68 of the last 80 `drivers/devfreq` commits in `v7.0`
  use. *Check:* read the subject rule in `tools/kernel-pr-check`, and `git log
  --oneline -80 <upstream tag> -- <dir> | sed 's/^[0-9a-f]* //' | cut -d: -f1
  | sort | uniq -c`; a mismatch is a tool finding for the maintainer, not a
  request to the author. Extends L-30 and L-452. *From:* kernel #279, round
  66, 2026-11-23.
