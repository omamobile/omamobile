# imsd

[imsd](https://forgejo.catcrafts.net/Catcrafts/imsd) (GPL-3.0-only), a
userspace IMS/VoLTE client: SIP registration with AKA through the SIM,
kernel ESP, calls with AMR-WB/AMR/G.711 through PipeWire, served on the
system bus as `net.catcrafts.IMS1`. Upstream ships an Alpine binary built
with crafter-build; this builds the same products from a pinned commit with
plain clang and libc++ (`build-imsd.sh`) for Arch Linux ARM. Used on the
OnePlus 13 (dodge), whose ModemManager modem has no VoLTE of its own; the
Phone app reaches it through `omatel-agent`
([ADR 0001](../../docs/adr/0001-ims-call-backend.md)), and the boot units
are in [device/dodge/ims](../../device/dodge/ims). The package enables
nothing. **Works** on dodge (TDC, 2026-12-04: VoLTE out, in and rejected,
AMR-WB, automatic earpiece switching through omatel-agent, the microphone
released after each call, registered unattended at boot through
device/dodge/ims). Known gaps: speakerphone and mute need callaudiod;
CSFB fallback, a modem call with audio and a mid-call agent restart are
not tested on the phone.

Emergency numbers: `omatel-agent` and the Phone app do not place emergency
calls, but `imsd` itself does attempt emergency numbers when another
program asks it to over `net.catcrafts.IMS1`.

Patches on 1.2.5 (dodge):

- **0001** USIM AKA through QMI UIM Authenticate (`imsd-uim-auth`, a small
  libqmi helper) when the card opens no logical channel to its USIM.
- **0002** (pkgrel 4) the call's `pw-record` and `pw-play` end with the
  call: each helper runs in a process group of its own with default signal
  dispositions, over a close-on-exec pipe, and is stopped as a group. Before
  it the recorder kept the microphone after a call (an inherited ignored
  SIGPIPE; `sudo` killed without the recorder under it). `tests/Proc`
  covers it and runs in `check()` with the other nine suites.
- **0003** (pkgrel 6–7) keep subscriber identities and call/message secrets
  out of the journal: `RedactLog` masks every `Log()` line in `imsd`,
  `imsd-dialerd` and `imsd-ofonod` (IMSI, IMEI, private/public identities,
  self AOR, P-Associated-URIs and phone numbers become `<redacted>`), and
  DTMF tones, non-SMS SIP `MESSAGE` bodies, and raw RP/TPDU hex bytes log
  only their tone or byte count. Covered by `tests/Util` and `tests/Engine`.
  Logs still show the local account name used for call audio and the
  phone's IPv6 address. Review logs and remove these before sharing them.
- **0004** (pkgrel 7) remove the hardcoded `+31` Dutch rewrite for 0-prefixed
  numbers in `RuriFor`, so non-Dutch national numbers (such as UK `07700...`)
  are not dialled as `+31...`. National-to-E.164 conversion belongs in the
  caller (`omatel-agent`) using the phone's region. Covered by
  `tests/Messages`.

Build: `tools/build-packages packages/imsd` (named-only in
`tools/build-packages`), or the container's makepkg with `--check`. Needs
an ESP/xfrm-capable kernel at run time.
