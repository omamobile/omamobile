<!-- SPDX-License-Identifier: MIT -->
# Review lessons: The gates themselves (part 4 of 4)

Part of [the review lessons](../LESSONS.md), which says how they are used and how they grow.

- **L-638. `kernel-pr-check`'s base device-tree build races with itself.** It
  passes every board as an explicit `.dtb` target to one `make -j`, and the
  top-level `%.dtb` rule starts one sub-make per target in the same
  directory, so they race on the directory's `.cmd` files; a "base's device
  trees don't all build" note that names a `.cmd` file and "missing separator"
  is that race, not the base (kernel #220, base `1a9d1d4e9289`,
  `sc8280xp-microsoft-arcata.dtb.cmd:43`). *Check:* the named `.cmd` file is
  complete afterwards, and the same base set builds with `-j1` or as one `make
  $(build)=arch/arm64/boot/dts/<dir>` call; the tool could build the base and
  head lists through a single sub-make. Extends L-30 and L-102. *From:* kernel
  #220, round 46, 2026-11-09.
- **L-639. A new `depends` on a virtual name is checked for its `provides`.**
  #533 added `'omamobile-notification-snapshot>=1'`, and the only provider was
  a commit on the contributor's fork, stacked on an unmerged PR, at a package
  version main had already shipped; CI is green because nothing installs the
  package. *Check:* for every added `depends` or `makedepends` entry that isn't
  an Arch or Omarchy package name, `git grep -n "provides=.*<name>"
  origin/main` and each open PR head; if it isn't on main, put the providing
  PR first in the merge order and check its version against main. Extends
  L-12 and L-426. *From:* #533, round 46, 2026-11-09.
- **L-640. A package bump is checked for version strings the package's own
  code prints.** #536 bumped omamobile-remote to 0.1.2 and the guide's install
  line, but the script's `version` command still printed 0.1.1 (#513 had
  bumped both). *Check:* on every version bump, `git grep -n -F '<old
  version>' <head> -- packages/<p> docs/`, and ask for a test that ties any
  printed version to the `version` file. Extends L-12 and L-263. *From:* #536,
  round 46, 2026-11-09.
