<!-- SPDX-License-Identifier: MIT -->
# ADR 0001: calls over IMS through imsd, as a backend of omatel-agent

- Status: **works** (dodge, TDC, 2026-12-04)
- Tested: on 2026-12-04, on TDC's network (Denmark):
  - VoLTE outgoing from Phone, incoming answered, and incoming rejected
    (the caller heard busy), all over IMS with AMR-WB, each logged, the
    microphone released within a second of each call's end (imsd 1.2.5-4
    and omatel-agent 0.2.4-3, IPsec-capable RAM boot, imsd started by
    hand).
  - Automatic earpiece switching with omatel-agent 0.2.4-5: on answer the
    card switches to `HiFi (Earpiece, Mic)` before imsd starts its media,
    and the previous profile is restored after hang-up
    ([ADR 0002](0002-dodge-call-audio-profile.md)).
  - The boot path (`device/dodge/ims`) came up unattended on slot B with
    an installed IPsec kernel: the modem online at 31 s, the IMS PDN and
    imsd at 51 s, registered at 52 s, the agent attached, no unit failed.
- Known gaps: speakerphone and mute still need callaudiod (`AudioRouting`
  is false on dodge). The modem fallback (CSFB), a modem call with audio,
  and a mid-call agent restart are not tested on the phone.
- Scope: the OnePlus 13 (dodge) and any phone whose ModemManager modem has no
  IMS voice of its own; nothing changes where there is no imsd.

## Context

On dodge the modem runs under the real ModemManager (QMI), which carries
data and SMS but gives no VoLTE: its Voice API places circuit-switched
calls only, and on an LTE-only network that means CSFB or nothing. `imsd`, a
userspace IMS client, registered on this phone's network and carried a
two-way call on 2026-12-04 (an ipsec1 RAM boot, the `ims` bearer through
ModemManager). It serves calls on the system bus as `net.catcrafts.IMS1`.

What the repositories say:

- omatel's Phone app talks to `omatel-agent` only, through
  `org.omamobile.Phone1`; the agent is "the only one that talks to
  ModemManager", and its API "is the contract with the apps and with the
  shell" (omatel `docs/architecture.md:22-35`). An incoming call starts at
  ModemManager's `Voice.CallAdded` (`docs/architecture.md:81-97`).
- The agent "follows the modem through MM's API, through `omamobile-mmd`
  or the real ModemManager" (`docs/TELEPHONY-APPS-PLAN.md:599`).
- Where the modem has no ModemManager driver (the Pixels' Shannon modem),
  the answer was "make our modem look like ModemManager": `omamobile-mmd`
  owns `org.freedesktop.ModemManager1` (`docs/TELEPHONY-APPS-PLAN.md:21`),
  and the package `conflicts=(modemmanager)` (`:145`).
- imsd expects "a small translation daemon per desktop" that speaks the
  backend protocol its dialer already consumes (imsd `README.md:42-47`);
  `net.catcrafts.IMS1` is frozen, and "a new desktop needs a new
  translation daemon, not changes here" (`README.md:128-146`). Call control
  is polkit's `net.catcrafts.IMS1.Voice`, granted to the active local
  session and root (`README.md:65-66`).
- The dodge modem's boot order ends at ModemManager and the internet
  bearer (`device/dodge/modem/README.md:11-30`).

The docs say nothing about IMS on a modem that ModemManager drives, nor
about a second call source beside ModemManager: hence this record.

## Decision

`omatel-agent` gets a call backend seam. Each tracked call carries its
backend: `Modem` (a ModemManager call object, as before) or `Ims` (an imsd
call id). The agent:

- watches the bus name `net.catcrafts.IMS1` (it comes and goes; imsd
  restarts every 120 s after a failure). On attach it subscribes to
  `CallAdded`, `CallStateChanged`, `CallDeleted` and `RegistrationChanged`
  first, then reads `GetStatus` and `GetCalls`, so nothing is missed;
- dials over IMS while imsd says `registered`, and through ModemManager
  when imsd is absent, unregistered, or refuses the `Dial` (a D-Bus error:
  nothing went on the air). A call that fails after imsd took it is logged
  as failed, never redialled through the modem: a second call to the same
  person is not the agent's to make. Emergency numbers stay refused, as in
  0.2.4 (emergency calling isn't supported yet), and reach neither backend;
- turns imsd's `incoming` call into the same IncomingCall signal,
  notification, ringtone and call-log entries as a modem call; Answer is
  `Accept`, Decline and Hang up are `HangUp` (486 on a ringing call), DTMF
  is `SendDtmf`. Blocked callers are hung up at once as before;
- ends only the IMS calls when imsd goes away, and only the modem calls
  when the modem goes away.

`org.omamobile.Phone1` is unchanged and the Phone app knows nothing of the
backends: call ids stay opaque (`ims:<id>` beside the modem's paths).
`OMATEL_IMS=0` turns the seam off. The work goes to `omamobile/omatel`
rather than into `packages/omatel` patches (`crates/omatel-mm/src/ims.rs`,
`apps/omatel-agent/src/ims.rs`, `calls.rs`) and is tested on the desktop
against a mock imsd and the existing mock ModemManager
(`apps/omatel-agent/tests/ims.rs`).

At boot (`device/dodge/ims/`): `omamobile-ims-pdn.service` brings the `ims`
bearer up after `omamobile-modem-online` and ModemManager, and imsd's
drop-in orders imsd after it. Both need `/etc/omamobile/ims.enable` and
skip themselves on a kernel without ESP and `xfrm_user`. Nothing is
enabled by a package.

## Alternatives

1. **An imsd bridge that looks like ModemManager** (the `omamobile-mmd`
   pattern). On dodge the real ModemManager owns the bus name and the modem
   (data, SMS, the bearer imsd itself needs); a second owner can't coexist,
   and proxying all of ModemManager to add Voice is a far larger and
   riskier piece than the seam. Rejected.
2. **A separate translation daemon for Phone1** (imsd's own pattern:
   `imsd-dialerd`, `imsd-ofonod`). `org.omamobile.Phone1` belongs to
   `omatel-agent`, which also owns the call log, blocking, the ringtone and
   the notifications; a second owner would duplicate all of it, and the
   agent would still have to choose the domain for an outgoing call.
   Rejected; the seam is that translation, inside the agent.
3. **imsd-ofonod or a ModemManager plugin.** omatel speaks neither oFono
   nor an MM plugin ABI. Rejected.
4. **IMS in the Phone app.** Against `docs/architecture.md:22-35` (the apps
   talk to the agent only). Rejected.

## Consequences

- A phone with imsd registered places and takes VoLTE calls in Phone with
  no app change; without imsd the agent is as before.
- The agent needs the polkit grant for `net.catcrafts.IMS1.Voice`, which
  the active local session has; an ssh session can't place IMS calls
  (testing over ssh uses root and `busctl`).
- Call audio: imsd plays and records PipeWire's defaults; omatel-agent
  switches the card to the earpiece profile during a call
  ([ADR 0002](0002-dodge-call-audio-profile.md); works, TDC 2026-12-04).
  Speakerphone and mute still need callaudiod.
- SMS over IMS (`net.catcrafts.IMS1.Messaging`) is out of scope here.
