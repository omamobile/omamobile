<!-- SPDX-License-Identifier: MIT -->
# ADR 0002: call audio on dodge, the card's earpiece profile switched by omatel-agent

- Status: **works** (dodge, TDC, 2026-12-04). With omatel-agent 0.2.4-5,
  one incoming IMS call answered in Phone was two-way from the start: the
  profile switched to `HiFi (Earpiece, Mic)` at 14:17:23.255, 141 ms
  before `pw-record`/`pw-play` spawned, amps 703/0 Receiver,
  `rx_played=164` `tx_mic=468` `qdrop=0`, then restored to
  `HiFi (Mic, Speaker)` with the saved profile removed. Earlier the same
  day, 0.2.4-4 already switched and restored on two incoming calls, but
  the first was silent (the switch raced imsd's media start; 0.2.4-5
  fixes that). VoLTE out/in/reject, AMR-WB, the microphone released, and
  an unattended register on slot B are in [ADR 0001](0001-ims-call-backend.md).
- Known gaps: speakerphone and mute still need callaudiod. A modem call
  with audio and a mid-call agent restart are not tested on the phone.
- Scope: dodge with `device/dodge/ims` installed; any phone whose card has
  no Voice Call profile and that sets `OMATEL_CALL_PROFILE`. Nothing
  changes where callaudiod runs or the variable is unset.
- Extends [ADR 0001](0001-ims-call-backend.md), whose open consequence was
  that nothing routes call audio on dodge.

## Context

A call on dodge was heard and answered only after `HiFi (Earpiece, Mic)`
was chosen by hand (ADR 0001, "Tested"). The card has no Voice Call verb:
its UCM has one `HiFi` verb whose devices PipeWire turns into separate
profiles, `HiFi (Mic, Speaker)` (the default) and `HiFi (Earpiece, Mic)`
(`device/dodge/audio/ucm2/OnePlus/dodge/HiFi.conf:188-215`). The earpiece
device's own enable sequence sets the top amp to the cap the speaker uses
(Left Amp Volume 703, attenuation 320) and silences the bottom amp
(`HiFi.conf:23-28`, `:199-203`). imsd's media helper plays and records
PipeWire's defaults, so the active profile decides where an IMS call is
heard; for a modem call the DSP path needs the same mixer state.

What the documents name for routing:

- omatel: the agent talks to callaudiod "(route, mute)"
  (omatel v0.2.4 `docs/architecture.md:15`); "the agent then switches
  callaudiod to call mode, if callaudiod runs" (`:92-93`); call audio
  belongs to T4 (`:105-108`). The seam exists: `calls.rs:293` calls
  `audio::call_mode(true)` when a call first turns active and `:364`
  `call_mode(false)` when the last call has ended, for modem and IMS
  calls alike (both go through `calls::changed`/`calls::ended`); without
  callaudiod both return at once.
- `docs/TELEPHONY-APPS-PLAN.md:223` designs a "Voice Call" UCM verb
  and `:224` callaudiod as the routing client, which "switches the card to
  a 'Voice Call' profile through the PulseAudio API", with "a small
  `omamobile-call-audio` service with the same D-Bus surface" as the
  fallback if callaudiod doesn't fit; `:477` (accept, then callaudiod
  routes to the earpiece), `:516` (T4), `:650` (no callaudiod: routing
  recorded, `AudioRouting` false).

What the candidates do (read 2026-12-04):

- **callaudiod 0.1.99** (ALARM `extra/callaudiod` 0.1.99-3, not installed
  on the phone): its README opens "DO NOT USE - DEPRECATED & NO LONGER
  MAINTAINED" (`README.md:1`, `:11-13`, profile switching now upstream in
  WirePlumber). It skips a card unless one sink has both a speaker and an
  earpiece port (`src/cad-pulse.c:495-497`) and otherwise switches
  between profiles whose names start `HiFi` and `Voice Call`
  (`:505-509`, `:876-881`, `:1020-1033`). dodge has neither shape: one
  port per profile and no Voice Call profile.
- **WirePlumber 0.5.19** (on the phone): `device/find-voice-call-profile.lua`
  selects a profile whose name starts `Voice Call` (`:67`) while its
  `modem-manager` plugin reports a call (`:23-41`), and the stored or best
  profile again after it. It needs a Voice Call profile, and it follows
  ModemManager calls only: an IMS call through imsd never starts it.
- **A Voice Call verb in dodge's UCM**, as the plan designs, would serve
  WirePlumber for modem calls, but still not IMS calls, and it duplicates
  the `HiFi` devices for a card whose earpiece is already a working
  profile.

