<!-- SPDX-License-Identifier: MIT -->
# gta4xlveu (Galaxy Tab S6 Lite 2022) port and PR tracking

Living tracker for the SM-P613 port, so work can be picked up from any machine.
It records what is built, what is pushed, what is still open, and which pull
request each change belongs to. Details and hardware evidence stay in
[NOTES.md](NOTES.md) and [PORT-PLAN.md](PORT-PLAN.md).

Last updated: 2026-12-28.

## Branches and build commands

| Where | Branch | Purpose |
| --- | --- | --- |
| `hashmap0x01/omamobile` (fork of `omamobile/omamobile`) | `gta4xlveu-device-package` | Device package, device docs, `device/gta4xlveu/kernel.config` |
| `hashmap0x01/linux-omamobile` (fork of `omamobile/linux-omamobile`) | `gta4xlveu-bringup` | Integration branch: all board patches, port fixes, S Pen and camera DT nodes, GC5035 and CAMNOC reset. Contains one aggregated fix commit; split it per topic before opening upstream PRs. |

```sh
cd omamobile
packages/omamobile-device-gta4xlveu/test/all
tools/pr-check origin/main HEAD
tools/build-packages --local gta4xlveu packages/omamobile-device-gta4xlveu

DEVICE=gta4xlveu KERNEL_OUT=$PWD/../out-gta4xlveu bin/omamobile kernel
# output: ../out-gta4xlveu/arch/arm64/boot/Image.gz,
#         ../out-gta4xlveu/arch/arm64/boot/dts/qcom/sm7125-samsung-gta4xlve.dtb
```

On the laptop the kernel worktree is `linux-omamobile` checked out at
`gta4xlveu-bringup`; the kernel build needs `device/gta4xlveu/kernel.config`.
`tools/build-packages --local` needs `bsdtar` (a user-local copy works) and
`qemu-aarch64` binfmt.

## Status at a glance

