# omatel

`omatel-agent`, the background service behind Omamobile's Phone
([packages/omaphone](../omaphone)) and Messages
([packages/omamessages](../omamessages)) apps
([TELEPHONY-APPS-PLAN](../../docs/TELEPHONY-APPS-PLAN.md) T6/T7, §10.1b).
It rings for calls, writes the call log, stores incoming SMS and raises
notifications, and serves `org.omamobile.Phone1` and
`org.omamobile.Messages1`. It comes from the
[omatel](https://github.com/omamobile/omatel) repository
(GPL-3.0-or-later), which also holds the crates the apps share. This
package builds a pinned release from it.

- **Up to 0.1.1** this one PKGBUILD built all three packages. **Since 0.2.0**
  the apps have repositories and PKGBUILDs of their own. The package names
  stay the same, so a plain upgrade replaces the 0.1.1 packages.
- `omamobile-apps` depends on `omaphone` and `omamessages` since 0.2.1, and
  they pull this package in. Without ModemManager's API on the system bus
  (no modem stack installed, as in the first release's image) the agent
  waits for the name without polling and reports `ModemState` "no-modem";
  a dial is refused with `NoModem` and a sent SMS is marked failed.
- The agent's user unit ships disabled, and that is the design: D-Bus
  activation starts it when Phone or Messages opens. 0.2.4-2 changes only
  the install message, which used to tell users to enable it.
- **0.2.4-3 (dodge)** carries one patch, `0001-agent-calls-over-IMS-through-imsd.patch`:
  the agent also follows `imsd` (`net.catcrafts.IMS1`) and places a call
  over IMS while imsd is registered, through ModemManager otherwise; IMS
  calls ring, are answered, declined and hung up as modem calls are
  ([ADR 0001](../../docs/adr/0001-ims-call-backend.md)). Without imsd
  nothing changes; `OMATEL_IMS=0` turns it off. The patch is the omatel
  commit of the same name; it goes away once omatel releases it.
- **0.2.4-4 (dodge)** adds `0002-agent-call-profile-without-callaudiod.patch`:
  where callaudiod doesn't run and `OMATEL_CALL_PROFILE` names a card
  profile, a call (IMS or modem) switches the card to it with `pactl` once
  active and puts the replaced profile back after the last call, also
  after imsd goes away or the agent restarts
  ([ADR 0002](../../docs/adr/0002-dodge-call-audio-profile.md)). Unset, as
  everywhere but dodge with `device/dodge/ims` installed, nothing changes.
  Volumes are not touched.
- **0.2.4-5 (dodge)** adds `0003-agent-call-profile-on-answer-and-dial.patch`:
  the switch happens when a call is answered or dialled, before imsd
  starts its player and recorder; switching on the active state raced
  them and the first phone test call was silent. Confirmed on the phone
  the same day: one incoming IMS call was two-way from the start
  (ADR 0002). On dodge with `device/dodge/ims`, this **works** (TDC,
  2026-12-04: VoLTE out/in/reject, AMR-WB, automatic earpiece switching,
  the microphone released, boots and registers unattended on slot B;
  ADR 0001 and 0002). Known gaps: speakerphone and mute need callaudiod;
  CSFB fallback, a modem call with audio and a mid-call agent restart
  are not tested on the phone.

**Emergency calls are not supported.** The agent refuses emergency numbers
until the plan's §3.3 tests pass.

## Releases

1. Tag the release `vX.Y.Z` in omatel and push the tag.
2. Set `pkgver` here.
3. Put the sha256 of GitHub's tarball in `sha256sums`:
   `curl -sL https://github.com/omamobile/omatel/archive/refs/tags/vX.Y.Z.tar.gz | sha256sum`.
4. Run `tools/build-packages packages/omatel`.

The apps pin omatel's crates to a tag in their `Cargo.lock`, so a release
that changes a crate's API is tagged here first, then picked up by the
apps.

## Build

- `tools/build-packages packages/omatel` builds under qemu-user (0.1.0,
  with both apps, took 34 minutes; the agent alone takes less).
- While developing, cross-compile with omatel's `bin/cross package`.
- `check()` runs the D-Bus-free unit tests. The D-Bus, agent and chain
  tests run on the laptop with omatel's `scripts/check.sh` and
  `scripts/chain-test.sh`.