## Decision

Use the agent's existing seam. The change goes to `omamobile/omatel`
rather than into `packages/omatel` patches. When callaudiod is not on the
session bus and `OMATEL_CALL_PROFILE` names a card profile,
`audio::call_mode`
(omatel `apps/omatel-agent/src/audio.rs:103`, commit "agent: switch to the
device's call profile when callaudiod doesn't run") switches the card that
offers it to that profile with `pactl set-card-profile` (PipeWire's pulse
server, as the plan's `:224` routing client would) and puts the replaced
profile back after the last call:

- **On**: when the call is answered, before the backend's Accept, and
  when it is dialled, before the backend places it (omatel commit
  "agent: switch the call profile on answer and dial, before media
  starts", `calls.rs:621` answer, `:452` dial); again, as a no-op
  backstop (`:297`, `:115`, `:567`), the first time a call turns
  active and for a call already active when the agent first sees it (an
  agent restart in a call). An incoming call that only rings doesn't
  switch; a refused dial switches nothing.
- **Off**: when the last call has ended (`calls.rs:368`). imsd exiting or
  crashing ends its calls (`ims.rs:175-190`), so that restores too.
- **Crash-safe**: the replaced profile is written to
  `$XDG_RUNTIME_DIR/omatel/call-profile` before the switch and removed
  after the restore; a second call keeps the original. A restarted agent
  restores it if no call shows up within 5 s (`audio.rs:126`). A tmpfs
  file: a reboot needs nothing, WirePlumber restores its stored profile.
- A profile changed during the call (headphones plugged, the user) is
  left alone at the end.
- **No volume or mute is set.** The earpiece profile's UCM sequence sets
  the amps (cap unchanged: min_atten 320 / vol 703); the sinks keep the
  volumes WirePlumber stores for them (earpiece 0.70 today).

dodge sets the variable in a user-unit drop-in,
`device/dodge/ims/omatel-call-audio.conf`
(`Environment="OMATEL_CALL_PROFILE=HiFi (Earpiece, Mic)"`), which
`device/dodge/ims/install` puts in
`/etc/systemd/user/omatel-agent.service.d/`. The agent is D-Bus activated
through `SystemdService=omatel-agent.service`, so the drop-in applies.

## Alternatives

1. **callaudiod** (the documents' choice): deprecated upstream and
   doesn't handle dodge's card without a UCM change (above). Rejected for
   dodge; the agent still prefers it wherever it runs.
2. **A WirePlumber policy** (upstream's script, or a dodge Lua script):
   WirePlumber sees ModemManager calls, not imsd's; a stream-based rule
   (switch while imsd's `pw-play` runs) would miss modem calls, whose
   audio never passes through PipeWire, and switch late. Rejected.
3. **A separate `omamobile-call-audio` service** (the plan's fallback):
   it would need to follow ModemManager and imsd calls itself, which the
   agent already does. Rejected as more than is needed; the agent's
   backend-neutral call list is the one source of "a call is active".

## Consequences

- dodge calls use the earpiece without a manual step, for IMS and modem
  calls, and the speaker profile comes back afterwards.
- `libpulse` (`pactl`) is needed where the variable is set; it is on the
  phone (pipewire-pulse).
- Speaker mode during a call (`SetRoute`) and mute (`SetMute`) still need
  callaudiod; `AudioRouting` stays false on dodge.
- The switch must come before imsd's media. 0.2.4-4 switched on the
  active state: on the first phone call imsd spawned `pw-play` and
  `pw-record` at 13:45:49.104 and the profile switched at .146; the
  streams, still connecting to the old profile's nodes, ended (imsd:
  "mic: pw-record EOF; silence fallback", `rx_played=0`, `tx_mic=0`) and
  the call was silent both ways. The second call (spawn .803, switch
  .857) won the race. Hence the switch on answer and dial. Confirmed
  with 0.2.4-5 the same day: switch at 14:17:23.255, media spawn at
  .396, `rx_played=164`, `tx_mic=468`, `qdrop=0`.
- Volume: the earpiece sink opened at WirePlumber's dodge default
  (`device.routes.default-sink-volume = 0.343`, wpctl 0.70) as intended;
  the silence was not a volume problem. A volume the user sets on the
  earpiece is kept by WirePlumber per route, as for the speaker.
- Tested on the desktop: omatel `apps/omatel-agent/tests/call_audio.rs`
  (10 tests, a scripted `pactl`, the scripted ModemManager and imsd),
  including that the switch comes before imsd is asked to accept. On
  the phone: one incoming IMS call with 0.2.4-5, as in Status.