| Stage | State | Notes |
| --- | --- | --- |
| M0 descriptor, notes, plan | done, pushed | branch `gta4xlveu-device-package` |
| M1 first light, USB, SSH, read-only storage | done on out-of-tree kernel | needs re-check on the in-tree kernel |
| M2 root on `userdata` | done with tablet's own guard | shared guard not ported; **current tablet state is stock Android 14 with bootloader locked (`flash.locked=1`), so hardware testing is blocked until a test device is available** |
| M3 display, GPU, touch, shell | done on out-of-tree kernel | re-check on the in-tree kernel (needs test device) |
| M4 Wi-Fi, Bluetooth, speakers, mic, S Pen, front camera | done on out-of-tree kernel | S Pen and front camera DT nodes are now in the DTS; hardware re-check needs test device |
| M5 board DTS and drivers in `linux-omamobile` | **split into topic branches, pushed** | All K1-K8 branches pushed to `hashmap0x01/linux-omamobile`; integration `gta4xlveu-bringup` builds cleanly. No upstream PR open yet: human sign-offs and per-branch builds pending |
| M6 `omamobile-device-gta4xlveu` package | **PR open** | Branch rebased on `upstream/main` (`8b1a7e0a`); package `0.2.11-1` built and signed locally; PR [#1720](https://github.com/omamobile/omamobile/pull/1720) open |
| M7 §3.1 entry, shared guard, install path | **blocked** | see below |
| M8 charging, suspend, headset, rear camera, sensors | not started | see below |

## Test builds available for hardware owners

- **Test artifact (2026-12-29):** fork pre-release
  [gta4xlveu-test-2026.12.29](https://github.com/hashmap0x01/linux-omamobile/releases/tag/gta4xlveu-test-2026.12.29)
  (`Image.gz`, board DTB, modules, configs, `SHA256SUMS`, `BUILD-INFO.txt`);
  source commit `592ebb44a410`, release
  `7.3.0-rc6-omamobile-push1-g592ebb44a410`. Test-only, not upstream, no
  firmware/template/ramdisk shipped.
- **Runbook:** [TESTING.md](TESTING.md) — verification, module install,
  boot-image repack with the tester's own template, test matrix, stop
  conditions, rollback and reporting. Maintainer permission for test boots is
  still required before the boot write.
- **Offline guard prep:** `tests/storage-guard` now covers the single-slot
  `UFS_RW=userdata` case (no slot suffix: only `userdata` writable, `/dev/sda`
  removed, boot partitions read-only).
- **M7 draft:** [M7-ENTRY-DRAFT.md](M7-ENTRY-DRAFT.md) has the proposed §3.1
  entry, shared-guard `userdata`-only position, no-USB-host initramfs policy
  and open questions for the maintainer.

## Cross-check (2026-12-28)

- Main-repo branch rebased onto `upstream/main` (`076dd8cf`), package suites
  (`tests/packages omamobile-device-gta4xlveu`) and `tools/pr-check` pass;
  PR [#1720](https://github.com/omamobile/omamobile/pull/1720) is a draft and
  mergeable. It touches no `AGENTS.md`/`CONTRIBUTING.md` files.
- Open PR [#1725](https://github.com/omamobile/omamobile/pull/1725) overlaps
  only in `NOTES.md`/`PORT-PLAN.md` status lines; no changes are duplicated and
  this branch will be rebased/reconciled after #1725 lands.
- Kernel PR #502-#507 titles and bodies were filled in with their contents,
  dependencies, tested evidence and sign-off status; #500/#501 already had
  them.
- No duplicate commits across K1-K8; the only shared file is
  `arch/arm64/boot/dts/qcom/sc7180.dtsi` (K2 GPU OPP vs K5 audio nodes,
  different hunks). Merge simulation of K1-K8 in order is conflict-free and
  produces a tree identical to `gta4xlveu-bringup`.
- `tools/pr-check` passes for the main-repo branch; `kernel-pr-check` passes
  policy/checkpatch for every topic branch. Missing matching author/owner
  `Signed-off-by` lines remain on the open PRs listed above and are the only
  rule blockers left.
- Coordination on [issue #1624](https://github.com/omamobile/omamobile/issues/1624):
  `sivanalluri1` (original gta4xlveu bring-up author) reported the completed
  backup/firmware in #1725 and flagged our #1720/#500-#507 PRs to the
  maintainer; the maintainer's earlier review said the destination of the
  SM7125 kernel work is not decided yet. Replied on the issue (comment
  8173572709) to coordinate, credit their `omarchy-mobile` work, and ask
  `@derekross` where SM7125 kernel work should live; no further PRs will be
  opened until the maintainer steers. PR bodies #500-#507 and #1720 now carry
  the credit line. `sivanalluri1` is asking the missing authors for sign-offs.

## Hardware use policy (2026-12-28)

The owner's daily-driver tablet stays on stock Samsung Android (bootloader
locked). It is not to be unlocked or flashed until **all** of these exist and
are tested on a separate test device: a managed charging policy
([CHARGING-PLAN.md](CHARGING-PLAN.md)), suspend/wake ([SUSPEND-PLAN.md](SUSPEND-PLAN.md))
and a rehearsed install/rollback path ([REINSTALL-RUNBOOK.md](REINSTALL-RUNBOOK.md),
§3.1 entry and shared guard). No hardware test may run on the daily driver
before then.

## Pull requests to open

Status values: **drafted** (local commit exists), **pushed** (on the fork
branch), **open** (PR submitted), **merged**, **blocked**.

### `omamobile/omamobile`

| ID | Topic | Changes | Status | Notes / next step |
| --- | --- | --- | --- | --- |
| O1 | Device package + docs + kernel config | `packages/omamobile-device-gta4xlveu/`, `docs/DEVICES.md`, `device/gta4xlveu/PORT-PLAN.md`, `device/gta4xlveu/kernel.config` | pushed on `gta4xlveu-device-package` | Wait for M5 kernel PR before proposing upstream. Re-run package tests and `tools/pr-check`. |
| O2 | PR tracking + plan status | this file and plan checkboxes | local | Include in O1 or its own docs commit. |
| O3 | `CONTRIBUTING.md` §3.1 single-slot entry | boot partition(s), button sequences, backup and restore, §3.1 rules | **blocked** | Needs maintainer agreement and the safety checklist below. |
| O4 | Shared storage guard + initramfs for single-slot UFS | `initramfs/init`, guard allowlist, rescue policy | not started | Depends on O3 and M5. |

### `omamobile/linux-omamobile`

The integration branch has all of these together. Before opening PRs, split the
single aggregated fix commit (on top of the 25 board patches) into the topic
rows below, keeping original authors and adding human `Signed-off-by` lines
only where the author/owner signs off. Run `tools/kernel-pr-check --build`.

| ID | Topic | Rough contents | Status | Depends on |
| --- | --- | --- | --- | --- |
| K1 | SC7180/SM7125 platform plumbing | `pd-mapper` CDSP domain + SM7125, `tzmem` SM7125 disable, backlight `qcom-wled` OVP IRQ fix (upstream Linux 7.4 backport `b32a8c32fea3`), `hci_qca` memdump/keep-awake fix + `swctrl-gpios` binding, `gpi` DMA fix, `qrtr` HELLO ordering | pushed as `gta4xlveu-k1-platform` (8 commits, head `84ccc2622`); **PR [#505](https://github.com/omamobile/linux-omamobile/pull/505) open** | none. Checkpatch and policy pass; only the pd-mapper SM7125 commit still needs Vitalii Skorkin's sign-off email aligned |
| K2 | A618 GPU | speedbin `0x9f`, ZAP firmware name, `hwcg`, `sc7180` GPU speed bin | pushed as `gta4xlveu-k2-gpu` (4 commits, head `be2dd60d7`); **PR [#500](https://github.com/omamobile/linux-omamobile/pull/500) open** | none. All commits signed by their authors; checkpatch/policy pass; `--build` check pending |
| K3 | Display | BOE TV104WUM + DCS backlight in `panel-himax-hx83102`, `isl98608` regulator (board DT changes are in K8) | pushed as `gta4xlveu-k3-display` (2 commits, head `8171107c3`); **PR [#501](https://github.com/omamobile/linux-omamobile/pull/501) open** | none. All commits signed by their authors; checkpatch/policy pass |
| K4 | Touch + S Pen | himax SPI transport / `hx83102e`, Samsung 80-byte report fix + binding, Wacom W9021 support + binding (board DT in K8) | pushed as `gta4xlveu-k4-touch-spen` (3 commits, head `b760fecb8`); **PR [#506](https://github.com/omamobile/linux-omamobile/pull/506) open** | K3. Checkpatch/policy pass; all commits signed |
| K5 | Audio | `sc7180` CDSP/GPI/ADSP/sound nodes, `sm8250` MI2S clock/frame-layout fixes, `tas2562` shutdown GPIO deferral + binding, SC7180 LPASS pinctrl/CDSP PAS bindings | pushed as `gta4xlveu-k5-audio` (9 commits, head `f8d58150c`); **PR [#504](https://github.com/omamobile/linux-omamobile/pull/504) open** | K1. Checkpatch/policy pass; 2 commits still need Viktor Zaritskyi's sign-off |
| K6 | Front camera | CAMSS SC7180/SM7125, `camcc-sc7180` CAMNOC reset, `gc5035` sensor driver + bindings, camera DT in K8 | pushed as `gta4xlveu-k6-camera` (4 commits, head `c10f03bc4`); **PR [#503](https://github.com/omamobile/linux-omamobile/pull/503) open** | K1, K3. Bindings validated with `dt-validate`; checkpatch/policy pass; all 4 commits signed |
| K7 | Battery and charger telemetry | SM5714 fuel gauge/charger driver, read-only diagnostic profile, ADC thermistor channel + binding, units/capacity fix (board battery DT in K8) | pushed as `gta4xlveu-k7-battery-charger` (4 commits, head `b6ffad62c`); **PR [#502](https://github.com/omamobile/linux-omamobile/pull/502) open** | K1. **Charging policy not included**; 1 commit still needs map220v's sign-off |
| K8 | SM7125 Samsung board DTS | `sm7125-samsung-common.dtsi`, `gta4xlve.dts` (incl. S Pen, camera, battery, panel/USB tweaks), a52q/a72q DTS, qcom board binding | pushed as `gta4xlveu-k8-board-dts` (7 commits, head `f1ea4ef1e`); **PR [#507](https://github.com/omamobile/linux-omamobile/pull/507) open** | K1-K7, merge last. The SC7180 `sc7180.dtsi` hunks stay in K2/K5 so this branch merges cleanly after them; 2 commits still need matching author sign-offs |

All eight PRs are open and mergeable as of 2026-12-28:
K1 [#505](https://github.com/omamobile/linux-omamobile/pull/505),
K2 [#500](https://github.com/omamobile/linux-omamobile/pull/500),
K3 [#501](https://github.com/omamobile/linux-omamobile/pull/501),
K4 [#506](https://github.com/omamobile/linux-omamobile/pull/506),
K5 [#504](https://github.com/omamobile/linux-omamobile/pull/504),
K6 [#503](https://github.com/omamobile/linux-omamobile/pull/503),
K7 [#502](https://github.com/omamobile/linux-omamobile/pull/502),
K8 [#507](https://github.com/omamobile/linux-omamobile/pull/507).
**None is merged into `omamobile/linux-omamobile` yet** (upstream `omamobile`
is now `0ae2eef90`; no gta4xlveu commits are in it yet), and none has CI
results or review comments yet. All eight topic branches were rebased onto
`0ae2eef90` on 2027-01-01 and force-pushed; the merge simulation is still
conflict-free and produces a tree identical to the build-tested
`gta4xlveu-bringup` tree. Missing sign-offs on the open PRs are listed in the
table above and in the sign-off section below; per-branch `--build` checks are
pending.

## Sign-offs to collect

`AGENTS.md` forbids an AI agent from adding `Signed-off-by`; each line must be
added by the named human. The owner's `Signed-off-by` lines were added and pushed on 2026-12-28
(PR heads updated); the remaining entries need the listed external author (or
the author can confirm a sign-off line already present under another address). Run from a clean worktree of `linux-omamobile`:

```sh
# add the owner's sign-off to commits the owner authored (or as submitter)
git switch <branch>
git rebase --signoff 7ac3b99b3
# then check and force-push with lease:
tools/kernel-pr-check -C ../linux-omamobile origin/omamobile HEAD   # run from omamobile/
git push --force-with-lease origin <branch>
```

| Branch | Author missing a matching `Signed-off-by` | Commits |
| --- | --- | --- |
| `gta4xlveu-k1-platform` | Vitalii Skorkin (pd-mapper: has sign-off under another address; align with author) | 1 |
| `gta4xlveu-k2-gpu` | none (all signed by authors) | 0 |
| `gta4xlveu-k3-display` | none (all signed by authors) | 0 |
| `gta4xlveu-k4-touch-spen` | none — complete | 0 |
| `gta4xlveu-k5-audio` | Viktor Zaritskyi (two SM8250 MI2S commits) | 2 |
| `gta4xlveu-k6-camera` | none — complete | 0 |
| `gta4xlveu-k7-battery-charger` | map220v (SM5714 driver) | 1 |
| `gta4xlveu-k8-board-dts` | map220v (SM7125/a52q/a72q DTS), Viktor Zaritskyi (gta4xlve base DTS) | 2 |

Suggested message to send an author for a commit they wrote in the
`gta4xlve-pmos` series (Viktor Zaritskyi, map220v, Joel Selvaraj, Vitalii
Skorkin): ask them to reply on the PR with `Signed-off-by: Name <email>` for the
named commit subject, or to push that sign-off to the branch.

## What to build next / what not to build yet

### Next (do in this order)

- [x] Finish the kernel build with the S Pen and camera DT nodes;
  `sm7125-samsung-gta4xlve.dtb` rebuilt cleanly and `CONFIG_VIDEO_GC5035`,
  `CONFIG_I2C_QCOM_CCI`, `CONFIG_VIDEO_QCOM_CAMSS`, `CONFIG_DRM_PANEL_HIMAX_HX83102`
  and `CONFIG_SND_SOC_WCD938X` are built in.
- [x] Run `dt-validate` on `sm7125-samsung-gta4xlve.dtb` against the new
  `galaxycore,gc5035` and `qcom,sc7180-camss` bindings: zero errors. The
  GC5035 example binding compiles and validates. (`dt_binding_check` was run
  with a local `dtschema` venv; the container has no `dt-schema`.)
- [x] Commit the S Pen/camera/binding/CAMNOC additions to `linux-omamobile` on
  `gta4xlveu-bringup` and push (`592ebb44a`, 30 commits total).
- [x] Commit this tracker and the plan status to `gta4xlveu-device-package` and push.
- [x] Split K1-K8 into topic branches and push them to the fork:
  `gta4xlveu-k1-platform`, `gta4xlveu-k2-gpu`, `gta4xlveu-k3-display`,
  `gta4xlveu-k4-touch-spen`, `gta4xlveu-k5-audio`, `gta4xlveu-k6-camera`,
  `gta4xlveu-k7-battery-charger`, `gta4xlveu-k8-board-dts`.
- [x] Fix the `qcom-wled` trailing whitespace on
  `gta4xlveu-k1-platform`; checkpatch and policy now pass on K1.
- [x] Request review on the two complete PRs: comments posted on
  [#500](https://github.com/omamobile/linux-omamobile/pull/500) and
  [#501](https://github.com/omamobile/linux-omamobile/pull/501).
- [x] Build and publish a test-only artifact for hardware owners:
  [gta4xlveu-test-2026.12.29](https://github.com/hashmap0x01/linux-omamobile/releases/tag/gta4xlveu-test-2026.12.29),
  with [TESTING.md](TESTING.md) and `SHA256SUMS`.
- [x] Add the single-slot `userdata`-only storage-guard case to
  `tests/storage-guard`; it passes.
- [x] Draft the proposed §3.1 entry and no-USB-host policy in
  [M7-ENTRY-DRAFT.md](M7-ENTRY-DRAFT.md) (not added to CONTRIBUTING.md).
- [ ] Share the artifact/runbook with `sivanalluri1` (via #1624/PR comments)
  once they confirm they can test; hardware writes still wait for the
  maintainer's go-ahead.
- [x] Open the main-repo PR:
  [#1720](https://github.com/omamobile/omamobile/pull/1720)
  (`hashmap0x01:gta4xlveu-device-package` → `main`).
- [ ] Rebase the main-repo PR onto `upstream/main` again after
  [#1725](https://github.com/omamobile/omamobile/pull/1725) lands (it updates
  the same `NOTES.md`/`PORT-PLAN.md` status lines) and reconcile instead of
  duplicating them.
- [ ] Obtain the human `Signed-off-by` lines on K1, K4-K8 (and the owner's
  sign-off where the original authors cannot provide it); see the sign-off
  table above. Then open their PRs in dependency order: K1, K4/K6, K5, K7,
  and K8 last (K1-K8 merge cleanly in order into the same tree as
  `gta4xlveu-bringup`).
- [ ] Run `tools/kernel-pr-check --build` per topic branch once the sign-offs
  are in (the combined `gta4xlveu-bringup` tree already builds cleanly).
- [x] Make `SND_SOC_SM8250` built in: disable `SND_SOC_QDSP6_USB` so
  `SND_SOC_QCOM_OFFLOAD_UTILS` stays off; final rebuild exited 0 and the
  config reads `=y` (release `7.3.0-rc6-omamobile-push1-g592ebb44a410`).
- [ ] Hardware testing is blocked: the tablet reachable at `giant:45789` is
  stock Samsung Android 14 with the bootloader locked (`ro.boot.flash.locked=1`,
  verified boot green), not Omamobile. Do not unlock/wipe while it is the daily
  driver; wait for a test device.
- [ ] Install the built device package on the tablet and run `tools/phone-smoke`
  (read-only) to verify the package on hardware.
- [ ] Complete the three safety prerequisites below before any M7 work.

### Safety prerequisites for M7 (do not skip, do not automate)

- [ ] Copy the four missing partitions (`sdc1`, `sdc2`, `sdd3`, `sde36`) to the
  offline backup and verify both reads.
- [ ] Re-download and verify the stock firmware for `P613XXS8CYE1`, write down
  the step-by-step restore and rehearse it.
- [ ] Decide and record the install route (Heimdall/Download Mode vs fastboot),
  writable boot partitions (`boot`; `dtbo` open question), button sequences,
  and the initramfs no-USB-host rescue policy. Get the maintainer's agreement
  on the `CONTRIBUTING.md` §3.1 entry before enabling writes.

### Not started / do not claim yet

- [ ] **Charging policy:** needs register-source verification and attended
  hardware tests before any write path is added; see
  [CHARGING-PLAN.md](CHARGING-PLAN.md). Do not enable charge-control writes
  remotely or without a test device.
- [ ] **Suspend:** needs an attended s2idle gate series on a test device; see
  [SUSPEND-PLAN.md](SUSPEND-PLAN.md). The package keeps suspend off.
- [ ] **Install/rollback:** complete the safety prerequisites below, write the
  §3.1 entry with the maintainer, port the shared guard and rehearse the
  restore on a test device; see [REINSTALL-RUNBOOK.md](REINSTALL-RUNBOOK.md).
- [ ] Rear camera (Samsung S5K4HA).
- [ ] Headset jack and headphone detection.
- [ ] Suspend (currently disabled by the device package), sensors/rotation,
  buttons (`gpio-keys` presses not recorded), 24-bit speaker audio, GNSS, microSD,
  USB host, palm rejection, long-session stability.
- [ ] USB link idle-drop fix beyond the package's keepalive.

### Explicitly out of scope for now

- Shared storage guard/installer integration until §3.1 is agreed.
- Any change to `persist`, `efs`, `sec_efs`, `modemst*`, `fsg`, `fsc`, `param`,
  `steady`, `persistent`, `devinfo`, `vbmeta*`, or LUNs `sdb`-`sdf`.
- Flashing or writing to the tablet in automated tooling.

### Main-repo PR (`omamobile/omamobile`)

- **Open PR:** [#1720](https://github.com/omamobile/omamobile/pull/1720),
  `hashmap0x01:gta4xlveu-device-package` → `main`.
- Branch rebased onto `upstream/main` (`076dd8cf`) at `8b1a7e0a` on 2026-12-28;
  mergeable, package tests and `tools/pr-check upstream/main HEAD` pass.
- Title: `omamobile-device-gta4xlveu: add the SM-P613 device package`.
- Contents: `packages/omamobile-device-gta4xlveu` (0.2.11-1), `device/gta4xlveu/`
  (`device.conf`, `kernel.config`, `NOTES.md`, `PORT-PLAN.md`,
  `PR-TRACKING.md`, `CHARGING-PLAN.md`, `SUSPEND-PLAN.md`,
  `REINSTALL-RUNBOOK.md`), `docs/DEVICES.md` row.
- The package is settings-only (no firmware/keys); board DTS/drivers are in the
  `linux-omamobile` gta4xlveu topic PRs; single-slot `ram-only` until a §3.1
  entry and shared guard land; hardware validation waits for a test device.
- Keep `BOOT_METHOD=ram-only` and `BOOT_IMAGES=""` until the §3.1 entry is
  agreed; do not include the kernel source in this repo.
- **Overlap to watch:** open PR
  [#1725](https://github.com/omamobile/omamobile/pull/1725) by `sivanalluri1`
  updates `device/gta4xlveu/NOTES.md` and `PORT-PLAN.md` with the completed
  backup and re-downloaded stock firmware. It is not merged yet; after it lands,
  rebase and reconcile the status lines instead of duplicating its changes.

## How to pick this up from another machine

1. Clone both forks: `hashmap0x01/omamobile` at `gta4xlveu-device-package` and
   `hashmap0x01/linux-omamobile` at `gta4xlveu-bringup`.
2. Read `device/gta4xlveu/NOTES.md` and `PORT-PLAN.md` first; they carry the
   hardware evidence and the safety rules.
3. Build the kernel with `DEVICE=gta4xlveu KERNEL_OUT=... bin/omamobile kernel`
   after placing `omamobile` alongside `linux-omamobile` and setting
   `KERNEL_DIR` in `omamobile.local.conf`.
4. Update this file when a PR opens, merges, is split, or a blocker changes.
